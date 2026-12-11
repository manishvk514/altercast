// Demo page controls (owner only — the private Voice Studio). Everything the client sees on the
// recorded demo page is switched here. Each change is saved to settings.json on the demo Space;
// open copies of the page pick it up within 15 seconds without a reload.
import { useCallback, useEffect, useRef, useState } from "react";
import { api, type DemoPageClip, type DemoPageSettings } from "../net/api";
import { DemoLines } from "./DemoLines";

type Flag = "intro" | "caption" | "caption_details" | "badge" | "transcript" | "pipeline" | "stats" | "how" | "footer";

const PAGE_PARTS: { key: Flag; label: string; hint: string }[] = [
  { key: "intro", label: "One-line description", hint: "the sentence under the title" },
  { key: "caption", label: "Captions on the video", hint: "who is speaking + the words, as they are spoken" },
  { key: "caption_details", label: "Caption details", hint: "mood and original → character labels in the caption" },
  { key: "badge", label: "“Recorded demo” badge", hint: "pill above the title" },
  { key: "transcript", label: "Who said what", hint: "full list of lines beside the video" },
  { key: "pipeline", label: "What the engine is doing", hint: "per-line text, speaker, mood, voice steps" },
  { key: "stats", label: "Measured on this clip", hint: "line counts, speakers, timings" },
  { key: "how", label: "How it works", hint: "the explainer section" },
  { key: "footer", label: "Footer", hint: "bottom line with project link" },
];
const MODES: { key: keyof DemoPageSettings["modes"]; label: string }[] = [
  { key: "orig", label: "Original commentary" },
  { key: "over", label: "Character voices" },
  { key: "crowd", label: "Character voices + crowd only" },
];

