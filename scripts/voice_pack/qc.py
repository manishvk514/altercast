"""Measure voice files: length, loudness, true peak, noise floor and typical pitch.

    python scripts/voice_pack/qc.py FILE [FILE …]
"""

from __future__ import annotations

import json
import subprocess
import sys

import librosa
import numpy as np
import soundfile as sf


def ebu(path: str) -> tuple[float, float]:
    """Integrated loudness (LUFS) and true peak (dBFS) from ffmpeg's ebur128 summary."""
    err = subprocess.run(
        ["ffmpeg", "-hide_banner", "-i", path, "-af", "ebur128=peak=true", "-f", "null", "-"],
        capture_output=True, text=True,
    ).stderr.splitlines()  # fmt: skip
    lufs = [ln for ln in err if ln.strip().startswith("I:")][-1].split()[1]
    peak = [ln for ln in err if ln.strip().startswith("Peak:")][-1].split()[1]
    return float(lufs), float(peak)


def measure(path: str) -> dict[str, object]:
    x, sr = sf.read(path, dtype="float32")
    rms = librosa.feature.rms(y=x, frame_length=2048, hop_length=1024)[0]
    db = 20 * np.log10(rms + 1e-9)
    live = db[db > -80]  # leave out the digital silence between sentences
    speech, floor = np.percentile(live, 90), np.percentile(live, 8)
    seg = librosa.resample(x[: sr * 180], orig_sr=sr, target_sr=16000)
    f0 = librosa.yin(seg, fmin=60, fmax=400, sr=16000)
    voiced = f0[(f0 > 65) & (f0 < 390)]
    lufs, peak = ebu(path)
    return {"file": path.split("/")[-1], "minutes": round(len(x) / sr / 60, 2), "sr": sr,
            "lufs": lufs, "true_peak_dbfs": peak,
            "speech_minus_floor_db": round(float(speech - floor), 1),
            "median_pitch_hz": round(float(np.median(voiced)))}  # fmt: skip


if __name__ == "__main__":
    for p in sys.argv[1:]:
        print(json.dumps(measure(p)))
