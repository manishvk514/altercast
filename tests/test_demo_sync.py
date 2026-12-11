"""The recorded demo page follows the voice library: In app → added, Hidden/deleted → removed."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import numpy as np
import pytest

from engine.demo_sync import DemoSync, DirSite

pytestmark = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="needs ffmpeg")


def _site(tmp: Path) -> DirSite:
    lines = [
        {"id": "L1", "start": 0.0, "end": 1.5, "text": "What a catch!", "emotion": "excited",
         "voices": {"am_adam": {"file": "lines/L1_am_adam.mp3", "dur": 1.0, "tempo": 1.0}}},
        {"id": "L2", "start": 2.0, "end": 3.0, "text": "First down.", "emotion": "neutral",
         "voices": {"am_adam": {"file": "lines/L2_am_adam.mp3", "dur": 1.0, "tempo": 1.0}}},
    ]  # fmt: skip
    clip = {"id": "c1", "duration": 4.0, "lines": lines,
            "voice_list": [["am_adam", "Hype Host", "energetic"]]}  # fmt: skip
    (tmp / "clips" / "c1" / "lines").mkdir(parents=True)
    (tmp / "clips.json").write_text(json.dumps([{"id": "c1"}]))
    (tmp / "clips" / "c1" / "clip.json").write_text(json.dumps(clip))
    return DirSite(tmp)


def _speak(text: str, voice: str, emotion: str) -> tuple[np.ndarray, int]:
    return np.sin(np.linspace(0, 400, 24000)).astype(np.float32) * 0.2, 24000


def _clip(tmp: Path) -> dict:
    return json.loads((tmp / "clips" / "c1" / "clip.json").read_text())


def test_in_app_voice_added_then_hidden_removed(tmp_path: Path) -> None:
    site = _site(tmp_path)
    wanted = [{"voice_id": "cu_rio", "name": "Rio", "tier": "pro", "enabled": True}]
    sync = DemoSync(site, _speak, lambda: wanted)

    assert sync.run_once() is True
    cj = _clip(tmp_path)
    assert ["cu_rio", "Rio", "pro clone"] in cj["voice_list"]
    for ln in cj["lines"]:
        assert (tmp_path / "clips" / "c1" / ln["voices"]["cu_rio"]["file"]).stat().st_size > 0
    assert sync.run_once() is False  # nothing to do the second time
    assert sync.status()["voices"] == ["cu_rio"]

    wanted[0]["name"] = "Rio Live"  # renamed in the Studio
    assert sync.run_once() is True
    assert ["cu_rio", "Rio Live", "pro clone"] in _clip(tmp_path)["voice_list"]

    wanted.clear()  # hidden or deleted in the Studio
    assert sync.run_once() is True
    cj = _clip(tmp_path)
    assert [v[0] for v in cj["voice_list"]] == ["am_adam"]  # built-in voices are untouched
    assert not list((tmp_path / "clips" / "c1" / "lines").glob("*cu_rio*"))


def test_voice_not_added_when_engine_fails(tmp_path: Path) -> None:
    site = _site(tmp_path)

    def broken(text: str, voice: str, emotion: str) -> tuple[np.ndarray, int]:
        raise RuntimeError("the voices engine was unavailable")

    sync = DemoSync(site, broken, lambda: [{"voice_id": "cu_rio", "name": "Rio"}])
    assert sync.run_once() is False
    assert [v[0] for v in _clip(tmp_path)["voice_list"]] == ["am_adam"]
    assert "Rio" in (sync.status()["error"] or "")


def test_hidden_builtin_leaves_demo_pickers_but_keeps_audio(tmp_path: Path) -> None:
    site = _site(tmp_path)
    (tmp_path / "clips" / "c1" / "lines" / "L1_am_adam.mp3").write_bytes(b"x")
    hidden: set[str] = set()
    wanted = [{"voice_id": "cu_rio", "name": "Rio", "enabled": True}]
    sync = DemoSync(site, _speak, lambda: wanted, lambda: hidden)
    sync.run_once()
    hidden.add("am_adam")
    assert sync.run_once() is True
    cj = _clip(tmp_path)
    assert [v[0] for v in cj["voice_list"]] == ["cu_rio"]
    assert (tmp_path / "clips" / "c1" / "lines" / "L1_am_adam.mp3").exists()  # audio kept
    hidden.clear()  # shown again: back at once, no re-recording
    assert sync.run_once() is True
    assert [v[0] for v in _clip(tmp_path)["voice_list"]] == ["am_adam", "cu_rio"]


def test_demo_never_left_without_a_voice(tmp_path: Path) -> None:
    site = _site(tmp_path)
    sync = DemoSync(site, _speak, lambda: [], lambda: {"am_adam"})
    sync.run_once()
    assert [v[0] for v in _clip(tmp_path)["voice_list"]] == ["am_adam"]


def test_fit_trims_silence_and_never_runs_past_its_slot() -> None:
    from engine.demo_sync import SR, fit

    sr = 24000
    speech = np.sin(np.linspace(0, 4000, sr * 3)).astype(np.float32) * 0.3
    padded = np.concatenate([np.zeros(sr), speech, np.zeros(sr)])  # 1 s silence either side
    y, tempo = fit(padded, sr, 2.5)
    assert len(y) <= int(2.5 * SR)  # 3 s of speech squeezed into a 2.5 s slot
    assert 1.0 < tempo <= 1.6
    y, _ = fit(np.concatenate([speech, speech, speech]), sr, 2.0)  # 9 s cannot fit even at 1.6×
    assert len(y) <= int(2.0 * SR) and abs(float(y[-1])) < 1e-3  # cut at the slot, faded out


def test_new_lines_are_spoken_in_every_voice_already_on_the_demo(tmp_path: Path) -> None:
    site = _site(tmp_path)
    wanted = [{"voice_id": "cu_rio", "name": "Rio", "tier": "pro", "enabled": True}]
    spoken: list[tuple[str, str]] = []

    def speak(text: str, voice: str, emotion: str) -> tuple[np.ndarray, int]:
        spoken.append((text, voice))
        return _speak(text, voice, emotion)

    sync = DemoSync(site, speak, lambda: wanted)
    assert sync.run_once() is True
    cj = _clip(tmp_path)  # the clip is re-cut: a new line with no audio yet
    cj["lines"].append({"id": "L3", "start": 3.2, "end": 3.9, "speaker": 2, "text": "Touchdown!",
                        "emotion": "peak", "voices": {}})  # fmt: skip
    (tmp_path / "clips" / "c1" / "clip.json").write_text(json.dumps(cj))
    spoken.clear()
    assert sync.run_once() is True
    # only the new line is spoken
    assert sorted(spoken) == [("Touchdown!", "am_adam"), ("Touchdown!", "cu_rio")]
    assert set(_clip(tmp_path)["lines"][2]["voices"]) == {"am_adam", "cu_rio"}
    assert sync.run_once() is False
