// Control Centre (owner only — the private Voice Studio): every version of the product in one
// place, and the controls for the client preview link (the client's MVP). The preview settings are
// saved to the private voice library; every engine picks them up within a minute.
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api, type PreviewChange, type PreviewSettings } from "../net/api";
import { Dot } from "../ui/kit";

/* ------------------------------------------------------------------ versions */
interface Version {
  name: string;
  url: string;
  what: string;
  tag: string;
  tone: "locked" | "main" | "client" | "tool";
  probe?: boolean;
}
const VERSIONS: Version[] = [
  { name: "Client demo page", url: "https://manishvk18-voice-changer-app-demo.static.hf.space", tag: "Sent · frozen", tone: "locked", probe: true,
    what: "The recorded demo already sent to the client. Leave it as it is; change only what it shows from the Demo page tab." },
  { name: "Final product", url: "https://manishvk18-live-character-voice.hf.space", tag: "Main · keeps improving", tone: "main", probe: true,
    what: "The full app with your access code. Every improvement goes here first. No planted faults, ever." },
  { name: "Client MVP", url: "https://manishvk18-voice-changer-app.static.hf.space", tag: "Client preview", tone: "client", probe: true,
    what: "Same engine as the final product. Opened with the client code below, it runs with the preview limits you set here." },
  { name: "Visit analytics", url: "https://manishvk18-site-analytics.hf.space/dashboard", tag: "Tracking", tone: "tool", probe: true,
    what: "Who opened which page, when, from where, and what they did." },
  { name: "Control Centre", url: "https://huggingface.co/spaces/manishvk18/altercast-voice-studio", tag: "Private · this page", tone: "tool",
    what: "Voice library, demo page switches and the client preview. Only you can open it." },
  { name: "Source code", url: "https://github.com/manishvk514/altercast", tag: "GitHub", tone: "tool",
    what: "One codebase for every version. Pushing to main updates the final product and the client MVP." },
];
const TONE: Record<Version["tone"], string> = {
  locked: "border-white/15 text-muted",
  main: "border-ok/40 bg-ok/10 text-ok",
  client: "border-accent/40 bg-accent/10 text-accent",
  tool: "border-white/10 text-muted",
};

function useReachable(url: string, on: boolean): boolean | null {
  const [ok, setOk] = useState<boolean | null>(null);
  useEffect(() => {
    if (!on) return;
    const ctl = new AbortController();
    const t = window.setTimeout(() => ctl.abort(), 8000);
    // no-cors: we only learn that the host answered, which is all we need here
    fetch(url, { mode: "no-cors", signal: ctl.signal }).then(() => setOk(true)).catch(() => setOk(false)).finally(() => window.clearTimeout(t));
    return () => ctl.abort();
  }, [url, on]);
  return ok;
}

