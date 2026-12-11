// Check one demo clip line by line (owner only): listen to the original, set who is speaking,
// fix any word. A speaker change is instant (every line already exists in every voice);
// changed words are spoken again by the Studio within a few minutes.
import { useEffect, useRef, useState } from "react";
import { api, type DemoClipLines, type DemoLine } from "../net/api";

const fmt = (t: number) => `${Math.floor(t / 60)}:${String(Math.floor(t % 60)).padStart(2, "0")}`;

export function DemoLines({ cid, site }: { cid: string; site: string | null }) {
  const [clip, setClip] = useState<DemoClipLines | null>(null);
  const [edit, setEdit] = useState<Record<string, Partial<DemoLine>>>({});
  const [names, setNames] = useState<Record<string, string>>({});
  const [state, setState] = useState<string>("");
  const audio = useRef<HTMLAudioElement | null>(null);
  const stopAt = useRef<number>(0);

  useEffect(() => {
    api.demoClip(cid).then((c) => {
      setClip(c);
      setNames(c.speaker_names);
    }).catch((e: Error) => setState(e.message));
  }, [cid]);

  if (!clip) return <div className="p-4 text-xs text-muted">{state || "Loading lines…"}</div>;
  const nSpk = Math.max(2, ...clip.lines.map((l) => edit[l.id]?.speaker ?? l.speaker));
  const dirty = Object.keys(edit).length > 0 || JSON.stringify(names) !== JSON.stringify(clip.speaker_names);

  const play = (l: DemoLine) => {
    if (!site) return;
    if (!audio.current) {
      audio.current = new Audio(`${site}/clips/${cid}/original.mp3`);
      audio.current.ontimeupdate = () => {
        if (audio.current && audio.current.currentTime >= stopAt.current) audio.current.pause();
      };
    }
    stopAt.current = l.end + 0.3;
    audio.current.currentTime = Math.max(0, l.start - 0.2);
    void audio.current.play();
  };
  const set = (id: string, p: Partial<DemoLine>) => setEdit((e) => ({ ...e, [id]: { ...e[id], ...p, id } }));
  const save = async () => {
    setState("Saving…");
    try {
      const out = await api.saveDemoClip(cid, Object.values(edit), names);
      setClip(out);
      setNames(out.speaker_names);
      setEdit({});
      setState("Saved ✓ — speaker changes are live; re-worded lines are spoken again in a few minutes.");
    } catch (e) {
      setState((e as Error).message);
    }
  };

  return (
    <div className="space-y-3 p-4" data-testid="demo-lines">
      <div className="flex flex-wrap items-center gap-2 text-xs">
        {Array.from({ length: nSpk }, (_, i) => String(i + 1)).map((k) => (
          <label key={k} className="flex items-center gap-1">
            Speaker {k} is
            <input className="w-32 rounded-md border border-white/10 bg-black/30 px-2 py-1" value={names[k] ?? ""}
              placeholder="e.g. Analyst" onChange={(e) => setNames({ ...names, [k]: e.target.value })} />
          </label>
        ))}
        <button type="button" className="btn-primary ml-auto !py-1.5 text-xs" disabled={!dirty} onClick={() => void save()}>Save</button>
      </div>
      {state && <div className="text-xs text-muted">{state}</div>}
      <ol className="divide-y divide-white/[0.05] rounded-xl border border-white/[0.06]">
        {clip.lines.map((l) => {
          const spk = edit[l.id]?.speaker ?? l.speaker;
          const unsure = l.speaker_conf === "check" && !l.checked && !edit[l.id]?.checked;
          return (
            <li key={l.id} className={`flex flex-wrap items-start gap-3 p-3 ${unsure ? "bg-peak/[0.06]" : ""}`}>
              <button type="button" className="btn-ghost !px-2 !py-1 text-xs" onClick={() => play(l)} aria-label={`Play line at ${fmt(l.start)}`}>▶ {fmt(l.start)}</button>
              <div className="flex gap-1">
                {Array.from({ length: nSpk }, (_, i) => i + 1).map((k) => (
                  <button key={k} type="button" aria-pressed={spk === k} onClick={() => set(l.id, { speaker: k, checked: true })}
                    className={`rounded-md border px-2 py-1 text-xs ${spk === k ? "border-accent bg-accent/15 text-ink" : "border-white/10 text-muted"}`}>S{k}</button>
                ))}
              </div>
              <textarea rows={1} className="min-w-[14rem] flex-1 resize-y rounded-md border border-white/10 bg-black/30 px-2 py-1 text-sm"
                value={edit[l.id]?.text ?? l.text} onChange={(e) => set(l.id, { text: e.target.value })} />
              <span className="w-28 text-right text-[11px] text-muted">
                {l.emotion}{" · "}
                {l.checked || edit[l.id]?.checked ? "checked ✓" : unsure ? "please check" : "auto"}
                {unsure && <button type="button" className="ml-1 underline" onClick={() => set(l.id, { checked: true })}>ok</button>}
              </span>
            </li>
          );
        })}
      </ol>
    </div>
  );
}
