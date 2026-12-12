"""Keep the recorded demo page's voices in step with the voice library (one place to control).

The demo (`<owner>/voice-changer-app-demo`, a static Space) plays pre-made audio: every line of
every clip spoken in every voice. Its built-in voices stay as they are.
Cloned voices follow the library:

* a voice set to **In app** in the Voice Studio is spoken on every line of every demo clip (same
  emotion and slot fitting as demo/build_clip.py) and added to the demo's voice pickers;
* a voice set to **Hidden** or **deleted** is taken off the demo (its audio files removed);
* a renamed voice gets its new name on the demo.

It runs inside the Voice Studio (role `studio`), the one server that has the Fish key and write
access: a check every few minutes and right after every change in the Studio. Each clip is
changed in one commit. A voice is only added when every line came out in that voice (never the
offline stand-in voice); otherwise it is tried again on the next round.

`LCV_DEMO_SPACE` names the demo Space (default `<owner>/voice-changer-app-demo`;
`dir:/path` for a local folder, used by tests); `LCV_DEMO_SYNC=0` turns this off.
"""

from __future__ import annotations

import json
import os
import subprocess
import tempfile
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any, Protocol

import numpy as np

from engine.voices_custom import PREFIX

SR = 44100
MAX_TEMPO = 1.6  # a character line is sped up at most this much to fit its slot
KBPS = 96

# speak(text, voice_id, emotion) -> (audio float32 mono, sample rate); raises if the voice could
# not be used for real (e.g. Fish down and the stand-in voice was used).
Speak = Callable[[str, str, str], tuple[np.ndarray, int]]


# ---------------------------------------------------------------- where the demo lives
class Site(Protocol):
    name: str

    def read(self, path: str) -> bytes | None: ...

    def commit(self, add: dict[str, Path], delete: list[str], message: str) -> None: ...


class DirSite:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.name = f"dir:{root}"

    def read(self, path: str) -> bytes | None:
        p = self.root / path
        return p.read_bytes() if p.exists() else None

    def commit(self, add: dict[str, Path], delete: list[str], message: str) -> None:
        for dst, src in add.items():
            (self.root / dst).parent.mkdir(parents=True, exist_ok=True)
            (self.root / dst).write_bytes(src.read_bytes())
        for d in delete:
            (self.root / d).unlink(missing_ok=True)


class SpaceSite:
    """A static Hugging Face Space."""

    def __init__(self, repo_id: str, token: str) -> None:
        from huggingface_hub import HfApi

        self.repo_id = repo_id
        self.api = HfApi(token=token)
        self.name = f"space:{repo_id}"

    def read(self, path: str) -> bytes | None:
        from huggingface_hub import hf_hub_download

        if path not in set(self.api.list_repo_files(self.repo_id, repo_type="space")):
            return None
        p = hf_hub_download(self.repo_id, path, repo_type="space", token=self.api.token,
                            force_download=True)  # fmt: skip
        return Path(p).read_bytes()

    def commit(self, add: dict[str, Path], delete: list[str], message: str) -> None:
        from huggingface_hub import CommitOperationAdd, CommitOperationDelete

        existing = set(self.api.list_repo_files(self.repo_id, repo_type="space"))
        ops: list[Any] = [CommitOperationAdd(path_in_repo=d, path_or_fileobj=str(s))
                          for d, s in add.items()]  # fmt: skip
        ops += [CommitOperationDelete(path_in_repo=d) for d in delete if d in existing]
        if ops:
            self.api.create_commit(self.repo_id, operations=ops, commit_message=message,
                                   repo_type="space")  # fmt: skip


def site_from_env() -> Site | None:
    if os.environ.get("LCV_DEMO_SYNC", "1") == "0":
        return None
    spec = os.environ.get("LCV_DEMO_SPACE", "").strip()
    if spec.startswith("dir:"):
        return DirSite(Path(spec[4:]).expanduser())
    token = os.environ.get("HF_TOKEN", "").strip()
    if not token:
        return None
    if not spec:
        owner = os.environ.get("SPACE_ID", "").split("/")[0]
        owner = owner or os.environ.get("SPACE_AUTHOR_NAME", "")
        if not owner:
            return None
        spec = f"{owner}/voice-changer-app-demo"
    return SpaceSite(spec, token)


