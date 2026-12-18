import { lazy, Suspense, useEffect, useState } from "react";
import { Link, Navigate, NavLink, Route, Routes } from "react-router-dom";
import { AccessGate } from "./components/AccessGate";
import { KeysDialog, openKeys } from "./components/KeysDialog";
import { api, type Health } from "./net/api";
import { apiFetch } from "./net/base";
import { Home } from "./routes/Home";
import { LiveCapture } from "./routes/LiveCapture";
import { QualityLab } from "./routes/QualityLab";
import { Player } from "./routes/Player";
import { Report } from "./routes/Report";
import { VoiceLab } from "./routes/VoiceLab";
import { VoiceLibrary } from "./routes/VoiceLibrary";
import { DemoControl } from "./routes/DemoControl";
import { Dot } from "./ui/kit";
import { useEdition } from "./net/edition";

// Owner-only page, left out of the client build entirely (its links are private).
const ControlCentre =
  import.meta.env.VITE_EDITION === "preview"
    ? () => null
    : lazy(() => import("./routes/ControlCentre").then((m) => ({ default: m.ControlCentre })));

function EnginePills() {
  const [h, setH] = useState<Health | null>(null);
  useEffect(() => {
    const load = () => api.health().then(setH).catch(() => setH(null));
    void load();
    const t = window.setInterval(load, 15000);
    window.addEventListener("engines-changed", load);
    return () => {
      window.clearInterval(t);
      window.removeEventListener("engines-changed", load);
    };
  }, []);
  const e = h?.engines ?? {};
  const items = [
    { k: "voices", label: e.voices?.online ? "Fish Audio" : "Offline voices" },
    { k: "text", label: e.text?.online ? (e.text?.name ?? "Online").split(" ")[0] + (/backup: Deepgram/.test(e.text?.note ?? "") ? " + Deepgram" : "") : "Offline text" },
  ];
  if (!h) return <span className="text-xs text-muted">connecting…</span>;
  return (
    <button type="button" onClick={openKeys} data-testid="engine-pills" title="Engines and keys"
      className="hidden items-center gap-4 rounded-md px-2 py-1 text-xs text-muted transition hover:bg-white/[0.04] hover:text-ink lg:flex">
      {items.map((it) => (
        <span key={it.k} title={e[it.k]?.note ?? ""} className="flex items-center gap-1.5">
          <Dot ok={Boolean(e[it.k]?.online)} />
          {it.label}
        </span>
      ))}
      <span className="border-l border-white/10 pl-4">Keys</span>
    </button>
  );
}

/** Broadcast tally: lights ember while a session is live, and links to it. */
function OnAirTally() {
  const [live, setLive] = useState<{ id: string; lines: number } | null>(null);
  useEffect(() => {
    let stop = false;
    const load = () =>
      apiFetch("/api/sessions")
        .then((r) => (r.ok ? r.json() : []))
        .then((list: { session_id: string; status: string; metrics?: { lines?: number } }[]) => {
          if (stop) return;
          const s = list.find((x) => x.status === "live");
          setLive(s ? { id: s.session_id, lines: s.metrics?.lines ?? 0 } : null);
        })
        .catch(() => undefined);
    void load();
    const t = window.setInterval(load, 5000);
    return () => {
      stop = true;
      window.clearInterval(t);
    };
  }, []);
  if (!live)
    return (
      <span className="flex items-center gap-2 rounded-md border border-white/10 px-2.5 py-1 text-xs text-muted" data-testid="tally">
        <span className="h-2 w-2 rounded-full bg-white/20" />
        Off air
      </span>
    );
  return (
    <Link to={`/session/${live.id}`} data-testid="tally"
      className="flex items-center gap-2 rounded-md bg-ember px-2.5 py-1 text-xs font-semibold text-white">
      <span className="h-2 w-2 animate-pulse rounded-full bg-white" />
      On air
      <span className="tc font-normal text-white/80">{live.lines} lines</span>
    </Link>
  );
}

function GateFromHealth() {
  const [required, setRequired] = useState(false);
  useEffect(() => {
    api.health().then((h) => setRequired(Boolean(h.access_code_required))).catch(() => undefined);
  }, []);
  return <AccessGate required={required} />;
}

