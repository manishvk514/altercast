"""Client preview edition: deliberate, adjustable faults for the client's MVP link.

The full product never runs these. A session runs as the *client preview* only when it was opened
with the preview access code set in the Voice Studio (Control Centre → Client preview), or when
the server is started with LCV_EDITION=preview (local testing).

Faults are repeatable: each one is decided by a hash of (session id, line id, fault), so the same
clip with the same settings shows the same mistakes every time.

Settings live in the voice library's builtins.json under "preview" (written by the Studio, mirrored
by every engine within a minute), next to "hidden".
"""

from __future__ import annotations

import hashlib
import json
import os
import re
from dataclasses import asdict, dataclass, fields
from pathlib import Path
from typing import Any


@dataclass
class PreviewProfile:
    enabled: bool = False
    code: str = ""  # the access code that opens the client preview (kept private, never sent back)
    label: str = "Voice Changer App"  # name shown in the client's app
    extra_delay_s: float = 0.0  # added before each character voice is made
    delay_jitter_s: float = 0.0  # ± random spread on that delay
    speaker_swap_pct: float = 0.0  # lines given to the wrong commentator
    word_error_pct: float = (
        0.0  # words misheard in captions and voices (names, numbers, small words)
    )
    skip_pct: float = 0.0  # lines not re-voiced at all
    flat_emotion_pct: float = 0.0  # lines spoken without the moment's emotion
    switch_lag_lines: int = 0  # a voice change takes effect only after this many more lines
    session_cap_min: float = 0.0  # a session stops after this many minutes (0 = no limit)

    @property
    def active(self) -> bool:
        return self.enabled

    def public(self) -> dict[str, Any]:
        """Everything except the code (for the Studio screen and logs)."""
        d = asdict(self)
        d["has_code"] = bool(d.pop("code"))
        return d

    @classmethod
    def from_dict(cls, d: dict[str, Any] | None) -> PreviewProfile:
        d = d or {}
        kw: dict[str, Any] = {}
        for f in fields(cls):
            if f.name not in d:
                continue
            v = d[f.name]
            try:
                if f.type in ("bool", bool):
                    kw[f.name] = bool(v)
                elif f.type in ("int", int):
                    kw[f.name] = max(0, int(v))
                elif f.type in ("float", float):
                    kw[f.name] = max(0.0, float(v))
                else:
                    kw[f.name] = str(v)[:200]
            except (TypeError, ValueError):
                continue
        p = cls(**kw)
        for pct in ("speaker_swap_pct", "word_error_pct", "skip_pct", "flat_emotion_pct"):
            setattr(p, pct, min(100.0, getattr(p, pct)))
        p.extra_delay_s = min(p.extra_delay_s, 20.0)
        p.delay_jitter_s = min(p.delay_jitter_s, 10.0)
        p.switch_lag_lines = min(p.switch_lag_lines, 20)
        return p


# Ready-made levels for the Studio. "Medium" is the suggested client setting: clearly noticeable,
# still usable (see docs/EDITIONS.md for why these numbers).
_KEYS = ("extra_delay_s", "delay_jitter_s", "speaker_swap_pct", "word_error_pct", "skip_pct",
         "flat_emotion_pct", "switch_lag_lines", "session_cap_min")  # fmt: skip
PRESETS: dict[str, dict[str, Any]] = {
    name: dict(zip(_KEYS, vals, strict=True))
    for name, vals in {
        "off": (0, 0, 0, 0, 0, 0, 0, 0),
        "light": (1.0, 0.5, 4, 3, 2, 20, 1, 0),
        "medium": (2.0, 1.0, 8, 6, 4, 40, 2, 15),
        "heavy": (3.5, 1.5, 14, 10, 8, 70, 3, 10),
    }.items()
}


SETTINGS_FILE = ".builtins.json"  # this server's copy of the library's builtins.json


