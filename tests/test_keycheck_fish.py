"""A brief Fish Audio outage must not switch voice cloning off; a bad key must."""


import pytest

from engine import keycheck


class _Resp:
    def __init__(self, code: int) -> None:
        self.status_code = code


def _run(monkeypatch: pytest.MonkeyPatch, codes: list[int]) -> keycheck.KeyStatus:
    import requests

    seq = iter(codes)
    monkeypatch.setenv("FISH_API_KEY", "dummy")
    monkeypatch.setattr(keycheck.time, "sleep", lambda s: None)
    monkeypatch.setattr(requests, "post", lambda *a, **k: _Resp(next(seq)))
    return keycheck.check_fish()


def test_outage_still_uses_fish(monkeypatch: pytest.MonkeyPatch) -> None:
    st = _run(monkeypatch, [503, 503, 503])
    assert st.ok and "briefly down" in st.message


def test_recovers_on_retry(monkeypatch: pytest.MonkeyPatch) -> None:
    assert _run(monkeypatch, [503, 200]).message == "Fish Audio key works"


@pytest.mark.parametrize("code", [401, 402])
def test_bad_key_or_no_credit_is_not_ok(monkeypatch: pytest.MonkeyPatch, code: int) -> None:
    assert not _run(monkeypatch, [code]).ok


