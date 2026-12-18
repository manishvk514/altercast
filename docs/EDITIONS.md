# Editions: the final product and the client preview

One codebase, one engine, two ways in:

| | Final product | Client preview (client MVP) |
|---|---|---|
| Link | `manishvk18-live-character-voice.hf.space` | `manishvk18-voice-changer-app.static.hf.space` (static front end, same engine) |
| Opened with | your access code | the client code you set in the Control Centre |
| Name shown | Altercast | "Voice Changer App" (editable) |
| Pages | everything | Studio and Live capture only |
| Faults | never | the levels set in the Control Centre |

The recorded demo already sent to the client (`manishvk18-voice-changer-app-demo`) is separate and
is not touched by any of this.

## How it works

- The Control Centre (Voice Studio → Control Centre) writes the preview settings into the private
  voice library (`builtins.json` → `"preview"`). Every engine mirrors it within a minute.
- The engine's access check accepts the client code only while the preview is on, and only for the
  client app's endpoints (sessions, clips, built-in voices, media, live socket). Owner pages
  (keys, voice library, demo page, Control Centre) answer 403 to it.
- Sessions opened with the client code carry the preview profile. Each fault is decided by a hash
  of (session, line, fault), so the same clip with the same settings repeats the same mistakes.
- The client app is told only that it is a preview and its session limit. Fault settings and the
  fault log (`run.log`, never served) stay private.

## The faults and where they cross the line

The delay line starts from what we measured on the full product: felt delay about 0.5–1 s in
Synced mode (Quality Lab, synthetic_match). Broadcast research on sound/picture offset (ITU-R
BT.1359) puts "detectable" at +45 ms / −125 ms and "acceptable" at +90 ms / −185 ms for lip sync.
A re-voiced commentary line is not lip sync, so people tolerate far more; the levels below are our
working guidelines, not a standard.

| Fault | Hardly noticed | Noticeable, still usable | Feels broken |
|---|---|---|---|
| Voice delay (felt, incl. the product's own ~0.8 s) | ≤ 2 s | 2.5–4 s | > 5 s |
| Speaker mix-ups | ≤ 3 % | 6–8 % | > 15 % |
| Misheard words | ≤ 5 % | ~10 % | > 20 % |
| Skipped lines | ≤ 2 % | 4–6 % | > 10 % |
| Flat emotion | ≤ 20 % | 40 % | > 70 % |
| Voice change lag | 0 lines | 1–2 lines | > 3 lines |

Presets: Light (1.0 ± 0.5 s, 4 % swaps, 3 % words, 2 % skips, 20 % flat, lag 1), Medium — suggested —
(2.0 ± 1.0 s, 8 %, 6 %, 4 %, 40 %, lag 2, 15 min limit), Heavy (3.5 ± 1.5 s, 14 %, 10 %, 8 %, 70 %,
lag 3, 10 min limit).

The delay is added to when each line plays, so it is felt in both Live and Synced mode (Synced's
picture buffer would otherwise hide it), and it never pushes lines into the live-mode drop rule.
Speaker mix-ups favour short lines and lines right after a speaker change; word errors favour
names and numbers — the places real systems slip.

## Where real work does improve accuracy (true at scale, not for planted faults)

- Speaker ID on new commentators: enrolment clips per broadcaster, and a model tuned on
  broadcast audio, cut mix-ups on short lines.
- Player names and numbers: a per-match vocabulary (rosters, teams, venues) fed to the speech
  recogniser, and fine-tuning on sports commentary.
- Emotion: a classifier trained on labelled commentary moments instead of loudness rules.
- Delay: on-premise GPU models and streaming everything end to end.

Turning the preview faults off is a setting. Do not present it as the result of training.
