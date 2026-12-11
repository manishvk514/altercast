"""Recordings dropped into the library's inbox/ are trained once, then removed; failures stay."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from engine.voice_inbox import Inbox, InboxTrainer
from engine.voice_library import DirBackend


def _drop(root: Path, stem: str, note: dict[str, Any]) -> None:
    (root / "inbox").mkdir(parents=True, exist_ok=True)
    (root / "inbox" / f"{stem}.mp3").write_bytes(b"fake audio")
    (root / "inbox" / f"{stem}.json").write_text(json.dumps(note))


def test_inbox_trains_and_clears(tmp_path: Path) -> None:
    _drop(tmp_path, "a", {"name": "Nova Hart", "consent": True})
    _drop(tmp_path, "b", {"name": "No Consent"})
    (tmp_path / "inbox" / "lonely.json").write_text(json.dumps({"name": "x", "consent": True}))
    seen: list[tuple[str, bytes]] = []

    def build(name: str, rec: Path) -> dict[str, Any]:
        seen.append((name, rec.read_bytes()))
        return {"voice_id": "cu_nova_hart"}

    trainer = InboxTrainer(Inbox(DirBackend(tmp_path)), build)
    assert trainer.run_once() == 1
    assert seen == [("Nova Hart", b"fake audio")]
    assert not (tmp_path / "inbox" / "a.mp3").exists()  # done → removed
    note_b = json.loads((tmp_path / "inbox" / "b.json").read_text())
    assert "consent" in note_b["error"]  # kept, with the reason
    assert trainer.run_once() == 0  # a failed item is not retried
    assert trainer.status()["done"] == ["Nova Hart (cu_nova_hart)"]


def test_build_failure_is_written_back(tmp_path: Path) -> None:
    _drop(tmp_path, "c", {"name": "Short", "consent": True})

    def build(name: str, rec: Path) -> dict[str, Any]:
        raise ValueError("Only 5 s of clear speech found")

    trainer = InboxTrainer(Inbox(DirBackend(tmp_path)), build)
    assert trainer.run_once() == 0
    assert "clear speech" in json.loads((tmp_path / "inbox" / "c.json").read_text())["error"]
    assert (tmp_path / "inbox" / "c.mp3").exists()
