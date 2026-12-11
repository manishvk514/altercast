"""Cut one Hi-Fi TTS reader into a clean single file of about TARGET minutes.

Reads only as many parquet row groups as needed (streamed from the Hub), keeps sentences of
2–20 s that are not clipped, joins them with short pauses, then evens the loudness.

    python scripts/voice_pack/extract.py SPEAKER SHARD OUT_STEM TARGET_MINUTES
"""

from __future__ import annotations

import io
import json
import os
import subprocess
import sys
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq
import soundfile as sf
from huggingface_hub import HfFileSystem

TOKEN = os.environ.get("HF_TOKEN") or None  # the dataset is public; a token only raises limits
SR = 44100
GAP = 0.35
CLEAN = "highpass=f=60,loudnorm=I=-20:TP=-1.5:LRA=11"  # rumble off, even loudness, nothing else


def ffmpeg(*args: str) -> None:
    subprocess.run(["ffmpeg", "-v", "error", "-y", *args], check=True)


def main(speaker: str, shard: str, out: Path, target_min: float) -> None:
    fs = HfFileSystem(token=TOKEN)
    pieces: list[np.ndarray] = []
    texts: list[str] = []
    total = 0.0
    gap = np.zeros(int(GAP * SR), dtype=np.float32)
    path = f"datasets/MikhailT/hifi-tts/{shard}"
    with fs.open(path, "rb", block_size=8 * 1024 * 1024) as fh:
        pf = pq.ParquetFile(fh)
        for rg in range(pf.num_row_groups):
            cols = ["speaker", "duration", "text", "audio"]
            rows = pf.read_row_group(rg, columns=cols).to_pylist()
            for r in rows:
                if r["speaker"] != speaker or not (2.0 <= r["duration"] <= 20.0):
                    continue
                x, sr = sf.read(io.BytesIO(r["audio"]["bytes"]), dtype="float32", always_2d=False)
                if x.ndim > 1:
                    x = x.mean(1)
                if sr != SR:
                    raise SystemExit(f"unexpected sample rate {sr}")
                if np.mean(np.abs(x) > 0.99) > 1e-4:  # clipped
                    continue
                pieces += [x, gap]
                texts.append(r["text"])
                total += len(x) / SR + GAP
                if total >= target_min * 60:
                    break
            print(f"  row group {rg}: {total / 60:.1f} min", flush=True)
            if total >= target_min * 60:
                break
    raw = out.with_suffix(".raw.wav")
    sf.write(raw, np.concatenate(pieces), SR, subtype="PCM_16")
    flac = str(out.with_suffix(".flac"))
    ffmpeg("-i", str(raw), "-af", CLEAN, "-ar", str(SR), "-ac", "1", "-c:a", "flac",
           "-sample_fmt", "s16", flac)  # fmt: skip
    ffmpeg("-i", flac, "-c:a", "libmp3lame", "-b:a", "192k", str(out.with_suffix(".mp3")))
    raw.unlink()
    out.with_suffix(".txt").write_text("\n".join(texts) + "\n")
    report = {"speaker": speaker, "minutes": round(total / 60, 2), "utterances": len(texts)}
    print(json.dumps(report))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], Path(sys.argv[3]), float(sys.argv[4]))
