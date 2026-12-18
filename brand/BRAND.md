# Altercast — brand guide

**Name:** Altercast (alter ego + broadcast): the broadcast, in the voice you choose.
**Descriptor:** Live Character Voice · **Tagline:** *Any commentary. Any character. Live.*
**Short pitch:** Altercast re-voices live sports commentary in character voices — in sync with
the picture, with the crowd kept — in any browser tab.

## Logo
- `mark.svg` — app icon / mark: a white "A" whose crossbar is a live sound wave, on the signal
  gradient squircle. `mark-small.svg` — 16 px version (no wave).
- `wordmark.svg` — mark + lowercase "altercast" in Sora Bold, tight tracking (−4/150).
- Clear space: ¼ of the mark's height on every side. Minimum size: 16 px (small mark), 24 px (mark).
- Don't recolour the A, rotate, stretch, outline, or put the mark on a busy photo without a panel.

## Colour
| Token | Hex | Use |
|---|---|---|
| Midnight | `#070910` | page background |
| Panel | `#0F121B` | cards, panels |
| Raised | `#161A26` | hover, inputs |
| Ink | `#F4F6FB` | text |
| Muted | `#8B93A7` | secondary text |
| Signal violet | `#7C5CFF` | primary actions, focus |
| Indigo | `#5B4BFF` | gradient middle |
| Aqua | `#16C7D9` | live / speech, gradient end |
| Ember | `#FF6A3D` | peak emotion, record |
| Mint | `#34D399` | OK / connected |
Signature gradient: `linear-gradient(135deg, #8A6BFF 0%, #5B4BFF 55%, #16C7D9 100%)`.

## Type
Sora (headlines, 600–700, tight tracking) · Inter (UI text) · JetBrains Mono (numbers, timings).

## Voice
Confident, short, concrete. Measured numbers, never hype ("within 0.5 s", not "instant").

## App theme (2026-12-18, under review until client approval)
The app itself now uses a "floodlit broadcast gallery" theme; the logo keeps the gradient above.
Night-pitch navy `#0A111C` / panels `#111A29`, scoreboard amber `#FFB224` (actions, links, focus),
tally red `#FF3B30` (on air / go live only), commentary cyan `#3FD0E0` (speech), turf green
`#3DDC97` (OK). Type: Barlow Condensed (titles, all live numbers), Barlow (text), JetBrains Mono
(codes and paths only). Tokens live in `web/tailwind.config.ts` and `web/src/index.css`.
