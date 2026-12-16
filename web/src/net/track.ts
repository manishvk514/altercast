// Visit tracking (tools/site-analytics): turns engine calls into readable actions on the
// owner's dashboard. Never sends keys, access codes or anything a person typed.

interface Tracker {
  track: (name: string, props?: Record<string, unknown>) => void;
}

function tracker(): Tracker | undefined {
  return (window as unknown as { pageTracker?: Tracker }).pageTracker;
}

export function track(name: string, props: Record<string, unknown> = {}): void {
  try {
    tracker()?.track(name, props);
  } catch {
    /* tracking must never break the app */
  }
}

const NAMES: [RegExp, string, string][] = [
  [/^\/api\/clips$/, "POST", "Uploaded a clip"],
  [/^\/api\/sessions$/, "POST", "Started a voice session"],
  [/^\/api\/sessions\/[^/]+\/stop$/, "POST", "Stopped a session"],
  [/^\/api\/voices\/[^/]+\/say$/, "POST", "Tried a voice line"],
  [/^\/api\/voices\/clone/, "POST", "Started a voice clone"],
  [/^\/api\/voices$/, "POST", "Added a voice"],
  [/^\/api\/voices\/[^/]+$/, "DELETE", "Deleted a voice"],
  [/^\/api\/voices\/[^/]+\/enabled$/, "POST", "Turned a voice on/off"],
  [/^\/api\/keys$/, "POST", "Saved API keys"],
  [/^\/api\/demo\/settings$/, "POST", "Saved demo page settings"],
  [/^\/api\/demo\/sync/, "POST", "Synced the demo page"],
];

/** Safe summary of a request body: only these fields, never free text or secrets. */
const SAFE = ["clip_id", "max_speakers", "voice_map", "use_enroll", "speed", "view_delay_s", "emotion", "enabled"];

function summary(body: BodyInit | null | undefined): Record<string, unknown> {
  if (typeof body !== "string") return {};
  try {
    const b = JSON.parse(body) as Record<string, unknown>;
    const out: Record<string, unknown> = {};
    for (const k of SAFE) {
      if (!(k in b)) continue;
      const v = b[k];
      out[k] = typeof v === "object" && v !== null ? JSON.stringify(v).slice(0, 200) : v;
    }
    return out;
  } catch {
    return {};
  }
}

const CODE_FLAG = "lcv.codeEntered";

/** The access-code form was submitted; the next engine call tells whether it worked. */
export function markCodeEntered(): void {
  try {
    sessionStorage.setItem(CODE_FLAG, "1");
  } catch {
    /* private mode */
  }
}

function codeJustEntered(): boolean {
  try {
    const v = sessionStorage.getItem(CODE_FLAG) === "1";
    sessionStorage.removeItem(CODE_FLAG);
    return v;
  } catch {
    return false;
  }
}

/** Called by apiFetch after every engine call. */
export function trackApi(path: string, init: RequestInit, res: Response | null, ms: number, hadCode: boolean): void {
  const method = (init.method ?? "GET").toUpperCase();
  const clean = path.split("?")[0] ?? path;
  const status = res?.status ?? 0;
  if (status === 401) {
    if (hadCode) codeJustEntered();
    track("access_code", { ok: false, entered: hadCode });
    return;
  }
  if (res?.ok && clean !== "/api/health" && codeJustEntered()) track("access_code", { ok: true });
  const hit = NAMES.find(([re, m]) => m === method && re.test(clean));
  const failed = !res || !res.ok;
  if (!hit && !(failed && clean !== "/api/health")) return; // plain reads are noise
  const name = hit ? hit[2] : `${method} ${clean.replace(/\/[0-9a-f-]{8,}/gi, "/…")}`;
  const isKeys = clean === "/api/keys";
  track("action", {
    what: name,
    ok: !failed,
    status,
    ms: Math.round(ms),
    ...(isKeys ? {} : summary(init.body)),
  });
}
