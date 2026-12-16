"""Site analytics: a small self-hosted visit tracker.

POST /e      events from t.js (any site). The IP is used once for location and a salted hash, never stored.
GET  /t.js   the tracker script for pages.
GET  /       dashboard, only for the Space owner (Hugging Face sign-in).
GET  /api/data  sessions for the dashboard (owner only).

Events are appended to a JSONL file per boot and pushed to a private dataset every few minutes
(CommitScheduler). On start, earlier files are read back from the dataset.
"""

# ruff: noqa: E501  (inline HTML strings)
from __future__ import annotations

import contextlib
import hashlib
import json
import os
import threading
import time
import uuid
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import (
    HTMLResponse,
    JSONResponse,
    PlainTextResponse,
    RedirectResponse,
    Response,
)

HERE = Path(__file__).parent
OWNER = os.environ.get("OWNER") or os.environ.get("SPACE_AUTHOR_NAME", "")
DATASET = os.environ.get("DATASET") or (f"{OWNER}/site-analytics-data" if OWNER else "")


def _find_token() -> tuple[str, str]:
    """HF_TOKEN, or any other secret on the Space that holds a Hugging Face token."""
    names = ["HF_TOKEN", "trackingtwo", "tracking"]
    names += sorted(k for k in os.environ if k not in names)
    for k in names:
        v = os.environ.get(k, "").strip()
        if v.startswith("hf_") and len(v) > 20:
            return v, k
    return "", ""


TOKEN, TOKEN_NAME = _find_token()
DEV_OPEN = os.environ.get("DEV_OPEN") == "1"  # local testing only: dashboard without sign-in
DATA = Path(os.environ.get("DATA_DIR", "/tmp/site-analytics"))
LIVE, HIST = DATA / "live", DATA / "hist"
for d in (LIVE, HIST):
    d.mkdir(parents=True, exist_ok=True)
LIVE_FILE = LIVE / f"{time.strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:6]}.jsonl"
SALT = os.environ.get("SPACE_SIGNING_SECRET", "") or uuid.uuid4().hex

app = FastAPI(docs_url=None, redoc_url=None)
lock = threading.Lock()
ROWS: list[dict[str, Any]] = []
SEEN: set[str] = set()
state = {"storage": "local only (add HF_TOKEN to keep data)", "scheduler": None}

# ---------------------------------------------------------------- storage


def _load(path: Path) -> None:
    for line in path.read_text(encoding="utf-8").splitlines():
        with contextlib.suppress(ValueError):
            ROWS.append(json.loads(line))


def _load_local() -> None:
    """Files from earlier runs on this disk that the dataset does not have (yet)."""
    for f in sorted(LIVE.glob("*.jsonl")):
        if f != LIVE_FILE and not (HIST / "events" / f.name).exists():
            with lock:
                _load(f)


def _start_storage() -> None:
    if not (TOKEN and DATASET):
        _load_local()
        return
    try:
        from huggingface_hub import CommitScheduler, HfApi, snapshot_download

        api = HfApi(token=TOKEN)
        api.create_repo(DATASET, repo_type="dataset", private=True, exist_ok=True)
        snapshot_download(
            DATASET,
            repo_type="dataset",
            local_dir=HIST,
            token=TOKEN,
            allow_patterns=["events/*.jsonl"],
        )
        with lock:
            for f in sorted((HIST / "events").glob("*.jsonl")):
                _load(f)
        _load_local()
        state["scheduler"] = CommitScheduler(
            repo_id=DATASET,
            repo_type="dataset",
            folder_path=LIVE,
            path_in_repo="events",
            every=3,
            private=True,
            token=TOKEN,
        )
        state["storage"] = f"saved to {DATASET} every 3 minutes"
    except Exception as e:  # keep collecting locally; the dashboard says why
        state["storage"] = f"local only: {type(e).__name__}: {e}"[:200]
        _load_local()


threading.Thread(target=_start_storage, daemon=True).start()


def _append(rows: list[dict[str, Any]]) -> None:
    sch = state["scheduler"]
    with lock:
        ROWS.extend(rows)
        ctx = sch.lock if sch is not None else threading.Lock()
        with ctx, LIVE_FILE.open("a", encoding="utf-8") as f:
            for r in rows:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")


# ---------------------------------------------------------------- enrichment

_geo: dict[str, Any] = {}


def _db(name: str) -> Any:
    if name not in _geo:
        try:
            import maxminddb

            _geo[name] = maxminddb.open_database(str(HERE / "geo" / f"{name}.mmdb"))
        except Exception:
            _geo[name] = None
    return _geo[name]


