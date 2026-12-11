"""Voice inbox: drop recordings into the library and the Voice Studio trains them by itself.

Put a recording and a small note into the library's `inbox/` folder:

    inbox/<stem>.mp3        (or .wav/.flac/.m4a/.ogg — 45 s to 15 min of one voice)
    inbox/<stem>.json       {"name": "Nova Hart", "consent": true}

The Voice Studio (role `studio`, the only server with the Fish key and write access) checks the
inbox every minute. For each note it runs the same professional cloning as the Studio's
**Clone a voice → Professional** (engine/voices_pro.py: speech, main speaker, moods, test) and
saves the voice to the library as **In app**. From there the app and the demo page follow it.
Done items are removed from the inbox; a failed one stays, with the reason written into its
note (`"error"`), and is not retried until the note is fixed (remove the `error` field).

`consent` must be true: only voices you own, have permission for, or that are licensed for it.
"""

from __future__ import annotations

import contextlib
import json
import shutil
import tempfile
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

AUDIO = (".mp3", ".wav", ".flac", ".m4a", ".ogg")
Build = Callable[[str, Path], dict[str, Any]]  # (name, recording) -> voice meta (voice_id, …)


class Inbox:
    """The `inbox/` folder of a voice library backend (DirBackend or HubBackend)."""

    def __init__(self, backend: Any) -> None:
        self.backend = backend

    def _files(self) -> list[str]:
        if hasattr(self.backend, "api"):  # Hugging Face dataset
            files = self.backend.api.list_repo_files(self.backend.repo_id, repo_type="dataset")
            return [f for f in files if f.startswith("inbox/")]
        root = self.backend.root / "inbox"
        return [f"inbox/{p.name}" for p in root.iterdir()] if root.exists() else []

    def pending(self) -> list[tuple[str, str]]:
        """[(note path, audio path)] for notes without an error and with their recording."""
        files = set(self._files())
        out = []
        for note in sorted(f for f in files if f.endswith(".json")):
            stem = note[: -len(".json")]
            audio = next((stem + e for e in AUDIO if stem + e in files), None)
            if audio and not self.read_note(note).get("error"):
                out.append((note, audio))
        return out

    def fetch(self, path: str, dst_dir: Path) -> Path:
        dst = dst_dir / Path(path).name
        if hasattr(self.backend, "api"):
            from huggingface_hub import hf_hub_download

            src = hf_hub_download(self.backend.repo_id, path, repo_type="dataset",
                                  token=self.backend.token, local_dir=dst_dir)  # fmt: skip
            if Path(src) != dst:
                shutil.copy2(src, dst)
        else:
            shutil.copy2(self.backend.root / path, dst)
        return dst

    def read_note(self, note: str) -> dict[str, Any]:
        tmp = Path(tempfile.mkdtemp(prefix="inbox_note_"))
        try:
            return dict(json.loads(self.fetch(note, tmp).read_text()))
        except (OSError, ValueError):
            return {"error": "the note is not valid JSON"}
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def write_note(self, note: str, data: dict[str, Any]) -> None:
        body = json.dumps(data, indent=2).encode()
        if hasattr(self.backend, "api"):
            self.backend.api.upload_file(repo_id=self.backend.repo_id, repo_type="dataset",
                                         path_or_fileobj=body, path_in_repo=note,
                                         commit_message="inbox: note")  # fmt: skip
        else:
            (self.backend.root / note).write_bytes(body)

    def remove(self, paths: list[str], message: str) -> None:
        if hasattr(self.backend, "api"):
            from huggingface_hub import CommitOperationDelete

            ops = [CommitOperationDelete(path_in_repo=p) for p in paths]
            self.backend.api.create_commit(self.backend.repo_id, operations=ops,
                                           commit_message=message, repo_type="dataset")  # fmt: skip
        else:
            for p in paths:
                (self.backend.root / p).unlink(missing_ok=True)


class InboxTrainer:
    """Trains every pending inbox item, one at a time (the Studio has 2 CPUs)."""

    def __init__(self, inbox: Inbox | None, build: Build | None) -> None:
        self.inbox = inbox
        self.build = build
        self.state = "off" if inbox is None else "waiting"
        self.current = ""
        self.done: list[str] = []
        self.failed: dict[str, str] = {}
        self.last_check: float | None = None
        self._lock = threading.Lock()

    @property
    def enabled(self) -> bool:
        return self.inbox is not None and self.build is not None

    def status(self) -> dict[str, Any]:
        return {"enabled": self.enabled, "state": self.state, "current": self.current,
                "done": self.done, "failed": self.failed,
                "last_check": self.last_check}  # fmt: skip

    def loop(self, every_s: float = 60.0) -> None:
        while True:
            self.run_once()
            time.sleep(every_s)

    def run_once(self) -> int:
        """Train everything pending. Returns how many voices were made."""
        if not self.enabled:
            return 0
        assert self.inbox is not None and self.build is not None
        made = 0
        with self._lock:
            try:
                items = self.inbox.pending()
            except Exception as e:  # library unreachable: try again next minute
                self.state = f"problem: {type(e).__name__}: {e}"[:200]
                return 0
            for note, audio in items:
                tmp = Path(tempfile.mkdtemp(prefix="inbox_"))
                info = self.inbox.read_note(note)
                name = str(info.get("name") or Path(audio).stem)[:40]
                self.state, self.current = "training", name
                try:
                    if info.get("consent") is not True:
                        raise ValueError('the note needs "consent": true')
                    res = self.build(name, self.inbox.fetch(audio, tmp))
                    self.inbox.remove([note, audio], f"inbox: {name} trained")
                    self.done.append(f"{name} ({res.get('voice_id')})")
                    made += 1
                except Exception as e:  # keep the item, write why, don't retry it
                    why = f"{type(e).__name__}: {e}"[:300]
                    self.failed[name] = why
                    with contextlib.suppress(Exception):  # already reported in status
                        self.inbox.write_note(note, {**info, "error": why})
                finally:
                    shutil.rmtree(tmp, ignore_errors=True)
            self.state, self.current = "waiting", ""
            self.last_check = time.time()
        return made
