"""Build the client MVP (client preview edition of the web app) and publish it to its static Space.

Usage: .venv/bin/python scripts/deploy_client_mvp.py   (needs a Hugging Face write token in HF_TOKEN)
The app talks to the main engine; sessions opened with the client code get the preview limits
set in the Control Centre. See docs/EDITIONS.md.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from huggingface_hub import HfApi

SPACE = "manishvk18/voice-changer-app"
ENGINE = "https://manishvk18-live-character-voice.hf.space"
README = """---
title: Voice Changer App
emoji: 🎙️
colorFrom: indigo
colorTo: blue
sdk: static
pinned: false
---
"""


def main() -> None:
    web = Path(__file__).resolve().parent.parent / "web"
    out = Path(tempfile.mkdtemp(prefix="client-mvp-"))
    env = {**os.environ, "VITE_EDITION": "preview", "VITE_API_BASE": ENGINE}
    subprocess.run(["npx", "vite", "build", "--outDir", str(out), "--emptyOutDir"], cwd=web,
                   env=env, check=True)  # fmt: skip
    for name in ("og.png", "icon-512.png", "favicon.svg", "privacy.html"):  # owner branding
        (out / name).unlink(missing_ok=True)
    (out / "README.md").write_text(README)
    api = HfApi(token=os.environ.get("HF_TOKEN"))
    api.create_repo(SPACE, repo_type="space", space_sdk="static", exist_ok=True)
    api.upload_folder(repo_id=SPACE, repo_type="space", folder_path=str(out),
                      commit_message="Client MVP build", delete_patterns=["assets/*"])  # fmt: skip
    shutil.rmtree(out)
    print(f"published https://{SPACE.replace('/', '-')}.static.hf.space")


if __name__ == "__main__":
    main()
