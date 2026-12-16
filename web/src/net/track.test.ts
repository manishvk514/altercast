import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { trackApi } from "./track";

type Ev = { name: string; props: Record<string, unknown> };
let sent: Ev[] = [];

beforeEach(() => {
  sent = [];
  (globalThis as unknown as { window: unknown }).window = {
    pageTracker: { track: (name: string, props: Record<string, unknown>) => sent.push({ name, props }) },
  };
});
afterEach(() => {
  vi.restoreAllMocks();
});

const ok = { ok: true, status: 200 } as Response;

describe("trackApi", () => {
  it("names real actions and keeps only safe fields", () => {
    const body = JSON.stringify({ clip_id: "c1", voice_map: { "1": "Male 1" }, secret_note: "x" });
    trackApi("/api/sessions", { method: "POST", body }, ok, 812, true);
    expect(sent).toHaveLength(1);
    expect(sent[0]?.props.what).toBe("Started a voice session");
    expect(sent[0]?.props.clip_id).toBe("c1");
    expect(sent[0]?.props).not.toHaveProperty("secret_note");
  });

  it("never sends what was posted to the keys endpoint", () => {
    trackApi("/api/keys", { method: "POST", body: JSON.stringify({ fish: "sk-123", enabled: true }) }, ok, 5, true);
    expect(sent[0]?.props.what).toBe("Saved API keys");
    expect(JSON.stringify(sent[0]?.props)).not.toContain("sk-123");
    expect(sent[0]?.props).not.toHaveProperty("enabled");
  });

  it("skips plain reads but reports failures and refused codes", () => {
    trackApi("/api/clips", {}, ok, 5, false);
    expect(sent).toHaveLength(0);
    trackApi("/api/clips", {}, { ok: false, status: 500 } as Response, 5, false);
    expect(sent[0]?.props).toMatchObject({ ok: false, status: 500 });
    trackApi("/api/clips", {}, { ok: false, status: 401 } as Response, 5, true);
    expect(sent[1]).toMatchObject({ name: "access_code", props: { ok: false, entered: true } });
  });
});
