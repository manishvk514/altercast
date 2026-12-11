"""A new session never gives a speaker a voice that is hidden in the Voice Studio."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest

from app.sessions import SessionManager


class _Catalog:
    def __init__(self, ids: list[str]) -> None:
        self.ids = ids

    def pilot_voices(self) -> list[Any]:
        return [SimpleNamespace(voice_id=i) for i in self.ids]

    def get(self, vid: str) -> Any:
        if vid not in self.ids:
            raise KeyError(vid)
        return SimpleNamespace(voice_id=vid)


def _manager(offered: list[str]) -> SessionManager:
    m = SessionManager.__new__(SessionManager)
    cfg = SimpleNamespace(tts=SimpleNamespace(voice_map={"S1": "bm_george", "S2": "am_adam"}))
    m.__dict__["cfg"] = cfg
    type(m).catalog = property(lambda self: _Catalog(offered))  # type: ignore[assignment]
    return m


def test_hidden_default_voices_are_replaced(monkeypatch: pytest.MonkeyPatch) -> None:
    orig = SessionManager.catalog
    try:
        m = _manager(["am_adam", "cu_nova"])
        vm = m._voices_for(None)
        assert vm["S1"] == "am_adam" and vm["S2"] == "am_adam"  # bm_george is hidden
        assert set(vm.values()) <= {"am_adam", "cu_nova"}
        assert m._voices_for({"S1": "cu_nova"})["S1"] == "cu_nova"
        with pytest.raises(KeyError):
            m._voices_for({"S1": "bm_george"})
    finally:
        SessionManager.catalog = orig  # type: ignore[method-assign]