def _where(ip: str) -> dict[str, Any]:
    out: dict[str, Any] = {}
    try:
        c = _db("city").get(ip) if _db("city") else None
        if c:
            out["city"] = (c.get("city") or {}).get("names", {}).get("en", "")
            subs = c.get("subdivisions") or []
            out["region"] = subs[0].get("names", {}).get("en", "") if subs else ""
            out["country"] = (c.get("country") or {}).get("names", {}).get("en", "")
            out["cc"] = (c.get("country") or {}).get("iso_code", "")
        a = _db("asn").get(ip) if _db("asn") else None
        if a:
            out["network"] = a.get("autonomous_system_organization", "")
    except Exception:
        pass
    return out


def _device(ua: str) -> dict[str, Any]:
    try:
        from user_agents import parse

        u = parse(ua)
        kind = "phone" if u.is_mobile else "tablet" if u.is_tablet else "computer"
        return {
            "browser": f"{u.browser.family} {u.browser.version_string}".strip(),
            "os": f"{u.os.family} {u.os.version_string}".strip(),
            "kind": kind,
            "model": u.device.family if u.device.family != "Other" else "",
            "bot": u.is_bot,
        }
    except Exception:
        return {"browser": ua[:80]}


def _ip(req: Request) -> str:
    fwd = req.headers.get("x-forwarded-for", "")
    return fwd.split(",")[0].strip() if fwd else (req.client.host if req.client else "")


# ---------------------------------------------------------------- collect

CORS = {
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Methods": "POST, GET, OPTIONS",
    "Access-Control-Allow-Headers": "Content-Type",
}
_hits: dict[str, list[float]] = {}


