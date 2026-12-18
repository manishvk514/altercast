// Voice Lab: create (instant / professional) clones, browse every voice, try lines in any mood.
import { useCallback, useEffect, useState } from "react";
import { CloneStudio } from "../components/voicelab/CloneStudio";
import { Playground } from "../components/voicelab/Playground";
import { VoiceDetailPanel } from "../components/voicelab/VoiceDetailPanel";
import { api, type Health, type Voice } from "../net/api";
import { Avatar, PageHeader, PlayButton, Stat, TierBadge } from "../ui/kit";

type Filter = "all" | "mine" | "builtin";

export function VoiceLab() {
  const [voices, setVoices] = useState<Voice[]>([]);
  const [health, setHealth] = useState<Health | null>(null);
  const [filter, setFilter] = useState<Filter>("all");
  const [selected, setSelected] = useState<string | null>(null);
  const [tryVoice, setTryVoice] = useState("");

  const load = useCallback(async () => {
    const [v, h] = await Promise.all([api.voices(), api.health()]);
    setVoices(v);
    setHealth(h);
    setTryVoice((cur) => cur || v.find((x) => x.custom)?.voice_id || v[0]?.voice_id || "");
  }, []);
  useEffect(() => {
    void load();
    const on = () => void load();
    window.addEventListener("engines-changed", on);
    const t = window.setInterval(() => void api.voices().then(setVoices).catch(() => undefined), 10000);
    return () => {
      window.removeEventListener("engines-changed", on);
      window.clearInterval(t);
    };
  }, [load]);

  const created = useCallback(
    async (voiceId: string) => {
      await load();
      setSelected(voiceId);
      setTryVoice(voiceId);
      document.getElementById("voice-detail-anchor")?.scrollIntoView({ behavior: "smooth", block: "start" });
    },
    [load],
  );

  const mine = voices.filter((v) => v.custom);
  // public app with a voice library: voices are managed only in the owner's Voice Studio
  const readOnly = health?.voice_library?.can_edit === false;
  const shown = voices.filter((v) => (filter === "all" ? true : filter === "mine" ? v.custom : !v.custom));

  return (
    <main className="mx-auto flex max-w-7xl flex-col gap-6 px-4 pb-16 pt-8 sm:px-6">
      <PageHeader
        title="Voice Lab"
        aside={<>
          <Stat value={voices.length} label="voices" />
          {!readOnly && <Stat value={mine.length} label="your clones" />}
          {!readOnly && <Stat value={mine.filter((v) => v.tier === "pro").length} label="professional" />}
        </>}
      >
        {readOnly
          ? "Every voice available in this app. Try any of them in any mood, then cast it on a commentator."
          : "Clone a voice from a short sample, or build a professional one that changes with the moment from a few minutes of audio. Then cast it on any commentator."}
      </PageHeader>

      <div className="grid gap-6 lg:grid-cols-[minmax(0,1.35fr)_minmax(0,1fr)]">
        {readOnly ? (
          <section className="panel flex flex-col gap-2 self-start p-6" data-testid="voices-read-only">
            <p className="eyebrow">Voices</p>
            <h2 className="font-display text-xl font-semibold">Curated by the owner</h2>
            <p className="text-sm text-muted">
              These are the voices kept for this app. New voices are cloned and managed in the private Voice Studio, and appear here
              automatically.
            </p>
          </section>
        ) : (
          <CloneStudio cloning={Boolean(health?.voice_cloning)} onCreated={(id) => void created(id)} />
        )}
        <div className="flex flex-col gap-6">
          <Playground voices={voices} voiceId={tryVoice} setVoiceId={setTryVoice} />
        </div>
      </div>

      <div id="voice-detail-anchor" className="scroll-mt-20" />
      {selected && (
        <VoiceDetailPanel
          voiceId={selected}
          onTry={() => {
            setTryVoice(selected);
            document.getElementById("playground")?.scrollIntoView({ behavior: "smooth" });
          }}
          onDelete={
            readOnly
              ? undefined
              : async () => {
                  await api.deleteVoice(selected);
                  setSelected(null);
                  await load();
                }
          }
        />
      )}

      {/* library */}
      <section className="flex flex-col gap-4" data-testid="voice-library">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div>
            <h2 className="mt-1 font-display text-2xl font-semibold">All voices</h2>
          </div>
          <div className="flex rounded-xl border border-white/10 bg-black/30 p-1 text-xs">
            {(["all", "mine", "builtin"] as const).map((f) => (
              <button key={f} type="button" onClick={() => setFilter(f)}
                className={`rounded-lg px-3 py-1.5 font-semibold transition ${filter === f ? "bg-white/10 text-ink" : "text-muted hover:text-ink"}`}>
                {f === "all" ? "All" : f === "mine" ? "My clones" : "Built-in"}
              </button>
            ))}
          </div>
        </div>
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
          {shown.map((v, i) => (
            <div
              key={v.voice_id}
              role="button"
              tabIndex={0}
              onClick={() => (v.custom ? setSelected(v.voice_id) : setTryVoice(v.voice_id))}
              onKeyDown={(e) => e.key === "Enter" && (v.custom ? setSelected(v.voice_id) : setTryVoice(v.voice_id))}
              style={{ animationDelay: `${i * 40}ms` }}
              className={`group panel flex animate-rise cursor-pointer flex-col gap-3 p-4 transition hover:-translate-y-0.5 hover:border-accent/40 ${
                selected === v.voice_id ? "!border-accent/70 shadow-glow" : ""
              }`}
            >
              <div className="flex items-center gap-3">
                <Avatar name={v.name} id={v.voice_id} />
                <div className="min-w-0 flex-1">
                  <div className="truncate font-semibold">{v.name}</div>
                  <TierBadge tier={v.tier} />
                </div>
                <PlayButton url={v.preview_url} label={`${v.name} preview`} />
              </div>
              <p className="line-clamp-2 min-h-[2.5em] text-xs text-muted">{v.description}</p>
              <div className="flex items-center justify-between text-[11px] text-muted">
                {typeof v.score === "number" ? (
                  <span className="flex items-center gap-2">
                    <span className="h-1.5 w-16 overflow-hidden rounded-full bg-white/10">
                      <span className="block h-full rounded-full bg-gradient-to-r from-accent to-ok" style={{ width: `${v.score}%` }} />
                    </span>
                    likeness {v.score}
                  </span>
                ) : (
                  <span>{v.custom ? "click for details" : "click to try in playground"}</span>
                )}
                <span className="opacity-0 transition group-hover:opacity-100">→</span>
              </div>
            </div>
          ))}
          {shown.length === 0 && <p className="text-sm text-muted">No clones yet — create one above.</p>}
        </div>
      </section>
    </main>
  );
}