# ---------------------------------------------------------------- audio helpers
def trim_silence(audio: np.ndarray, sr: int, floor_db: float = -40.0) -> np.ndarray:
    """Drop the quiet lead-in and tail a TTS engine adds (keeps 40 ms either side)."""
    if not len(audio):
        return audio
    hop = max(1, sr // 100)
    frames = np.abs(audio[: len(audio) // hop * hop]).reshape(-1, hop).max(axis=1)
    if not len(frames) or frames.max() <= 0:
        return audio
    loud = np.flatnonzero(frames > frames.max() * 10 ** (floor_db / 20))
    pad = int(0.04 * sr)
    return audio[max(0, loud[0] * hop - pad) : min(len(audio), (loud[-1] + 1) * hop + pad)]


def slot(lines: list[dict[str, Any]], i: int, duration: float) -> float:
    """Seconds line i may use: until the next line starts (any speaker), so voices never overlap."""
    nxt = float(lines[i + 1]["start"]) if i + 1 < len(lines) else duration
    return max(0.3, nxt - float(lines[i]["start"]) - 0.08)


def fit(audio: np.ndarray, sr: int, window: float) -> tuple[np.ndarray, float]:
    """Fit a spoken line into its slot: trim silence, speed up (at most MAX_TEMPO), resample to
    SR. Anything still longer than the slot is faded out at its end, so it can never run into
    the next line."""
    audio = trim_silence(audio.astype(np.float32), sr)
    dur = len(audio) / sr
    tempo = min(MAX_TEMPO, max(1.0, dur / max(0.3, window)))
    out = subprocess.run(
        ["ffmpeg", "-v", "error", "-f", "f32le", "-ar", str(sr), "-ac", "1", "-i", "-",
         "-filter:a", f"atempo={tempo:.3f}", "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"],
        input=audio.tobytes(), capture_output=True, check=True,
    ).stdout  # fmt: skip
    y = np.frombuffer(out, dtype=np.float32).copy()
    limit = int(window * SR)
    if len(y) > limit:
        y = y[:limit]
        fade = min(len(y), int(0.12 * SR))
        y[len(y) - fade :] *= np.linspace(1.0, 0.0, fade, dtype=np.float32)
    return y, tempo


def to_mp3(audio: np.ndarray, path: Path) -> None:
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", "-",
         "-b:a", f"{KBPS}k", str(path)],
        input=audio.astype(np.float32).tobytes(), check=True,
    )  # fmt: skip


def description(v: dict[str, Any]) -> str:
    return "pro clone" if v.get("tier") == "pro" else "cloned voice"


# ---------------------------------------------------------------- the sync
class DemoSync:
    def __init__(self, site: Site | None, speak: Speak | None,
                 wanted: Callable[[], list[dict[str, Any]]],
                 hidden: Callable[[], set[str]] = set) -> None:  # fmt: skip
        self.site = site
        self.speak = speak
        self.wanted = wanted  # library voices that are "In app": [{voice_id, name, tier}, …]
        self.hidden = hidden  # built-in voices hidden in the Studio (their audio stays on the demo)
        self.state = "off" if site is None else "waiting"
        self.last_run: float | None = None
        self.error: str | None = None
        self.progress = ""
        self.voices: list[str] = []  # custom voices on the demo after the last run
        self._lock = threading.Lock()
        self._kick = threading.Event()

    @property
    def enabled(self) -> bool:
        return self.site is not None and self.speak is not None

    def status(self) -> dict[str, Any]:
        return {"enabled": self.enabled, "where": self.site.name if self.site else None,
                "state": self.state, "progress": self.progress, "last_run": self.last_run,
                "error": self.error, "voices": self.voices}  # fmt: skip

    def kick(self) -> None:
        """Run soon (after a change in the Studio)."""
        self._kick.set()

    def loop(self, every_s: float = 300.0) -> None:
        while True:
            self.run_once()
            self._kick.wait(every_s)
            self._kick.clear()
            time.sleep(2.0)  # let a burst of changes settle

    def run_once(self) -> bool:
        """One pass over every demo clip. Returns True if the demo changed."""
        if not self.enabled:
            return False
        with self._lock:
            self.state, self.error = "checking", None
            try:
                changed = self._run()
                self.state = "up to date"
                return changed
            except Exception as e:  # keep the demo as it is; report and retry next round
                self.state, self.error = "problem", f"{type(e).__name__}: {e}"[:300]
                return False
            finally:
                self.last_run, self.progress = time.time(), ""

    def _run(self) -> bool:
        assert self.site is not None
        raw = self.site.read("clips.json")
        if raw is None:
            raise FileNotFoundError("the demo has no clips.json")
        want = {v["voice_id"]: v for v in self.wanted() if v["voice_id"].startswith(PREFIX)}
        changed, on_demo = False, set(want)
        for c in json.loads(raw):
            changed |= self._clip(c["id"], want, on_demo)
        self.voices = sorted(on_demo)
        return changed

    def _clip(self, cid: str, want: dict[str, dict[str, Any]], on_demo: set[str]) -> bool:
        assert self.site is not None and self.speak is not None
        raw = self.site.read(f"clips/{cid}/clip.json")
        if raw is None:
            return False
        cj = json.loads(raw)
        lines = cj["lines"]
        vlist: list[list[str]] = cj.get("voice_list") or [[v, v, ""] for v in lines[0]["voices"]]
        have = {v[0] for v in vlist if v[0].startswith(PREFIX)}
        add, drop = [v for v in want if v not in have], sorted(have - set(want))
        renamed = [x for x in vlist if x[0] in want and x[1] != want[x[0]]["name"]]
        # built-in voices are only shown or hidden: their audio stays, so showing is instant
        base = cj.get("builtin_voice_list") or [x for x in vlist if not x[0].startswith(PREFIX)]
        hidden = self.hidden()
        shown = [x for x in base if x[0] not in hidden]
        if not shown and not (set(want) & (have | set(add))):
            shown = base  # never leave the demo without a voice
        builtin = [x[0] for x in shown] != [x[0] for x in vlist if not x[0].startswith(PREFIX)]
        missing = any(
            v not in ln["voices"]
            for ln in lines
            for v in [x[0] for x in shown] + [x for x in have if x in want]
        )
        if not (add or drop or renamed or builtin or missing):
            return False

        files: dict[str, Path] = {}
        deletes: list[str] = []
        tmp = Path(tempfile.mkdtemp(prefix="demo_sync_"))
        added = []
        speak = self.speak

        def speak_lines(v: str, label: str, idx: list[int]) -> bool:
            """Speak lines idx in voice v; all or nothing (a failure leaves the clip as it was)."""
            made: dict[str, Path] = {}
            entries: dict[str, dict[str, Any]] = {}
            try:
                for n, i in enumerate(idx):
                    ln = lines[i]
                    self.progress = f"{label} on {cid}: line {n + 1} of {len(idx)}"
                    audio, sr = speak(ln["text"], v, ln.get("emotion") or "neutral")
                    fitted, tempo = fit(audio, sr, slot(lines, i, cj["duration"]))
                    name = f"lines/{ln['id']}_{v}.mp3"
                    to_mp3(fitted, tmp / f"{ln['id']}_{v}.mp3")
                    made[f"clips/{cid}/{name}"] = tmp / f"{ln['id']}_{v}.mp3"
                    entries[ln["id"]] = {"file": name, "dur": round(len(fitted) / SR, 2),
                                         "tempo": round(tempo, 2)}  # fmt: skip
            except Exception as e:  # this voice waits for the next round; others go ahead
                self.error = f"{label}: {type(e).__name__}: {e}"[:300]
                return False
            for i in idx:
                lines[i]["voices"][v] = entries[lines[i]["id"]]
            files.update(made)
            return True

        for v in add:
            if not speak_lines(v, want[v]["name"], list(range(len(lines)))):
                on_demo.discard(v)
                continue
            vlist.append([v, want[v]["name"], description(want[v])])
            added.append(want[v]["name"])
        repaired = []
        for v, label in [(x[0], x[1]) for x in shown] + [
            (x, want[x]["name"]) for x in have if x in want
        ]:  # lines re-cut since the voice was made: speak just those
            gap = [i for i, ln in enumerate(lines) if v not in ln["voices"]]
            if gap and speak_lines(v, label, gap):
                repaired.append(label)
        for v in drop:
            for ln in lines:
                gone = ln["voices"].pop(v, None)
                if gone:
                    deletes.append(f"clips/{cid}/{gone['file']}")
            vlist = [x for x in vlist if x[0] != v]
            dv = cj.get("default_voices") or {}
            cj["default_voices"] = {k: x for k, x in dv.items() if x != v}
        for x in renamed:
            x[1] = want[x[0]]["name"]
        if not (added or drop or renamed or builtin or repaired):
            return False
        cj["builtin_voice_list"] = base
        cj["voice_list"] = shown + [x for x in vlist if x[0].startswith(PREFIX)]
        (tmp / "clip.json").write_text(json.dumps(cj, indent=1))
        files[f"clips/{cid}/clip.json"] = tmp / "clip.json"
        parts = [f"add {', '.join(added)}" if added else "",
                 f"remove {', '.join(drop)}" if drop else "",
                 "rename" if renamed else "",
                 "built-in voices shown/hidden" if builtin else "",
                 f"re-spoke new lines in {', '.join(repaired)}" if repaired else ""]  # fmt: skip
        self.progress = f"saving {cid}"
        what = "; ".join(p for p in parts if p)
        self.site.commit(files, deletes, f"Voice Studio: {what} ({cid})")
        for p in tmp.iterdir():
            p.unlink()
        tmp.rmdir()
        return True


# ---------------------------------------------------------------- what the client sees
# settings.json on the demo Space; the page re-reads it every 15 s (demo/site/index.html).
DEFAULT_SETTINGS: dict[str, Any] = {
    "clips": {},  # clip id -> shown (missing = shown)
    "modes": {"orig": True, "over": True, "crowd": False},  # sound options offered
    "badge": True,  # "Recorded demo · processed at live speed" pill
    "intro": True,  # one-line description under the title
    "caption": True,  # caption on the video: who is speaking + the words
    "caption_details": True,  # mood and original→character chips in the caption
    "transcript": True,  # "Who said what" list beside the video, follows playback
    "pipeline": True,  # "What the engine is doing on this line"
    "stats": False,  # "Measured on this clip"
    "how": False,  # "How it works"
    "footer": False,  # footer line
    "credit": "short",  # footage credit: "short" (required by the licence) or "full"
    "skip_speakers": {},  # clip id -> speaker numbers kept in their own voice (e.g. announcer)
}
_BOOL = ("badge", "intro", "caption", "caption_details", "transcript", "pipeline", "stats", "how",
         "footer")  # fmt: skip


def clean_settings(raw: dict[str, Any]) -> dict[str, Any]:
    """Merge onto the defaults and keep only known keys with the right types."""
    out: dict[str, Any] = json.loads(json.dumps(DEFAULT_SETTINGS))
    for k in _BOOL:
        if k in raw:
            out[k] = bool(raw[k])
    if raw.get("credit") in ("short", "full"):
        out["credit"] = raw["credit"]
    if isinstance(raw.get("clips"), dict):
        out["clips"] = {str(c): bool(v) for c, v in raw["clips"].items()}
    if isinstance(raw.get("modes"), dict):
        out["modes"] = {m: bool(raw["modes"].get(m, out["modes"][m])) for m in out["modes"]}
        if not any(out["modes"].values()):
            out["modes"]["over"] = True  # always at least one way to listen
    if isinstance(raw.get("skip_speakers"), dict):
        out["skip_speakers"] = {
            str(c): sorted({int(n) for n in v})
            for c, v in raw["skip_speakers"].items()
            if isinstance(v, list)
        }
    return out


def read_settings(site: Site) -> dict[str, Any]:
    raw = site.read("settings.json")
    try:
        return clean_settings(json.loads(raw) if raw else {})
    except ValueError:
        return clean_settings({})


def write_settings(site: Site, raw: dict[str, Any]) -> dict[str, Any]:
    s = clean_settings(raw)
    tmp = Path(tempfile.mkdtemp(prefix="demo_settings_")) / "settings.json"
    tmp.write_text(json.dumps(s, indent=1))
    site.commit({"settings.json": tmp}, [], "Voice Studio: demo page settings")
    tmp.unlink()
    tmp.parent.rmdir()
    return s


def clips_overview(site: Site) -> list[dict[str, Any]]:
    """Each demo clip with its speakers (number, name, lines) for the control page."""
    out = []
    for c in json.loads(site.read("clips.json") or b"[]"):
        raw = site.read(f"clips/{c['id']}/clip.json")
        if raw is None:
            continue
        cj = json.loads(raw)
        names = cj.get("speaker_names") or {}
        spk = sorted({ln.get("speaker", 1) for ln in cj["lines"]})
        speakers = [
            {"n": n, "name": names.get(str(n)) or f"Speaker {n}",
             "lines": sum(ln.get("speaker", 1) == n for ln in cj["lines"])}
            for n in spk
        ]  # fmt: skip
        out.append({
            "id": c["id"],
            "title": c.get("title") or cj.get("title") or c["id"],
            "speakers": speakers,
        })  # fmt: skip
    return out


# ---------------------------------------------------------------- owner's line check
def clip_lines(site: Site, cid: str) -> dict[str, Any]:
    """One demo clip's lines, for the owner to check speakers and words by ear."""
    raw = site.read(f"clips/{cid}/clip.json")
    if raw is None:
        raise KeyError(cid)
    cj = json.loads(raw)
    keep = ("id", "start", "end", "speaker", "speaker_conf", "checked", "emotion", "text")
    return {
        "id": cid,
        "title": cj.get("title", cid),
        "speaker_names": cj.get("speaker_names") or {},
        "lines": [{k: ln.get(k) for k in keep} for ln in cj["lines"]],
    }


def save_clip_lines(
    site: Site, cid: str, edits: list[dict[str, Any]], names: dict[str, str] | None = None
) -> dict[str, Any]:
    """Apply the owner's checks: a new speaker needs no new audio (every line is already spoken
    in every voice); changed words drop that line's audio so the Studio speaks it again."""
    raw = site.read(f"clips/{cid}/clip.json")
    if raw is None:
        raise KeyError(cid)
    cj = json.loads(raw)
    by_id = {ln["id"]: ln for ln in cj["lines"]}
    deletes: list[str] = []
    for e in edits:
        ln = by_id.get(str(e.get("id")))
        if ln is None:
            continue
        if "speaker" in e:
            n = int(e["speaker"])
            if not 1 <= n <= 8:
                raise ValueError("speaker must be 1–8")
            ln["speaker"] = n
        text = str(e.get("text", ln["text"])).strip()
        if text and text != ln["text"]:
            ln["text"] = text
            deletes += [f"clips/{cid}/{v['file']}" for v in ln["voices"].values()]
            ln["voices"] = {}
        if e.get("checked"):
            ln["checked"] = True
    if names:
        clean = {str(k): str(v).strip()[:40] for k, v in names.items()}
        cj["speaker_names"] = {k: v for k, v in clean.items() if v}
    cj["speakers"] = max(ln["speaker"] for ln in cj["lines"])
    tmp = Path(tempfile.mkdtemp(prefix="demo_lines_")) / "clip.json"
    tmp.write_text(json.dumps(cj, indent=1))
    site.commit({f"clips/{cid}/clip.json": tmp}, deletes, f"Voice Studio: lines checked ({cid})")
    tmp.unlink()
    tmp.parent.rmdir()
    return clip_lines(site, cid)
