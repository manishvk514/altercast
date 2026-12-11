# Voice training pack: 6 original characters, 20 minutes each

Each character is a name we invented, paired with one reader's voice from **Hi-Fi TTS**. That is a
free, open dataset made for voice synthesis. Its recordings come from LibriVox public-domain
audiobooks, and it is released under **CC BY 4.0**, which allows commercial use with credit.

| File | Character | Voice | Hi-Fi TTS reader | Length | Typical pitch | Speech above noise |
|---|---|---|---|---|---|---|
| 01 | Boone Calloway | deep male | 6097 | 20.6 min | 114 Hz | 37.4 dB |
| 02 | Dex Marlow | male (cleanest recording) | 9017 | 20.7 min | 147 Hz | 42.9 dB |
| 03 | Gus Thornbury | male | 6670 | 20.5 min | 156 Hz | 34.4 dB |
| 04 | Rook Halvorsen | higher male | 6671 | 20.5 min | 169 Hz | 30.5 dB |
| 05 | Juno Vale | female | 92 | 20.6 min | 199 Hz | 37.9 dB |
| 06 | Pip Larkin | higher female | 8051 | 20.6 min | 230 Hz | 33.7 dB |

Pitch, loudness and noise were measured by `qc.py`. The voice descriptions are based only on pitch.

## What was done to each file
- One reader only, and consecutive chapters of one book, so the voice stays the same throughout.
- Kept only sentences of 2–20 seconds that are not clipped, joined with 0.35 s pauses.
- Removed low rumble (below 60 Hz) and evened the loudness to −20 LUFS, with peaks below −1.5 dB.
  Nothing else was changed: no noise reduction and no pitch change.
- 44.1 kHz mono. The `.flac` is lossless (best for training) and the `.mp3` (192 kbps) is smaller
  for uploading. `_transcript.txt` has the exact words read, in order, for trainers that need text.

## Re-making the pack
Each reader's data sits in consecutive parquet shards of `MikhailT/hifi-tts` on Hugging Face. The
shards used: 6097 → `train.clean-00002`, 9017 → `train.clean-00012`, 92 → `train.clean-00027`,
6670 → `train.other-00025`, 6671 → `train.other-00031`, 8051 → `train.other-00038`.

    python scripts/voice_pack/extract.py 6097 data/train.clean-00002-of-00035-<hash>.parquet out/boone 20.5
    python scripts/voice_pack/qc.py out/boone.flac

The audio is not committed. Credit as required by CC BY 4.0: see the pack's README.
