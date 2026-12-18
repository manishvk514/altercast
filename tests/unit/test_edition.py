"""Client preview edition: repeatable, adjustable faults; full product untouched."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from engine import edition as ed

TEXT = "Westervelt takes it 27 yards and that is a goal for Buffalo at the end of the period"


def test_off_means_no_change() -> None:
    assert ed.garble(TEXT, 0, "s|L1") == TEXT
    assert ed.swap_speaker("S1", ["S1", "S2"], 0, "s|L1", 1.0, True) == "S1"
    assert ed.delay_for(ed.PreviewProfile(), "s|L1") == 0.0


def test_faults_are_repeatable() -> None:
    a = [ed.garble(TEXT, 30, f"s|L{i}") for i in range(20)]
    b = [ed.garble(TEXT, 30, f"s|L{i}") for i in range(20)]
    assert a == b
    assert any(x != TEXT for x in a)


def test_rates_follow_the_settings() -> None:
    n = 2000
    swaps = sum(
        ed.swap_speaker("S1", ["S1", "S2"], 8, f"s|L{i}", 2.5, False) != "S1" for i in range(n)
    )
    assert 0.05 < swaps / n < 0.11  # 8 % on ordinary lines
    short = sum(
        ed.swap_speaker("S1", ["S1", "S2"], 8, f"s|L{i}", 0.8, True) != "S1" for i in range(n)
    )
    assert short > swaps * 1.8  # short lines right after a speaker change slip more
    skips = sum(ed.chance(4, f"s|L{i}", "skip") for i in range(n))
    assert 0.025 < skips / n < 0.055
    d = [
        ed.delay_for(ed.PreviewProfile(extra_delay_s=2, delay_jitter_s=1), f"s|L{i}")
        for i in range(n)
    ]
    assert min(d) >= 1.0 and max(d) <= 3.0 and 1.9 < sum(d) / n < 2.1


def test_word_errors_look_like_speech_recognition() -> None:
    out = [ed.garble(TEXT, 20, f"s|L{i}") for i in range(200)]
    changed = [o for o in out if o != TEXT]
    assert len(changed) > 100
    assert all(o.strip() for o in out)  # never empties a line
    assert any("27" not in o for o in out)  # numbers mis-heard


def test_settings_are_clamped_and_code_stays_private() -> None:
    p = ed.PreviewProfile.from_dict(
        {
            "enabled": 1,
            "code": "abc123x",
            "speaker_swap_pct": 400,
            "extra_delay_s": -3,
            "switch_lag_lines": "2",
            "junk": 1,
        }
    )
    assert p.speaker_swap_pct == 100 and p.extra_delay_s == 0 and p.switch_lag_lines == 2
    pub = p.public()
    assert "code" not in pub and pub["has_code"] is True


def test_profile_read_from_library_settings(tmp_path: Path) -> None:
    (tmp_path / ".builtins.json").write_text(
        json.dumps({"hidden": ["x"], "preview": {"enabled": True, "skip_pct": 5}})
    )
    p = ed.load_profile(tmp_path)
    assert p.enabled and p.skip_pct == 5


def test_preview_code_opens_preview_edition(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    from app import main

    (tmp_path / ".builtins.json").write_text(
        json.dumps({"preview": {"enabled": True, "code": "client-777", "label": "Voice App"}})
    )
    monkeypatch.setenv("LCV_ACCESS_CODE", "owner-123")
    monkeypatch.delenv("LCV_EDITION", raising=False)
    monkeypatch.setenv("LCV_SKIP_MODELS", "1")
    monkeypatch.setattr("engine.voices_custom.CUSTOM_DIR", tmp_path)
    with TestClient(main.app) as c:
        assert c.get("/api/edition", headers={"X-Access-Code": "owner-123"}).json() == {
            "edition": "full"
        }
        r = c.get("/api/edition", headers={"X-Access-Code": "client-777"}).json()
        assert r["edition"] == "preview" and r["label"] == "Voice App"
        assert "speaker_swap_pct" not in r  # the client never sees the fault settings
        assert c.get("/api/edition", headers={"X-Access-Code": "nope"}).status_code == 401
        # the client code reaches only the client app's endpoints, never owner pages
        cli = {"X-Access-Code": "client-777"}
        assert c.get("/api/clips", headers=cli).status_code == 200
        assert c.get("/api/sessions", headers=cli).json() == []
        for path in (
            "/api/editions/preview",
            "/api/keys",
            "/api/voices/library",
            "/api/demo/settings",
        ):
            assert c.get(path, headers=cli).status_code == 403, path
        assert (
            c.post("/api/editions/preview", headers=cli, json={"enabled": False}).status_code == 403
        )
        assert (
            c.get("/api/editions/preview", headers={"X-Access-Code": "owner-123"}).status_code
            != 403
        )
        # switched off in the Studio → the client code stops working
        (tmp_path / ".builtins.json").write_text(
            json.dumps({"preview": {"enabled": False, "code": "client-777"}})
        )
        assert c.get("/api/edition", headers={"X-Access-Code": "client-777"}).status_code == 401