def _clean_ctx(ctx: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for k, v in list(ctx.items())[:50]:
        if isinstance(v, bool | int | float):
            out[_s(k, 30)] = v
        elif isinstance(v, dict):
            out[_s(k, 30)] = ", ".join(f"{_s(a, 20)}={_s(b, 80)}" for a, b in list(v.items())[:8])
        else:
            out[_s(k, 30)] = _s(v, 300)
    return out


def _s(x: Any, n: int = 200) -> str:
    return str(x)[:n] if x is not None else ""


@app.options("/e")
def e_options() -> Response:
    return Response(status_code=204, headers=CORS)


@app.post("/e")
async def collect(req: Request) -> Response:
    raw = await req.body()
    if len(raw) > 128_000:
        return Response(status_code=413, headers=CORS)
    ip = _ip(req)
    now = time.time()
    h = [t for t in _hits.get(ip, []) if now - t < 60]
    if len(h) > 120:  # a page sends a batch every few seconds at most
        return Response(status_code=429, headers=CORS)
    _hits[ip] = [*h, now]
    try:
        b = json.loads(raw)
        evs = b.get("ev") or []
        assert isinstance(evs, list)
    except Exception:
        return Response(status_code=400, headers=CORS)
    site, vid, sid, who = (
        _s(b.get("site"), 60),
        _s(b.get("vid"), 40),
        _s(b.get("sid"), 40),
        _s(b.get("who"), 60),
    )
    if not (vid and sid):
        return Response(status_code=400, headers=CORS)
    ts = int(now * 1000)
    rows: list[dict[str, Any]] = []
    if sid not in SEEN:
        SEEN.add(sid)
        ctx = b.get("ctx") if isinstance(b.get("ctx"), dict) else {}
        rows.append(
            {
                "k": "s",
                "ts": ts,
                "site": site,
                "vid": vid,
                "sid": sid,
                "who": who,
                "where": _where(ip),
                "dev": _device(req.headers.get("user-agent", "")),
                "ip": hashlib.sha256((SALT + ip).encode()).hexdigest()[:12],
                "ctx": _clean_ctx(ctx),
            }
        )
    for ev in evs[:200]:
        if not isinstance(ev, dict):
            continue
        p = ev.get("p") if isinstance(ev.get("p"), dict) else {}
        rows.append(
            {
                "k": "e",
                "ts": ts,
                "ct": ev.get("t") if isinstance(ev.get("t"), (int, float)) else ts,
                "site": site,
                "vid": vid,
                "sid": _s(ev.get("s"), 40) or sid,
                "who": who,
                "n": _s(ev.get("n"), 40),
                "p": {
                    _s(k, 40): (v if isinstance(v, (int, float, bool)) else _s(v))
                    for k, v in list(p.items())[:20]
                },
            }
        )
    if rows:
        _append(rows)
    return Response(status_code=204, headers=CORS)


@app.get("/t.js")
def tracker_js() -> Response:
    return Response(
        (HERE / "t.js").read_text(encoding="utf-8"),
        media_type="application/javascript",
        headers={**CORS, "Cache-Control": "public, max-age=300"},
    )


@app.get("/health")
def health() -> PlainTextResponse:
    geo = "yes" if _db("city") and _db("asn") else "no"
    saving = "yes" if state["scheduler"] else "no"
    tok = f"yes (secret {TOKEN_NAME})" if TOKEN else "no"
    return PlainTextResponse(
        f"ok\nlocation lookup: {geo}\nsaving to dataset: {saving}\n"
        f"HF_TOKEN secret found: {tok}\nstorage: {state['storage']}\n"
        f"visits loaded: {len({r.get('sid') for r in ROWS})}"
    )


# ---------------------------------------------------------------- dashboard

try:
    from huggingface_hub import attach_huggingface_oauth, parse_huggingface_oauth

    if os.environ.get("OAUTH_CLIENT_ID"):
        attach_huggingface_oauth(app)
except Exception:  # pragma: no cover
    parse_huggingface_oauth = None  # type: ignore


def _owner(req: Request) -> bool | None:
    """True: owner. False: signed in as someone else. None: not signed in."""
    if DEV_OPEN:
        return True
    if not os.environ.get("OAUTH_CLIENT_ID") or parse_huggingface_oauth is None:
        return None
    info = parse_huggingface_oauth(req)
    if info is None:
        return None
    return bool(OWNER) and info.user_info.preferred_username == OWNER


def sessions() -> list[dict[str, Any]]:
    by: dict[str, dict[str, Any]] = {}
    with lock:
        rows = list(ROWS)
    for r in rows:
        s = by.setdefault(
            r["sid"],
            {
                "sid": r["sid"],
                "vid": r.get("vid", ""),
                "site": r.get("site", ""),
                "who": "",
                "start": r["ts"],
                "end": r["ts"],
                "events": [],
            },
        )
        if r.get("who"):
            s["who"] = r["who"]
        s["start"], s["end"] = min(s["start"], r["ts"]), max(s["end"], r["ts"])
        if r["k"] == "s":
            for k in ("where", "dev", "ctx", "ip"):
                s[k] = r.get(k)
        else:
            s["events"].append({"t": r.get("ct", r["ts"]), "n": r.get("n"), "p": r.get("p", {})})
    out = []
    for s in by.values():
        ev = sorted(s["events"], key=lambda e: e["t"])
        s["events"] = ev
        # browser clock gives exact times (batches arrive late); trust it only when close to ours
        if (
            ev
            and abs(ev[0]["t"] - s["start"]) < 86_400_000
            and abs(ev[-1]["t"] - s["end"]) < 86_400_000
        ):
            s["start"], s["end"] = ev[0]["t"], ev[-1]["t"]
        hb = 15 * sum(1 for e in ev if e["n"] == "hb" and e["p"].get("vis") is not False)
        seen = sum(
            e["p"].get("seen_s", 0)
            for e in ev
            if e["n"] == "leave" and isinstance(e["p"].get("seen_s"), (int, float))
        )
        s["active_s"] = max(hb, seen)  # time the page was actually on screen
        out.append(s)
    return sorted(out, key=lambda s: -s["start"])


@app.get("/api/data")
def data(req: Request) -> JSONResponse:
    if _owner(req) is not True:
        return JSONResponse({"error": "sign in as the owner"}, status_code=403)
    return JSONResponse({"owner": OWNER, "storage": state["storage"], "sessions": sessions()})


@app.get("/", response_class=HTMLResponse)
def home(req: Request) -> Response:
    who = _owner(req)
    if who is True:
        return HTMLResponse((HERE / "dashboard.html").read_text(encoding="utf-8"))
    if who is False:
        return HTMLResponse(
            PAGE.format(
                body=f"Signed in, but this dashboard is only for <b>{OWNER}</b>. "
                "<a href='/oauth/huggingface/logout'>Sign out</a>"
            ),
            status_code=403,
        )
    if not os.environ.get("OAUTH_CLIENT_ID"):
        return HTMLResponse(
            PAGE.format(body="Sign-in is not set up (hf_oauth: true in README)."), status_code=503
        )
    return HTMLResponse(
        PAGE.format(
            body="<a class='b' href='/oauth/huggingface/login'>Sign in with Hugging Face</a>"
        )
    )


@app.get("/logout")
def logout() -> RedirectResponse:
    return RedirectResponse("/oauth/huggingface/logout")


PAGE = """<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
<title>Site analytics</title><style>body{{margin:0;min-height:100vh;display:grid;place-items:center;background:#0b0d12;
color:#e8eaf0;font:16px system-ui}}a{{color:#8ab4ff}}.b{{background:#2a2f3a;color:#fff;padding:12px 18px;border-radius:10px;
text-decoration:none;font-weight:600}}</style><div>{body}</div>"""
