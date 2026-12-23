/**
 * Pure helpers for the Settings page: the editable draft, validation and payloads.
 *
 * API keys are deliberately NOT part of the draft. A key lives only in the
 * password field's component state until it is sent, then it is cleared. It is
 * never put in localStorage, sessionStorage, the URL, or logs.
 */
import type { AIConnection, AIProviderInfo, AISettingsView, ProviderId } from "./types";

export type AIMode = "local" | "cloud";

export type AIDraft = {
  mode: AIMode;
  provider: ProviderId;
  baseUrl: string;
  textModel: string;
  visionModel: string;
};

export const DEFAULT_CLOUD: ProviderId = "anthropic";
const MODEL_NAME = /^[A-Za-z0-9][A-Za-z0-9._:/@+-]{0,127}$/;

export function providerInfo(view: AISettingsView, id: ProviderId): AIProviderInfo | undefined {
  return view.providers.find((p) => p.id === id);
}

/** The draft a user starts editing from: their saved settings, else sensible defaults. */
export function draftFromView(view: AISettingsView): AIDraft {
  const s = view.settings;
  if (s) {
    const info = providerInfo(view, s.provider);
    return {
      mode: info?.kind === "cloud" ? "cloud" : "local",
      provider: s.provider,
      baseUrl: s.base_url ?? "",
      textModel: s.text_model,
      visionModel: s.vision_model,
    };
  }
  const local = providerInfo(view, "ollama");
  return {
    mode: "local",
    provider: "ollama",
    baseUrl: local?.default_base_url ?? "http://localhost:11434",
    textModel: view.server_default.text_model || local?.default_text_model || "",
    visionModel: view.server_default.vision_model || local?.default_vision_model || "",
  };
}

/** Switching Local/Cloud or provider: keep what the user typed only when it still makes sense. */
export function switchProvider(view: AISettingsView, draft: AIDraft, provider: ProviderId): AIDraft {
  const info = providerInfo(view, provider);
  if (!info || provider === draft.provider) return draft;
  const saved = view.settings?.provider === provider ? view.settings : null;
  return {
    mode: info.kind === "cloud" ? "cloud" : "local",
    provider,
    baseUrl: saved?.base_url ?? info.default_base_url ?? "",
    textModel: saved?.text_model ?? info.default_text_model,
    visionModel: saved?.vision_model ?? info.default_vision_model,
  };
}

export function switchMode(view: AISettingsView, draft: AIDraft, mode: AIMode): AIDraft {
  if (mode === draft.mode) return draft;
  if (mode === "local") return switchProvider(view, draft, "ollama");
  const savedCloud = view.settings && providerInfo(view, view.settings.provider)?.kind === "cloud";
  return switchProvider(view, draft, savedCloud ? view.settings!.provider : DEFAULT_CLOUD);
}

/** A friendly problem with the draft, or null when it can be saved. */
export function validateDraft(view: AISettingsView, draft: AIDraft): string | null {
  const info = providerInfo(view, draft.provider);
  if (!info) return "Choose an AI provider.";
  if (info.needs_base_url) {
    const url = draft.baseUrl.trim();
    if (!url) return draft.mode === "local" ? "Enter your Ollama address, for example http://localhost:11434." : "Enter your provider's address.";
    if (/\s/.test(url)) return "The address can't contain spaces.";
    if (/^[a-z]+:\/\//i.test(url) && !/^https?:\/\//i.test(url)) return "The address must start with http:// or https://.";
    if (/^https?:\/\/[^/]*@/i.test(url)) return "Remove the username or password from the address.";
  }
  if (!draft.textModel.trim()) return "Choose a text model for client conversations.";
  if (!draft.visionModel.trim()) return "Choose a vision model for reviewing your work.";
  for (const [label, name] of [["text", draft.textModel], ["vision", draft.visionModel]] as const) {
    if (!MODEL_NAME.test(name.trim())) return `The ${label} model name has characters a model name can't have.`;
  }
  return null;
}

export function toPayload(draft: AIDraft) {
  return {
    provider: draft.provider,
    base_url: draft.baseUrl.trim() || null,
    text_model: draft.textModel.trim(),
    vision_model: draft.visionModel.trim(),
  };
}

function normalUrl(url: string | null | undefined): string {
  return (url ?? "").trim().replace(/\/+$/, "").toLowerCase();
}

/** Has the user changed anything since the last save? */
export function isDirty(view: AISettingsView, draft: AIDraft): boolean {
  const start = draftFromView(view);
  return (
    start.provider !== draft.provider ||
    normalUrl(start.baseUrl) !== normalUrl(draft.baseUrl) ||
    start.textModel.trim() !== draft.textModel.trim() ||
    start.visionModel.trim() !== draft.visionModel.trim()
  );
}

/** Does the live connection belong to the provider (and address) in the draft? */
export function connectionMatches(conn: AIConnection | null, draft: AIDraft): boolean {
  if (!conn || conn.provider !== draft.provider) return false;
  if (draft.provider !== "openai_compatible") return true;
  return normalUrl(conn.base_url) === normalUrl(draft.baseUrl);
}

export function expiresText(iso: string, now: Date = new Date()): string {
  const ms = new Date(iso).getTime() - now.getTime();
  if (!Number.isFinite(ms) || ms <= 0) return "has ended";
  const mins = Math.round(ms / 60000);
  if (mins < 60) return `ends in ${mins} minute${mins === 1 ? "" : "s"}`;
  const hours = Math.floor(mins / 60);
  const rest = mins % 60;
  return `ends in ${hours} hour${hours === 1 ? "" : "s"}${rest ? ` ${rest} min` : ""}`;
}

/** Short labels used next to model names. */
export function visionLabel(vision: boolean | null): string {
  if (vision === true) return "can see images";
  if (vision === false) return "text only";
  return "not sure about images";
}