function VersionCard({ v, extra }: { v: Version; extra?: string }) {
  const ok = useReachable(v.url, Boolean(v.probe));
  return (
    <a href={v.url} target="_blank" rel="noreferrer" className="panel group flex min-w-0 flex-col gap-2 p-4 transition hover:border-accent/40">
      <div className="flex items-center gap-2">
        {v.probe ? (ok === null ? <span className="h-2 w-2 rounded-full bg-white/20" /> : <Dot ok={ok} />) : <span className="h-2 w-2 rounded-full bg-white/20" />}
        <span className="font-display text-[15px] font-semibold">{v.name}</span>
        <span className={`ml-auto rounded-full border px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wider ${TONE[v.tone]}`}>{v.tag}</span>
      </div>
      <p className="text-[13px] leading-relaxed text-muted">{v.what}</p>
      {extra && <p className="text-[12px] font-medium text-accent">{extra}</p>}
      <span className="mt-auto truncate font-mono text-[11px] text-muted/70 group-hover:text-accent">{v.url.replace(/^https:\/\//, "")}</span>
    </a>
  );
}

/* ------------------------------------------------------------------ fault scales */
// Where each fault becomes noticeable and where it becomes broken. Delay numbers start from the
// measured full product (felt delay about 0.5–1 s, Quality Lab synthetic_match) and the broadcast
// lip-sync research (ITU-R BT.1359); the rest are working guidelines — see docs/EDITIONS.md.
const BASE_DELAY = 0.8;
interface Scale {
  key: keyof PreviewSettings;
  title: string;
  unit: string;
  max: number;
  step: number;
  fine: number; // up to here: most people will not notice
  broken: number; // above here: feels broken
  sees: string;
  why: string;
}
const SCALES: Scale[] = [
  { key: "extra_delay_s", title: "Voice delay", unit: "s", max: 8, step: 0.1, fine: 2, broken: 5,
    sees: "The character voice starts later after the commentator speaks.",
    why: "Under 2 s still feels live. 2.5–4 s is clearly behind but you can follow it. Past 5 s the voice talks about a play that is already over." },
  { key: "speaker_swap_pct", title: "Speaker mix-ups", unit: "%", max: 25, step: 1, fine: 3, broken: 15,
    sees: "Some lines are given to the wrong commentator, so the wrong character speaks.",
    why: "Real systems slip most on short lines and right after the speaker changes, so that is where these land. 6–8% is noticeable; over 15% the two voices stop making sense." },
  { key: "word_error_pct", title: "Misheard words", unit: "%", max: 30, step: 1, fine: 5, broken: 20,
    sees: "Player names, numbers and small words come out wrong in captions and voices.",
    why: "Names and numbers are hit hardest, as with real speech recognition. About 10% is noticeable; past 20% sentences stop reading right." },
  { key: "skip_pct", title: "Skipped lines", unit: "%", max: 20, step: 1, fine: 2, broken: 10,
    sees: "Some lines are not re-voiced; the original commentary plays instead.",
    why: "A few gaps read as a busy moment. Past 10% the character goes quiet too often." },
  { key: "flat_emotion_pct", title: "Flat emotion", unit: "%", max: 100, step: 5, fine: 20, broken: 70,
    sees: "Big moments are spoken in a calm, even tone.",
    why: "The least harmful fault: the words are right, just less exciting." },
  { key: "switch_lag_lines", title: "Voice change lag", unit: " lines", max: 6, step: 1, fine: 0, broken: 3,
    sees: "After picking a new voice, it takes a few more lines to switch.",
    why: "One or two lines feels like loading. More than three feels like the button did not work." },
];

function zone(s: Scale, v: number): { label: string; color: string } {
  if (v <= s.fine) return { label: "hardly noticed", color: "text-ok" };
  if (v <= s.broken) return { label: "noticeable, still usable", color: "text-excited" };
  return { label: "feels broken", color: "text-peak" };
}

function ScaleBar({ s, lo, hi }: { s: Scale; lo: number; hi: number }) {
  const pct = (x: number) => `${Math.min(100, Math.max(0, (x / s.max) * 100))}%`;
  return (
    <div className="relative mt-3 h-8">
      <div className="absolute inset-x-0 top-2 flex h-2 overflow-hidden rounded-full">
        <span className="bg-ok/50" style={{ width: pct(s.fine) }} />
        <span className="bg-excited/50" style={{ width: `calc(${pct(s.broken)} - ${pct(s.fine)})` }} />
        <span className="flex-1 bg-peak/50" />
      </div>
      <span className="absolute top-1 h-4 rounded-full border-2 border-white bg-white/30 shadow" style={{ left: pct(lo), width: `max(4px, calc(${pct(hi)} - ${pct(lo)}))` }} />
      <div className="absolute inset-x-0 top-5 flex text-[10px] text-muted">
        {s.fine > 0 && <span style={{ position: "absolute", left: pct(s.fine) }} className="-translate-x-1/2">{s.fine}{s.unit}</span>}
        <span style={{ position: "absolute", left: pct(s.broken) }} className="-translate-x-1/2">{s.broken}{s.unit}</span>
      </div>
    </div>
  );
}

function FaultRow({ s, p, set }: { s: Scale; p: PreviewSettings; set: (c: PreviewChange) => void }) {
  const raw = Number(p[s.key]) || 0;
  const isDelay = s.key === "extra_delay_s";
  const felt = isDelay ? BASE_DELAY + raw : raw;
  const lo = isDelay ? Math.max(0, felt - p.delay_jitter_s) : felt;
  const hi = isDelay ? felt + p.delay_jitter_s : felt;
  const z = zone(s, felt);
  return (
    <div className="rounded-2xl border border-white/[0.07] bg-white/[0.02] p-4">
      <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
        <span className="font-display text-[15px] font-semibold">{s.title}</span>
        <span className={`text-xs font-medium ${z.color}`}>{z.label}</span>
        <span className="ml-auto font-mono text-sm">
          {isDelay ? `${felt.toFixed(1)} s felt` : `${raw}${s.unit}`}
          {isDelay && p.delay_jitter_s > 0 && <span className="text-muted"> ±{p.delay_jitter_s.toFixed(1)}</span>}
        </span>
      </div>
      <p className="mt-1 text-[13px] text-ink/80">{s.sees}</p>
      <input type="range" aria-label={s.title} min={0} max={isDelay ? s.max - BASE_DELAY : s.max} step={s.step} value={raw}
        onChange={(e) => set({ [s.key]: Number(e.target.value) })} className="mt-3 w-full accent-accent" />
      {isDelay && (
        <label className="mt-1 flex items-center gap-3 text-xs text-muted">
          Spread ±
          <input type="range" aria-label="Delay spread" min={0} max={3} step={0.1} value={p.delay_jitter_s}
            onChange={(e) => set({ delay_jitter_s: Number(e.target.value) })} className="w-40 accent-accent" />
          <span className="font-mono">{p.delay_jitter_s.toFixed(1)} s</span>
        </label>
      )}
      <ScaleBar s={s} lo={lo} hi={hi} />
      <p className="mt-2 text-[12px] leading-relaxed text-muted">{s.why}{isDelay && ` Includes the full product's own ${BASE_DELAY} s.`}</p>
    </div>
  );
}

/* ------------------------------------------------------------------ example strip */
// An example of 24 lines with the current rates (illustration only; the engine decides per line).
function rnd(seed: number): number {
  const x = Math.sin(seed * 9301 + 49297) * 233280;
  return x - Math.floor(x);
}
function ExampleStrip({ p }: { p: PreviewSettings }) {
  const lines = useMemo(() => Array.from({ length: 24 }, (_, i) => {
    if (rnd(i + 1) * 100 < p.skip_pct) return "skip";
    if (rnd(i + 101) * 100 < p.speaker_swap_pct) return "swap";
    if (rnd(i + 201) * 100 < p.word_error_pct * 2.5) return "words";
    if (rnd(i + 301) * 100 < p.flat_emotion_pct) return "flat";
    return "ok";
  }), [p.skip_pct, p.speaker_swap_pct, p.word_error_pct, p.flat_emotion_pct]);
  const C: Record<string, [string, string]> = {
    ok: ["bg-ok/40", "clean"], skip: ["bg-white/10 border border-dashed border-white/30", "skipped"],
    swap: ["bg-peak/70", "wrong speaker"], words: ["bg-excited/70", "misheard word"], flat: ["bg-calm/50", "flat emotion"],
  };
  return (
    <div>
      <div className="flex gap-1">
        {lines.map((k, i) => <span key={i} title={C[k]?.[1]} className={`h-8 flex-1 rounded-md ${C[k]?.[0] ?? ""}`} />)}
      </div>
      <div className="mt-2 flex flex-wrap gap-3 text-[11px] text-muted">
        {Object.entries(C).map(([k, [cls, label]]) => (
          <span key={k} className="flex items-center gap-1.5"><span className={`h-2.5 w-2.5 rounded-sm ${cls}`} />{label}</span>
        ))}
      </div>
    </div>
  );
}

/* ------------------------------------------------------------------ page */
const PRESET_INFO: { key: string; label: string; hint: string }[] = [
  { key: "off", label: "Off", hint: "same as the final product" },
  { key: "light", label: "Light", hint: "small slips" },
  { key: "medium", label: "Medium", hint: "suggested: noticeable, usable" },
  { key: "heavy", label: "Heavy", hint: "rough, near the limit" },
];

export function ControlCentre() {
  const [p, setP] = useState<PreviewSettings | null>(null);
  const [presets, setPresets] = useState<Record<string, Partial<PreviewSettings>>>({});
  const [state, setState] = useState<"idle" | "saving" | "saved" | "error">("idle");
  const [error, setError] = useState<string | null>(null);
  const [code, setCode] = useState("");
  const pending = useRef<PreviewChange>({});
  const timer = useRef<number | null>(null);

  useEffect(() => {
    api.previewSettings().then((d) => {
      setP(d.settings);
      setPresets(d.presets);
    }).catch((e: Error) => setError(e.message));
  }, []);

  const flush = useCallback(() => {
    const c = pending.current;
    pending.current = {};
    api.savePreview(c).then((s) => {
      setP(s);
      setState("saved");
      setError(null);
    }).catch((e: Error) => {
      setState("error");
      setError(e.message);
    });
  }, []);

  // sliders save shortly after the last move, so a drag becomes one update
  const set = useCallback((c: PreviewChange, now = false) => {
    setP((cur) => (cur ? ({ ...cur, ...c } as PreviewSettings) : cur));
    pending.current = { ...pending.current, ...c };
    setState("saving");
    if (timer.current) window.clearTimeout(timer.current);
    timer.current = window.setTimeout(flush, now ? 0 : 600);
  }, [flush]);

  const activePreset = useMemo(() => {
    if (!p) return null;
    return Object.entries(presets).find(([, v]) => Object.entries(v).every(([k, x]) => Number(p[k as keyof PreviewSettings]) === Number(x)))?.[0] ?? null;
  }, [p, presets]);

  return (
    <main className="mx-auto max-w-7xl px-4 py-8 sm:px-6">
      <div className="flex flex-wrap items-end gap-3">
        <div>
          <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-accent">Control Centre</p>
          <h1 className="mt-1 font-display text-3xl font-bold tracking-[-0.03em]">Every version, one place</h1>
        </div>
        <span className={`ml-auto text-xs ${state === "error" ? "text-peak" : "text-muted"}`}>
          {state === "saving" ? "Saving…" : state === "saved" ? "Saved · engines update within a minute" : state === "error" ? `Not saved: ${error}` : ""}
        </span>
      </div>

      <section className="mt-6 grid gap-3 sm:grid-cols-2 lg:grid-cols-3" data-testid="versions">
        {VERSIONS.map((v) => (
          <VersionCard key={v.name} v={v} extra={v.tone === "client" && p ? (p.enabled && p.has_code ? "Preview limits: on" : "Preview limits: off — set a code below") : undefined} />
        ))}
      </section>

      <section className="mt-10">
        <div className="flex flex-wrap items-center gap-3">
          <h2 className="font-display text-xl font-semibold">Client preview</h2>
          <span className="text-sm text-muted">Limits applied only to sessions opened with the client code.</span>
        </div>
        {!p ? (
          <p className="mt-4 text-sm text-muted">{error ? `Could not load: ${error}` : "Loading…"}</p>
        ) : (
          <div className="mt-4 grid gap-4 lg:grid-cols-[minmax(0,1fr)_380px]">
            <div className="space-y-3">
              <div className="grid gap-2 sm:grid-cols-4">
                {PRESET_INFO.map((x) => (
                  <button type="button" key={x.key} onClick={() => set({ preset: x.key }, true)}
                    className={`rounded-xl border px-3 py-2.5 text-left transition ${activePreset === x.key ? "border-accent bg-accent/15" : "border-white/10 hover:border-accent/50"}`}>
                    <span className="block text-sm font-semibold">{x.label}</span>
                    <span className="block text-[11px] text-muted">{x.hint}</span>
                  </button>
                ))}
              </div>
              {SCALES.map((s) => <FaultRow key={s.key} s={s} p={p} set={set} />)}
              <div className="rounded-2xl border border-white/[0.07] bg-white/[0.02] p-4">
                <div className="flex items-baseline gap-3">
                  <span className="font-display text-[15px] font-semibold">Session limit</span>
                  <span className="ml-auto font-mono text-sm">{p.session_cap_min ? `${p.session_cap_min} min` : "no limit"}</span>
                </div>
                <p className="mt-1 text-[13px] text-ink/80">A session stops by itself after this long, with a short notice.</p>
                <input type="range" aria-label="Session limit" min={0} max={60} step={5} value={p.session_cap_min}
                  onChange={(e) => set({ session_cap_min: Number(e.target.value) })} className="mt-3 w-full accent-accent" />
              </div>
            </div>

            <aside className="space-y-3 lg:sticky lg:top-20 lg:self-start">
              <div className="panel p-4">
                <label className="flex items-center justify-between gap-3">
                  <span>
                    <span className="block font-display text-[15px] font-semibold">Preview limits</span>
                    <span className="text-xs text-muted">{p.enabled ? "On for the client code" : "Off: the client code is refused"}</span>
                  </span>
                  <input type="checkbox" role="switch" aria-label="Preview limits" checked={p.enabled}
                    onChange={(e) => set({ enabled: e.target.checked }, true)} className="h-5 w-9 accent-accent" />
                </label>
                <div className="mt-4">
                  <span className="text-xs font-medium text-muted">Client access code {p.has_code && <span className="text-ok">· set</span>}</span>
                  <div className="mt-1 flex gap-2">
                    <input type="password" value={code} onChange={(e) => setCode(e.target.value)} autoComplete="new-password"
                      placeholder={p.has_code ? "type a new code to replace it" : "at least 6 characters"}
                      className="min-w-0 flex-1 rounded-lg border border-white/10 bg-white/[0.03] px-3 py-2 text-sm outline-none focus:border-accent" />
                    <button type="button" disabled={code.trim().length < 6}
                      onClick={() => { set({ code: code.trim() }, true); setCode(""); }}
                      className="rounded-lg bg-accent px-3 py-2 text-sm font-semibold text-white disabled:opacity-40">Save</button>
                  </div>
                  <p className="mt-1 text-[11px] text-muted">Must differ from your own code. Send it to the client with the Client MVP link.</p>
                </div>
                <label className="mt-4 block">
                  <span className="text-xs font-medium text-muted">Name shown to the client</span>
                  <input value={p.label} onChange={(e) => set({ label: e.target.value })}
                    className="mt-1 w-full rounded-lg border border-white/10 bg-white/[0.03] px-3 py-2 text-sm outline-none focus:border-accent" />
                </label>
              </div>
              <div className="panel p-4">
                <span className="font-display text-[15px] font-semibold">What 24 lines could look like</span>
                <p className="mb-3 mt-1 text-xs text-muted">An example at these rates. The engine picks the lines itself, the same way every time for the same clip.</p>
                <ExampleStrip p={p} />
              </div>
              <div className="panel p-4 text-[12px] leading-relaxed text-muted">
                <span className="mb-1 block font-display text-[14px] font-semibold text-ink">Kept private</span>
                The client's app only learns that it is a preview and its session limit. These settings, the
                fault log and your own code are never sent to it.
              </div>
            </aside>
          </div>
        )}
      </section>
    </main>
  );
}
