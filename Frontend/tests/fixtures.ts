import type { AISettingsView, AITestResult, MaterialView } from "../lib/types";

export const KEY = "sk-test-SECRET-1234567890abcdef";

export function makeView(over: Partial<AISettingsView> = {}): AISettingsView {
  return {
    mode: "default",
    settings: null,
    connection: null,
    server_default: { provider: "ollama", text_model: "llama3.2", vision_model: "gemma3:4b", ai_enabled: true },
    providers: [
      {
        id: "ollama", label: "Ollama (local)", kind: "local", needs_key: false, needs_base_url: true,
        default_base_url: "http://localhost:11434", default_text_model: "llama3.2", default_vision_model: "gemma3:4b",
        key_url: null, docs_url: "https://ollama.com/download", blurb: "Free, runs on your own computer.",
      },
      {
        id: "openai", label: "OpenAI", kind: "cloud", needs_key: true, needs_base_url: false,
        default_base_url: "https://api.openai.com/v1", default_text_model: "gpt-5-mini", default_vision_model: "gpt-5-mini",
        key_url: "https://platform.openai.com/api-keys", docs_url: null, blurb: "GPT models.",
      },
      {
        id: "anthropic", label: "Anthropic (Claude)", kind: "cloud", needs_key: true, needs_base_url: false,
        default_base_url: "https://api.anthropic.com", default_text_model: "claude-opus-5-5",
        default_vision_model: "claude-opus-5-5", key_url: "https://platform.claude.com/settings/keys", docs_url: null,
        blurb: "Claude models.",
      },
      {
        id: "gemini", label: "Google Gemini", kind: "cloud", needs_key: true, needs_base_url: false,
        default_base_url: "https://generativelanguage.googleapis.com/v1beta", default_text_model: "gemini-2.5-flash",
        default_vision_model: "gemini-2.5-flash", key_url: "https://aistudio.google.com/apikey", docs_url: null,
        blurb: "Gemini models.",
      },
      {
        id: "openai_compatible", label: "Other (OpenAI-compatible)", kind: "cloud", needs_key: true,
        needs_base_url: true, default_base_url: null, default_text_model: "", default_vision_model: "", key_url: null,
        docs_url: null, blurb: "OpenRouter, Groq and others.",
      },
    ],
    policy: { allow_private_addresses: true, session_minutes: 480, server_in_docker: false },
    ...over,
  };
}

export function localResult(over: Partial<AITestResult> = {}): AITestResult {
  return {
    ok: false,
    reachable: true,
    models: [
      { name: "llama3.2:latest", vision: false },
      { name: "gemma3:4b", vision: true },
    ],
    error: null,
    text_model: { name: "llama3.2", found: true, vision: false, install_command: null, message: null },
    vision_model: {
      name: "qwen2.5vl:7b", found: false, vision: null, install_command: "ollama pull qwen2.5vl:7b",
      message: "Your vision model isn't installed yet.",
    },
    problems: ["Your vision model isn't installed yet. (qwen2.5vl:7b)"],
    warnings: [],
    ...over,
  };
}

export function makeMaterial(over: Partial<MaterialView> = {}): MaterialView {
  const kind = (id: string, title: string, builtin: number, auto: boolean, seen = 0.2, yours = 0) => ({
    id, title, per_run: 3, builtin, yours, seen_share: seen, auto,
  });
  return {
    auto_generate: false,
    status: { state: "idle", message: null, added: {}, trigger: null, started_at: null, finished_at: null },
    kinds: [
      kind("location", "Cities", 14, true, 0.71),
      kind("client_type", "Client types", 12, true),
      kind("name_word", "Client names", 27, true, 0.81),
      kind("constraint", "Constraints", 22, true),
      kind("mood", "Moods", 9, false),
    ],
    terms: [],
    ai: { available: true, reason: null, provider_label: "Ollama (local)", model: "llama3.2", source: "user" },
    limits: { max_terms: 600, used: 0 },
    ...over,
  };
}