def load_profile(custom_dir: Path | None = None) -> PreviewProfile:
    from engine.voices_custom import CUSTOM_DIR

    path = (custom_dir or CUSTOM_DIR) / SETTINGS_FILE
    try:
        data = json.loads(path.read_text())
    except (OSError, ValueError):
        data = {}
    p = PreviewProfile.from_dict(data.get("preview") if isinstance(data, dict) else None)
    if os.environ.get("LCV_EDITION", "").strip().lower() == "preview":
        p.enabled = True  # local testing: every session is a preview session
    return p


def forced_preview() -> bool:
    return os.environ.get("LCV_EDITION", "").strip().lower() == "preview"


# ---------------------------------------------------------------- the faults
def _roll(seed: str, what: str) -> float:
    """A repeatable number in [0, 1) for this (session, line, fault)."""
    h = hashlib.sha256(f"{seed}|{what}".encode()).digest()
    return int.from_bytes(h[:8], "big") / 2**64


SMALL = {"a", "an", "the", "to", "of", "and", "in", "on", "at", "is", "it", "for", "that", "with"}
_SOUNDS = [("ph", "f"), ("ck", "k"), ("ee", "ea"), ("ou", "o"), ("ll", "l"), ("tt", "t"),
           ("er", "ur"), ("son", "sen"), ("ie", "y"), ("c", "k"), ("s", "z"), ("v", "b"),
           ("th", "t")]  # fmt: skip
_NEAR = {
    "0": "8",
    "1": "7",
    "2": "3",
    "3": "8",
    "4": "9",
    "5": "6",
    "6": "8",
    "7": "1",
    "8": "3",
    "9": "4",
}


def _mishear_name(w: str, r: float) -> str:
    low = w.lower()
    for a, b in _SOUNDS[int(r * len(_SOUNDS)) :] + _SOUNDS:
        if a in low[1:]:
            i = low.index(a, 1)
            out = w[:i] + b + w[i + len(a) :]
            return out[0].upper() + out[1:] if w[0].isupper() else out
    return w[:-1] if len(w) > 4 else w


def garble(text: str, pct: float, seed: str) -> str:
    """Mishear words the way speech recognition does: names respelled, numbers off by a digit,
    small words dropped. pct = share of words touched."""
    if pct <= 0 or not text:
        return text
    words = text.split(" ")
    out: list[str] = []
    for i, w in enumerate(words):
        core = re.sub(r"[^\w']", "", w)
        r = _roll(seed, f"w{i}")
        # names and numbers are what speech recognition gets wrong most: weight them up
        weight = 2.5 if (core[:1].isupper() and i > 0) or core.isdigit() else 0.7
        if not core or r >= pct / 100 * weight:
            out.append(w)
            continue
        r2 = _roll(seed, f"k{i}")
        if core.isdigit():
            j = int(r2 * len(core))
            out.append(w.replace(core, core[:j] + _NEAR[core[j]] + core[j + 1 :], 1))
        elif core.lower() in SMALL and len(words) > 3:
            continue  # dropped
        else:
            out.append(w.replace(core, _mishear_name(core, r2), 1))
    return " ".join(out) or text


def swap_speaker(
    speaker: str, known: list[str], pct: float, seed: str, duration: float, changed: bool
) -> str:
    """Give the line to the wrong commentator now and then, more often where real speaker
    tracking slips: short lines and the first line after a change of speaker."""
    others = [s for s in known if s != speaker]
    if pct <= 0 or not others:
        return speaker
    weight = 1.0
    if duration < 1.5:
        weight *= 1.7
    elif duration > 4.0:
        weight *= 0.5
    if changed:
        weight *= 1.5
    if _roll(seed, "spk") >= pct / 100 * weight:
        return speaker
    return others[int(_roll(seed, "spk2") * len(others))]


def chance(pct: float, seed: str, what: str) -> bool:
    return pct > 0 and _roll(seed, what) < pct / 100


def delay_for(p: PreviewProfile, seed: str) -> float:
    j = (_roll(seed, "delay") * 2 - 1) * p.delay_jitter_s
    return max(0.0, p.extra_delay_s + j)
