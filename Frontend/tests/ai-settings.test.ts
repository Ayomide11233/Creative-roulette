import { describe, expect, it } from "vitest";

import {
  connectionMatches,
  draftFromView,
  expiresText,
  isDirty,
  switchMode,
  switchProvider,
  toPayload,
  validateDraft,
} from "../lib/ai-settings";
import { makeView } from "./fixtures";

describe("ai-settings helpers", () => {
  it("starts from the server default when nothing is saved", () => {
    const d = draftFromView(makeView());
    expect(d).toMatchObject({ mode: "local", provider: "ollama", textModel: "llama3.2", visionModel: "gemma3:4b" });
    expect(isDirty(makeView(), d)).toBe(false);
  });

  it("starts from saved cloud settings", () => {
    const view = makeView({
      mode: "custom",
      settings: { provider: "gemini", base_url: null, text_model: "gemini-2.5-pro", vision_model: "gemini-2.5-flash", updated_at: null },
    });
    expect(draftFromView(view)).toMatchObject({ mode: "cloud", provider: "gemini", textModel: "gemini-2.5-pro" });
  });

  it("switching to cloud picks a provider and its default models", () => {
    const view = makeView();
    const d = switchMode(view, draftFromView(view), "cloud");
    expect(d.mode).toBe("cloud");
    expect(d.provider).toBe("anthropic");
    expect(d.visionModel).toBe("claude-opus-5-5");
    expect(switchProvider(view, d, "openai").textModel).toBe("gpt-5-mini");
    expect(isDirty(view, d)).toBe(true);
  });

  it("validates in plain language", () => {
    const view = makeView();
    const d = draftFromView(view);
    expect(validateDraft(view, d)).toBeNull();
    expect(validateDraft(view, { ...d, baseUrl: "" })).toMatch(/Ollama address/);
    expect(validateDraft(view, { ...d, baseUrl: "ftp://x" })).toMatch(/http/);
    expect(validateDraft(view, { ...d, baseUrl: "http://me:pw@host" })).toMatch(/username or password/);
    expect(validateDraft(view, { ...d, visionModel: "" })).toMatch(/vision model/);
    expect(validateDraft(view, { ...d, textModel: "bad name" })).toMatch(/characters/);
  });

  it("payload never carries a key and trims input", () => {
    const view = makeView();
    const p = toPayload({ ...draftFromView(view), textModel: "  llama3.2 " });
    expect(p).toEqual({ provider: "ollama", base_url: "http://localhost:11434", text_model: "llama3.2", vision_model: "gemma3:4b" });
    expect(Object.keys(p)).not.toContain("api_key");
  });

  it("matches connections to the drafted provider", () => {
    const conn = { provider: "openai" as const, base_url: null, expires_at: "2030-01-01T00:00:00Z" };
    const d = switchProvider(makeView(), switchMode(makeView(), draftFromView(makeView()), "cloud"), "openai");
    expect(connectionMatches(conn, d)).toBe(true);
    expect(connectionMatches(conn, { ...d, provider: "gemini" })).toBe(false);
    expect(connectionMatches(null, d)).toBe(false);
  });

  it("describes expiry", () => {
    const now = new Date("2026-01-01T10:00:00Z");
    expect(expiresText("2026-01-01T10:30:00Z", now)).toBe("ends in 30 minutes");
    expect(expiresText("2026-01-01T13:00:00Z", now)).toBe("ends in 3 hours");
    expect(expiresText("2026-01-01T09:00:00Z", now)).toBe("has ended");
  });
});