const tab = ({ isActive }: { isActive: boolean }) =>
  `relative whitespace-nowrap px-3 py-[18px] text-[15px] font-medium transition after:absolute after:inset-x-3 after:bottom-0 after:h-[2px] after:rounded-full ${isActive ? "text-ink after:bg-accent" : "text-muted after:bg-transparent hover:text-ink"}`;

function useRole(): "all" | "app" | "studio" | null {
  const [role, setRole] = useState<"all" | "app" | "studio" | null>(null);
  useEffect(() => {
    api.health().then((h) => setRole(h.voice_library?.role ?? "all")).catch(() => setRole("all"));
  }, []);
  return role;
}

export function App() {
  const role = useRole(); // "studio" = the owner's private Voice Studio (voices only)
  const edition = useEdition();
  const client = edition.preview && role !== "studio";
  useEffect(() => {
    if (client) document.title = edition.label;
  }, [client, edition.label]);
  return (
    <div className="min-h-screen text-ink">
      <header className="sticky top-0 z-30 border-b border-white/[0.06] bg-bg/90 backdrop-blur">
        <div className="mx-auto flex max-w-7xl items-center gap-4 px-4 sm:px-6">
          <Link to="/" className="flex items-center gap-2.5" aria-label="Home">
            {client ? (
              <span className="font-display text-[22px] font-bold leading-none tracking-[-0.01em]">{edition.label}</span>
            ) : (<>
            <img src={`${import.meta.env.BASE_URL}favicon.svg`} alt="" className="brand-mark h-8 w-8" />
            <span className="hidden leading-none sm:block">
              <span className="block font-display text-[22px] font-bold leading-none tracking-[-0.01em]">altercast</span>
              <span className="mt-0.5 block text-[11px] text-muted">{role === "studio" ? "Voice Studio · private" : "Live Character Voice"}</span>
            </span>
            </>)}
          </Link>
          <nav className="ml-2 flex min-w-0 items-center gap-1 overflow-x-auto [scrollbar-width:none]">
            {client ? (
              <>
                <NavLink to="/" end className={tab}>Studio</NavLink>
                <NavLink to="/live" className={tab}>Live capture</NavLink>
              </>
            ) : role === "studio" ? (
              <>
                <NavLink to="/control" className={tab}>Control Centre</NavLink>
                <NavLink to="/library" className={tab}>Voice Library</NavLink>
                <NavLink to="/voices" className={tab}>Clone a voice</NavLink>
                <NavLink to="/demo" className={tab}>Demo page</NavLink>
              </>
            ) : (
              <>
                <NavLink to="/" end className={tab}>Studio</NavLink>
                <NavLink to="/live" className={tab}>Live capture</NavLink>
                <NavLink to="/voices" className={tab}>Voice Lab</NavLink>
                <NavLink to="/lab" className={tab}>Quality Lab</NavLink>
                {role === "all" && <NavLink to="/library" className={tab}>Voice Library</NavLink>}
                {role === "all" && <NavLink to="/control" className={tab}>Control Centre</NavLink>}
              </>
            )}
          </nav>
          <div className="ml-auto flex items-center gap-3">
            {!client && <EnginePills />}
            {role !== "studio" && <OnAirTally />}
          </div>
        </div>
      </header>
      <KeysDialog />
      <GateFromHealth />
      <Routes>
        <Route path="/" element={role === "studio" ? <Navigate to="/library" replace /> : <Home />} />
        <Route path="/library" element={client ? <Navigate to="/" replace /> : <VoiceLibrary />} />
        <Route path="/demo" element={<DemoControl />} />
        <Route path="/control" element={<Suspense fallback={null}><ControlCentre /></Suspense>} />
        <Route path="/voices" element={client ? <Navigate to="/" replace /> : <VoiceLab />} />
        <Route path="/live" element={<LiveCapture />} />
        <Route path="/lab" element={client ? <Navigate to="/" replace /> : <QualityLab />} />
        <Route path="/session/:id" element={<Player />} />
        <Route path="/session/:id/report" element={<Report />} />
      </Routes>
    </div>
  );
}