export function DemoControl() {
  const [s, setS] = useState<DemoPageSettings | null>(null);
  const [clips, setClips] = useState<DemoPageClip[]>([]);
  const [url, setUrl] = useState<string | null>(null);
  const [state, setState] = useState<"idle" | "saving" | "saved" | "error">("idle");
  const [error, setError] = useState<string | null>(null);
  const [open, setOpen] = useState<string | null>(null);
  const timer = useRef<number | null>(null);

  useEffect(() => {
    api.demoPage().then((d) => {
      setS(d.settings);
      setClips(d.clips ?? []);
      setUrl(d.url);
    }).catch((e: Error) => setError(e.message));
  }, []);

  // save shortly after the last change, so quick clicks become one update
  const change = useCallback((next: DemoPageSettings) => {
    setS(next);
    setState("saving");
    if (timer.current) window.clearTimeout(timer.current);
    timer.current = window.setTimeout(() => {
      api.saveDemoPage(next).then((d) => {
        setS(d.settings);
        setState("saved");
        setError(null);
      }).catch((e: Error) => {
        setState("error");
        setError(e.message);
      });
    }, 600);
  }, []);

  if (error && !s) return <main className="mx-auto max-w-3xl px-4 py-10 text-peak">{error}</main>;
  if (!s) return <main className="mx-auto max-w-3xl px-4 py-10 text-muted">Loading…</main>;

  const shown = (id: string) => s.clips[id] !== false;
  const skipped = (id: string, n: number) => (s.skip_speakers[id] ?? []).includes(n);
  const nShown = clips.filter((c) => shown(c.id)).length;

  return (
    <main className="mx-auto max-w-4xl space-y-6 px-4 py-8 sm:px-6">
      <div className="flex flex-wrap items-end gap-3">
        <div className="min-w-0 flex-1">
          <h1 className="font-display text-2xl font-semibold">Demo page controls</h1>
          <p className="mt-1 text-sm text-muted">
            Choose exactly what the client sees. Changes save by themselves and show on open pages within 15 seconds.
          </p>
        </div>
        <span className="text-xs text-muted" data-testid="save-state">
          {state === "saving" ? "Saving…" : state === "saved" ? "Saved ✓" : state === "error" ? "Not saved" : ""}
        </span>
        {url && <a className="btn-ghost !py-1.5 text-xs" href={url} target="_blank" rel="noreferrer">Open client page ↗</a>}
      </div>
      {error && <p className="text-sm text-peak">{error}</p>}

      <Section title="Clips" note={nShown < 2 ? "With one clip shown, the clip picker is hidden." : undefined}>
        {clips.map((c) => (
          <div key={c.id} className="space-y-3 p-4">
            <Toggle label={c.title} on={shown(c.id)} disabled={shown(c.id) && nShown <= 1}
              onClick={() => change({ ...s, clips: { ...s.clips, [c.id]: !shown(c.id) } })} />
            {shown(c.id) && (
              <div className="ml-1 space-y-2 border-l border-white/[0.07] pl-4">
                <div className="text-xs text-muted">Speakers — re-voiced speakers are shown to the client as Speaker 1, Speaker 2 … (an original-voice speaker gets no voice card)</div>
                {c.speakers.map((sp) => (
                  <Toggle key={sp.n} small onText="Character voice" offText="Original voice" label={sp.name} hint={`${sp.lines} line${sp.lines === 1 ? "" : "s"}`} on={!skipped(c.id, sp.n)}
                    onClick={() => {
                      const cur = s.skip_speakers[c.id] ?? [];
                      const next = skipped(c.id, sp.n) ? cur.filter((x) => x !== sp.n) : [...cur, sp.n];
                      change({ ...s, skip_speakers: { ...s.skip_speakers, [c.id]: next } });
                    }} />
                ))}
                <button type="button" className="btn-ghost !py-1 text-xs" onClick={() => setOpen(open === c.id ? null : c.id)}>
                  {open === c.id ? "Close line check" : "Check lines & speakers by ear"}
                </button>
              </div>
            )}
            {open === c.id && <DemoLines cid={c.id} site={url} />}
          </div>
        ))}
      </Section>

      <p className="text-sm text-muted">Which voices appear is set in the <b className="text-ink">Voice Library</b> tab (In app / Hidden) — that one switch covers the app and this page.</p>

      <Section title="Sound options offered">
        {MODES.map((m) => {
          const on = s.modes[m.key];
          const last = on && Object.values(s.modes).filter(Boolean).length <= 1;
          return <div key={m.key} className="p-4"><Toggle label={m.label} on={on} disabled={last}
            onClick={() => change({ ...s, modes: { ...s.modes, [m.key]: !on } })} /></div>;
        })}
      </Section>

      <Section title="Page parts">
        {PAGE_PARTS.map((p) => (
          <div key={p.key} className="p-4">
            <Toggle label={p.label} hint={p.hint} on={s[p.key]} disabled={p.key === "caption_details" && !s.caption}
              onClick={() => change({ ...s, [p.key]: !s[p.key] })} />
          </div>
        ))}
        <div className="p-4">
          <Toggle label="Full footage credit" hint="off: one short line (the footage licence needs at least this)" on={s.credit === "full"}
            onClick={() => change({ ...s, credit: s.credit === "full" ? "short" : "full" })} />
        </div>
      </Section>
    </main>
  );
}

function Section({ title, note, children }: { title: string; note?: string; children: React.ReactNode }) {
  return (
    <section className="rounded-2xl border border-white/[0.07] bg-white/[0.02]">
      <div className="flex items-baseline gap-3 border-b border-white/[0.06] px-4 py-3">
        <h2 className="font-semibold">{title}</h2>
        {note && <span className="text-xs text-muted">{note}</span>}
      </div>
      <div className="divide-y divide-white/[0.05]">{children}</div>
    </section>
  );
}

function Toggle({ label, hint, on, disabled, small, onText = "Shown", offText = "Hidden", onClick }: {
  label: string; hint?: string; on: boolean; disabled?: boolean; small?: boolean; onText?: string; offText?: string;
  onClick: () => void;
}) {
  return (
    <div className="flex items-center gap-4">
      <div className="min-w-0 flex-1">
        <div className={small ? "text-sm" : "font-medium"}>{label}</div>
        {hint && <div className="text-xs text-muted">{hint}</div>}
      </div>
      <button type="button" role="switch" aria-checked={on} aria-label={label} disabled={disabled} onClick={onClick}
        className={`flex items-center gap-2 rounded-full border px-3 py-1.5 text-xs font-semibold transition disabled:opacity-50 ${
          on ? "border-ok/50 bg-ok/10 text-ok" : "border-white/10 text-muted"}`}>
        <span className={`h-2 w-2 rounded-full ${on ? "bg-ok" : "bg-muted"}`} />
        {on ? onText : offText}
      </button>
    </div>
  );
}
