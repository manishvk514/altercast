"""Visit tracker (tools/site-analytics): events in, sessions out, dashboard locked."""

from __future__ import annotations

import importlib.util
import json
import sys
import time
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

APP = Path(__file__).resolve().parents[2] / "tools" / "site-analytics" / "app.py"


def _load(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, dev_open: bool) -> ModuleType:
    pytest.importorskip("fastapi")
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.delenv("HF_TOKEN", raising=False)
    monkeypatch.delenv("OAUTH_CLIENT_ID", raising=False)
    monkeypatch.setenv("DEV_OPEN", "1" if dev_open else "0")
    spec = importlib.util.spec_from_file_location("site_analytics_app", APP)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules["site_analytics_app"] = mod
    spec.loader.exec_module(mod)
    return mod


def _post(client, sid: str, who: str, events: list[dict[str, Any]]) -> int:  # type: ignore[no-untyped-def]
    body = {
        "site": "demo",
        "vid": "v1",
        "sid": sid,
        "who": who,
        "ctx": {"url": "https://x.test/"},
        "ev": events,
    }
    return int(
        client.post(
            "/e", content=json.dumps(body), headers={"Content-Type": "text/plain"}
        ).status_code
    )


def test_events_become_one_session(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    from fastapi.testclient import TestClient

    mod = _load(monkeypatch, tmp_path, dev_open=True)
    c = TestClient(mod.app)
    now = int(time.time() * 1000)
    assert (
        _post(
            c,
            "s1",
            "ace",
            [{"t": now, "n": "view", "p": {}}, {"t": now + 15000, "n": "hb", "p": {}}],
        )
        == 204
    )
    assert (
        _post(c, "s1", "ace", [{"t": now + 20000, "n": "leave", "p": {"open_s": 20, "seen_s": 18}}])
        == 204
    )
    data = c.get("/api/data").json()
    assert len(data["sessions"]) == 1
    s = data["sessions"][0]
    assert s["who"] == "ace" and s["site"] == "demo"
    assert [e["n"] for e in s["events"]] == ["view", "hb", "leave"]
    assert s["active_s"] == 18
    assert "ip" not in json.dumps(s["where"] or {})  # only a hash is kept, never the address


def test_dashboard_and_data_need_owner(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    from fastapi.testclient import TestClient

    mod = _load(monkeypatch, tmp_path, dev_open=False)
    c = TestClient(mod.app)
    assert c.get("/api/data").status_code == 403
    assert c.get("/").status_code == 503  # no sign-in configured -> no dashboard
    assert c.get("/t.js").status_code == 200
    assert c.get("/health").text.startswith("ok")


def test_bad_body_is_rejected(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    from fastapi.testclient import TestClient

    mod = _load(monkeypatch, tmp_path, dev_open=True)
    c = TestClient(mod.app)
    r = c.post("/e", content="not json", headers={"Content-Type": "text/plain"})
    assert r.status_code in (204, 400)
    assert c.get("/api/data").json()["sessions"] == []
