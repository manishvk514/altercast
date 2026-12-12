# Voice library: cloned voices that never disappear, managed only by you

**Problem:** a Hugging Face Space's disk is wiped on every restart, and cloned voices were files on
that disk — so they vanished. Anyone using the app could also clone or delete voices.

**Fix:**

```
   You (owner)                                    Everyone else
┌────────────────────────┐   saves    ┌──────────────────────────┐   reads every minute   ┌──────────────────────┐
│ Voice Studio            │ ────────▶ │ Voice library             │ ─────────────────────▶ │ Altercast app          │
│ private Space (only you)│           │ private HF dataset        │                        │ public Space           │
│ clone · keep/hide · del │ ◀──────── │ <you>/altercast-voices    │                        │ voices read-only       │
└────────────────────────┘           └──────────────────────────┘                        └──────────────────────┘
```

- **Voice library** — a *private* Hugging Face dataset, created automatically
  (`manishvk18/altercast-voices`). Permanent, versioned, free. Restarts never touch it.
- **Voice Studio** — a second, *private* Space (a duplicate of the app with `LCV_ROLE=studio`).
  Only you can open it. Clone voices (instant or professional), then choose **In app** / **Hidden**,
  or **Delete**. Every change is saved to the library immediately.
- **The app** — only *uses* voices: it shows the ones marked In app and picks up Studio changes
  within a minute (or immediately after a restart). Cloning and deleting are switched off there.
- Both Spaces update themselves from GitHub, like now.

## Set-up: one secret, the app does the rest

1. Open **https://huggingface.co/settings/tokens** → **Create new token** → Token type **Write**
   → name `altercast` → **Create token** → copy it (starts with `hf_`). Never paste it in a chat.
2. Open **https://huggingface.co/spaces/manishvk18/live-character-voice/settings** →
   *Variables and secrets* → **New secret** → Name `HF_TOKEN`, Value = the token → **Save**.

The Space restarts and then sets everything up by itself (engine/studio_setup.py):
- creates the private voice library `manishvk18/altercast-voices`;
- creates the private Space `manishvk18/altercast-voice-studio` (role `studio`, same keys) — or, if
  it exists, makes it private and sets its role. First start of the Studio takes 15–20 minutes;
- from then on the app's voices are read-only and come from the library.
`/api/health` → `voice_library` shows the result (`studio.state`, `voices`, `error`).

Voices that are on the app's disk at that moment are lost by this restart (as with every restart
until now) unless you first paste the token in the app's **Keys** dialog (needs `LCV_ADMIN_CODE`),
which saves them to the library before restarting. Other Spaces with "studio" in the name
(earlier manual duplicates) are never touched; they are listed as `studio.strays` — delete them
in their own Settings → *Delete this Space*.

## Daily use
- **Clone:** Studio → **Clone a voice** → instant (6–15 s) or professional (1–10 min). Saved at once.
- **Choose what the app offers:** Studio → **Voice Library** → **In app** / **Hidden**.
- **Remove:** **Delete** (removes it from the library and, within a minute, from the app).
- **Check:** the Studio shows where voices are stored and when it last synced; the app's health
  (`/api/health` → `voice_library`) shows `role: "app"`, `can_edit: false`.

## Built-in voices: shown or hidden the same way
The Voice Library has a **Built-in voices** section (Hype Host, The Veteran, Coach and Spark), with
**In app** / **Hidden** switches and **Hide all built-in voices**. The setting is saved in the library
(`builtins.json`). The app checks the library every 10 s, so a hidden voice leaves the app's voice
pickers within about 10 s. Open pages refresh their voice list every 10 s. New sessions never give a
speaker a hidden voice. On the demo page a hidden built-in voice leaves the pickers within a minute, and
its audio is kept, so showing it again is just as fast. The app always keeps at least one voice: the last
one cannot be hidden. A session that is already running keeps the voices it started with.

## The recorded demo page follows the same switches
The demo page (`<owner>/voice-changer-app-demo`) plays pre-made audio, so voices there are made ahead of
time. The Voice Studio keeps it in step with the library (`engine/demo_sync.py`):
- **In app** → the voice is spoken on every line of every demo clip (same emotion and slot fitting
  as `demo/build_clip.py`) and appears in the demo's voice pickers — usually within a few minutes.
- **Hidden** or **Delete** → the voice and its audio files are taken off the demo.
- Renaming a voice renames it on the demo. The demo's built-in voices are never changed.
- It checks right after every change and every 5 minutes; **Voice Library → Update demo now** runs
  it at once and shows progress. A voice is added only if every line came out in that voice (never
  the offline stand-in); otherwise it is retried on the next round and the problem is shown.
- `LCV_DEMO_SPACE` (default `<owner>/voice-changer-app-demo`, or `dir:/path`) and `LCV_DEMO_SYNC=0` (off).
  The Studio's `HF_TOKEN` must be able to write to the demo Space (a write token on the same
  account can).

## What the client sees on the demo page
The Voice Studio's **Demo page** tab switches every part of the recorded demo page: clips, sound options, page
parts, credit length, and which speakers keep their original voice. It saves `settings.json` on the demo Space,
and open pages pick it up within 15 s. See `engine/demo_sync.py` (`DEFAULT_SETTINGS`) for every key.

## For later (website / other hosting)
The library is behind a small interface (`engine/voice_library.py`): today a Hugging Face dataset;
`LCV_VOICE_LIBRARY=dir:/path` uses any folder or persistent disk instead. Any future host just
points at the same library — the voices follow.

## Settings reference
| Setting | Where | Meaning |
|---|---|---|
| `HF_TOKEN` | secret, both Spaces | Hugging Face **write** token (stores the library) |
| `LCV_ROLE` | variable | `studio` (Voice Studio), `app` (default on a Space with a library), `all` (local dev) |
| `LCV_VOICE_LIBRARY` | variable, optional | `owner/name` dataset (default `<space owner>/altercast-voices`) or `dir:/path` |
| `LCV_DEMO_SPACE` | variable, Studio, optional | demo page Space (default `<owner>/voice-changer-app-demo`) or `dir:/path` |
| `LCV_DEMO_SYNC` | variable, Studio, optional | `0` stops the demo page from following the library |
| `LCV_VOICES_DIR` | variable, optional | this server's working copy of the voices |

## Voice inbox: drop recordings in and the Studio trains them
Put `inbox/<stem>.mp3` (45 s – 15 min of one voice) and `inbox/<stem>.json` with
`{"name": "…", "consent": true}` into the library dataset. Within about a minute the Voice Studio runs the
same professional cloning as **Clone a voice → Professional**, saves the voice as **In app**, and
removes the two files. The app and the demo page then follow on their own. A failed item stays, with
`"error"` written into its note; to retry it, remove that field. The status is in `/api/voices/library` → `inbox`
(`engine/voice_inbox.py`).
