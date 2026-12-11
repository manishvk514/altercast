"""Demo page settings: what the client sees, written by the Voice Studio."""

from __future__ import annotations

import json
from pathlib import Path

from engine.demo_sync import (
    DEFAULT_SETTINGS,
    DirSite,
    clean_settings,
    clips_overview,
    read_settings,
    write_settings,
)


def _site(tmp: Path) -> DirSite:
    lines = [{"id": "L1", "speaker": 1, "text": "a"}, {"id": "L2", "speaker": 2, "text": "b"},
             {"id": "L3", "speaker": 1, "text": "c"}]  # fmt: skip
    (tmp / "clips" / "c1").mkdir(parents=True)
    (tmp / "clips.json").write_text(json.dumps([{"id": "c1", "title": "Clip one"}]))
    (tmp / "clips" / "c1" / "clip.json").write_text(
        json.dumps({"id": "c1", "lines": lines, "speaker_names": {"1": "Analyst"}})
    )
    return DirSite(tmp)


def test_defaults_when_no_settings_file(tmp_path: Path) -> None:
    assert read_settings(_site(tmp_path)) == DEFAULT_SETTINGS


def test_write_then_read_round_trip_and_unknown_keys_dropped(tmp_path: Path) -> None:
    site = _site(tmp_path)
    raw = {"transcript": True, "credit": "full", "evil": "<script>",
           "clips": {"c1": False}, "skip_speakers": {"c1": [2, 2]}}  # fmt: skip
    saved = write_settings(site, raw)
    assert "evil" not in saved
    assert read_settings(site) == saved
    assert saved["transcript"] is True and saved["credit"] == "full"
    assert saved["clips"] == {"c1": False} and saved["skip_speakers"] == {"c1": [2]}


def test_at_least_one_sound_option_and_bad_credit_ignored() -> None:
    s = clean_settings({"modes": {"orig": False, "over": False, "crowd": False}, "credit": "none"})
    assert s["modes"]["over"] is True
    assert s["credit"] == "short"  # the footage licence needs a credit


def test_clips_overview_lists_speakers_with_names(tmp_path: Path) -> None:
    [c] = clips_overview(_site(tmp_path))
    assert c["title"] == "Clip one"
    assert c["speakers"] == [{"n": 1, "name": "Analyst", "lines": 2},
                             {"n": 2, "name": "Speaker 2", "lines": 1}]  # fmt: skip


def test_api_only_the_studio_controls_the_demo_page(tmp_path: Path) -> None:
    import os
    from types import SimpleNamespace

    from fastapi.testclient import TestClient

    from app import main
    from engine.voice_library import DirBackend, VoiceLibrary

    os.environ["LCV_SKIP_MODELS"] = "1"
    site = _site(tmp_path / "site")
    store, disk = DirBackend(tmp_path / "lib"), tmp_path / "disk"
    disk.mkdir()
    with TestClient(main.app) as c:
        main.manager.library = VoiceLibrary(store, disk, "app")
        main.manager.demo = SimpleNamespace(site=site)
        assert c.get("/api/demo/settings").status_code == 403  # the public app can't touch it
        main.manager.library = VoiceLibrary(store, disk, "studio")
        got = c.get("/api/demo/settings").json()
        assert got["settings"] == DEFAULT_SETTINGS and got["clips"][0]["id"] == "c1"
        r = c.post("/api/demo/settings", json={**got["settings"], "stats": True})
        assert r.json()["settings"]["stats"] is True
        assert json.loads((tmp_path / "site" / "settings.json").read_text())["stats"] is True
        main.manager.demo = None
        assert c.get("/api/demo/settings").status_code == 409


def test_owner_line_check_moves_speaker_and_respeaks_changed_words(tmp_path: Path) -> None:
    from engine.demo_sync import clip_lines, save_clip_lines

    site = _site(tmp_path)
    cj = json.loads((tmp_path / "clips" / "c1" / "clip.json").read_text())
    for ln in cj["lines"]:
        ln["voices"] = {"cu_a": {"file": f"lines/{ln['id']}_cu_a.mp3"}}
        (tmp_path / "clips" / "c1" / "lines").mkdir(exist_ok=True)
        (tmp_path / "clips" / "c1" / "lines" / f"{ln['id']}_cu_a.mp3").write_bytes(b"x")
    (tmp_path / "clips" / "c1" / "clip.json").write_text(json.dumps(cj))
    out = save_clip_lines(site, "c1", [{"id": "L1", "speaker": 2, "checked": True},
                                       {"id": "L2", "text": "b, fixed"}],
                          {"1": "Play-by-play", "2": "Analyst"})  # fmt: skip
    got = {ln["id"]: ln for ln in out["lines"]}
    assert got["L1"]["speaker"] == 2 and got["L1"]["checked"] is True
    saved = json.loads((tmp_path / "clips" / "c1" / "clip.json").read_text())
    l1, l2 = saved["lines"][0], saved["lines"][1]
    assert l1["voices"]  # a speaker change keeps the audio
    assert l2["text"] == "b, fixed" and l2["voices"] == {}  # new words: spoken again later
    assert not (tmp_path / "clips" / "c1" / "lines" / "L2_cu_a.mp3").exists()
    assert clip_lines(site, "c1")["speaker_names"] == {"1": "Play-by-play", "2": "Analyst"}
