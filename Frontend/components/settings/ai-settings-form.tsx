"use client";

import { AnimatePresence, motion } from "framer-motion";
import { useMemo, useState } from "react";

import { Button, Field, Meta, Notice, TextInput } from "../ui";
import { ModelPicker } from "./model-picker";
import { TestResultView } from "./test-result";
import {
  connectionMatches,
  draftFromView,
  expiresText,
  isDirty,
  providerInfo,
  switchMode,
  switchProvider,
  toPayload,
  validateDraft,
  type AIDraft,
  type AIMode,
} from "../../lib/ai-settings";
import { api, ApiError } from "../../lib/api";
import { useUnsavedGuard } from "../../lib/use-unsaved-guard";
import type { AIModelInfo, AISettingsView, AITestResult, ProviderId } from "../../lib/types";

type Busy = "test" | "save" | "reset" | "connect" | "disconnect" | null;
type Message = { tone: "error" | "info"; text: string } | null;
type ConnectResponse = { connection: AISettingsView["connection"]; test: AITestResult; settings: AISettingsView };

function errorText(err: unknown, fallback: string): string {
  return err instanceof ApiError ? err.message : fallback;
}

export function AISettingsForm({ initial }: { initial: AISettingsView }) {
  const [view, setView] = useState(initial);
  const [draft, setDraft] = useState<AIDraft>(() => draftFromView(initial));
  const [models, setModels] = useState<AIModelInfo[] | null>(null);
  const [result, setResult] = useState<AITestResult | null>(null);
  const [busy, setBusy] = useState<Busy>(null);
  const [message, setMessage] = useState<Message>(null);
  // The API key exists only here, in this field's state, until it is sent. Never stored anywhere.
  const [apiKey, setApiKey] = useState("");

  const dirty = isDirty(view, draft);
  useUnsavedGuard(dirty);

  const info = providerInfo(view, draft.provider);
  const connected = connectionMatches(view.connection, draft);
  const problem = validateDraft(view, draft);
  const cloudProviders = useMemo(() => view.providers.filter((p) => p.kind === "cloud"), [view.providers]);

  function update(next: AIDraft) {
    if (next.provider !== draft.provider || next.baseUrl !== draft.baseUrl) {
      setModels(null);
      setResult(null);
    }
    if (next.provider !== draft.provider) setApiKey("");
    setDraft(next);
    setMessage(null);
  }

  function absorbTest(res: AITestResult) {
    setResult(res);
    if (res.reachable) setModels(res.models);
  }

  async function runTest() {
    setBusy("test");
    setMessage(null);
    try {
      const body: Record<string, unknown> = { ...toPayload(draft) };
      if (draft.mode === "cloud" && apiKey.trim()) body.api_key = apiKey.trim();
      absorbTest(await api<AITestResult>("/settings/ai/test", { method: "POST", body }));
    } catch (err) {
      setMessage({ tone: "error", text: errorText(err, "The test didn't run. Try again.") });
    } finally {
      setBusy(null);
    }
  }

  async function save() {
    if (problem) {
      setMessage({ tone: "error", text: problem });
      return;
    }
    setBusy("save");
    setMessage(null);
    try {
      const next = await api<AISettingsView>("/settings/ai", { method: "PUT", body: toPayload(draft) });
      setView(next);
      setDraft(draftFromView(next));
      const needsConnect = draft.mode === "cloud" && !connectionMatches(next.connection, draft);
      setMessage({
        tone: "info",
        text: needsConnect
          ? "Saved. Connect your API key below to start using this provider."
          : "Saved. Client questions and reviews now use this AI.",
      });
    } catch (err) {
      setMessage({ tone: "error", text: errorText(err, "Your settings weren't saved. Try again.") });
    } finally {
      setBusy(null);
    }
  }

  async function reset() {
    if (!window.confirm("Go back to this server's default AI? Your saved choices and any connected key are removed.")) return;
    setBusy("reset");
    setMessage(null);
    try {
      const next = await api<AISettingsView>("/settings/ai", { method: "DELETE" });
      setView(next);
      setDraft(draftFromView(next));
      setModels(null);
      setResult(null);
      setApiKey("");
      setMessage({ tone: "info", text: "Back to the default. This server's built-in AI is used again." });
    } catch (err) {
      setMessage({ tone: "error", text: errorText(err, "Couldn't reset. Try again.") });
    } finally {
      setBusy(null);
    }
  }

  async function connect() {
    if (problem) {
      setMessage({ tone: "error", text: problem });
      return;
    }
    if (info?.needs_key && draft.provider !== "openai_compatible" && !apiKey.trim()) {
      setMessage({ tone: "error", text: "Paste your API key to connect." });
      return;
    }
    setBusy("connect");
    setMessage(null);
    const key = apiKey.trim();
    setApiKey(""); // clear the field straight away; the key is not shown again
    try {
      const res = await api<ConnectResponse>("/settings/ai/connection", {
        method: "POST",
        body: { ...toPayload(draft), api_key: key || null },
      });
      setView(res.settings);
      setDraft(draftFromView(res.settings));
      absorbTest(res.test);
      setMessage({
        tone: "info",
        text: res.test.ok
          ? `Connected to ${info?.label}. Your settings are saved.`
          : `Your key works and is connected, but check the model notes below.`,
      });
    } catch (err) {
      setMessage({ tone: "error", text: errorText(err, "We couldn't connect. Check your key and try again.") });
    } finally {
      setBusy(null);
    }
  }

  async function disconnect() {
    setBusy("disconnect");
    setMessage(null);
    try {
      const next = await api<AISettingsView>("/settings/ai/connection", { method: "DELETE" });
      setView(next);
      setMessage({ tone: "info", text: "Disconnected. The key was removed from the server." });
    } catch (err) {
      setMessage({ tone: "error", text: errorText(err, "Couldn't disconnect. Try again.") });
    } finally {
      setBusy(null);
    }
  }

  return (
    <div className="space-y-12">
      <CurrentlyUsing view={view} />

      {view.mode === "default" ? <Welcome /> : null}

      <section aria-labelledby="ai-choice">
        <h2 id="ai-choice" className="font-display text-3xl font-black">
          Choose how your AI works
        </h2>
        <p className="mt-2 max-w-[62ch] font-display text-lg leading-snug opacity-80">
          Choose an AI provider that works best for you. You can run AI on your own computer or connect to a cloud AI
          service.
        </p>
        <div role="radiogroup" aria-label="AI type" className="mt-6 grid gap-4 md:grid-cols-2">
          <ModeCard
            mode="local"
            current={draft.mode}
            onSelect={(m) => update(switchMode(view, draft, m))}
            title="Local AI"
            points={[
              "Run AI on your own computer",
              "Uses Ollama (free)",
              "More control over your data",
              "Needs a one-time setup",
            ]}
          />
          <ModeCard
            mode="cloud"
            current={draft.mode}
            onSelect={(m) => update(switchMode(view, draft, m))}
            title="Cloud AI"
            points={[
              "Connect an AI company you already use",
              "Use your own API key",
              "Nothing to install",
              "The provider may charge you for use",
            ]}
          />
        </div>
      </section>

      <AnimatePresence mode="wait" initial={false}>
        {draft.mode === "local" ? (
          <motion.section
            key="local"
            initial={{ opacity: 0, y: 8 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0 }}
            aria-labelledby="local-ai"
            className="space-y-6 border-2 border-current px-5 py-6 md:px-8"
          >
            <header>
              <h2 id="local-ai" className="font-display text-2xl font-black">
                Local AI with Ollama
              </h2>
              <p className="mt-2 max-w-[62ch] font-display leading-snug">
                Connect to an AI running on your computer. Your creative work can be evaluated locally without sending it
                to an external AI provider.
              </p>
              <p className="mt-2 max-w-[62ch] font-mono text-xs leading-relaxed opacity-70">
                Local doesn&apos;t mean everything stays on your computer: your account, briefs and uploads are still
                stored by the Creative Roulette server you&apos;re using. Only the AI&apos;s thinking happens on Ollama.
              </p>
            </header>

            <details className="border-2 hairline px-4 py-3">
              <summary className="cursor-pointer font-display font-semibold">New to Ollama? Set it up in 3 steps</summary>
              <ol className="mt-3 list-decimal space-y-2 pl-5 font-display leading-snug">
                <li>
                  Download and install Ollama from{" "}
                  <a href="https://ollama.com/download" target="_blank" rel="noopener noreferrer" className="text-signal underline underline-offset-4">
                    ollama.com
                  </a>
                  . It runs quietly in the background.
                </li>
                <li>
                  Get a chat model and a vision model. Open a terminal and run{" "}
                  <code className="bg-ink px-1 font-mono text-xs text-chalk">ollama pull llama3.2</code> and{" "}
                  <code className="bg-ink px-1 font-mono text-xs text-chalk">ollama pull gemma3:4b</code>.
                </li>
                <li>Come back here and press &ldquo;Test connection&rdquo;.</li>
              </ol>
            </details>

            <Field
              label="Ollama server address"
              hint="Your Ollama address tells Creative Brief Roulette where your local AI is running."
            >
              <TextInput
                value={draft.baseUrl}
                onChange={(e) => update({ ...draft, baseUrl: e.target.value })}
                placeholder="http://localhost:11434"
                autoComplete="off"
                spellCheck={false}
                inputMode="url"
              />
            </Field>
            <p className={`max-w-[62ch] font-mono text-xs leading-relaxed ${view.policy.server_in_docker ? "" : "opacity-70"}`}>
              <code>localhost</code> means the computer running the backend, not necessarily yours. If you use Docker,
              you may need <code>http://host.docker.internal:11434</code>.
              {view.policy.server_in_docker ? " This server is running in Docker, so that is probably the one you want." : ""}
            </p>
            {!view.policy.allow_private_addresses ? (
              <Notice tone="info">
                This server only allows public addresses, so &ldquo;localhost&rdquo; won&apos;t work here. Use an
                address your Ollama can be reached at over the internet.
              </Notice>
            ) : null}

            <div className="flex flex-wrap gap-3">
              <Button type="button" variant="outline" onClick={runTest} disabled={busy !== null || !draft.baseUrl.trim()}>
                {busy === "test" ? "Testing…" : models ? "Refresh installed models" : "Test connection"}
              </Button>
            </div>
            <TestResultView result={result} />

            <div className="grid gap-6 md:grid-cols-2">
              <ModelPicker
                role="text"
                value={draft.textModel}
                onChange={(v) => update({ ...draft, textModel: v })}
                models={models}
                check={result?.text_model ?? null}
              />
              <ModelPicker
                role="vision"
                value={draft.visionModel}
                onChange={(v) => update({ ...draft, visionModel: v })}
                models={models}
                check={result?.vision_model ?? null}
              />
            </div>
          </motion.section>
        ) : (
          <motion.section
            key="cloud"
            initial={{ opacity: 0, y: 8 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0 }}
            aria-labelledby="cloud-ai"
            className="space-y-6 border-2 border-current px-5 py-6 md:px-8"
          >
            <header>
              <h2 id="cloud-ai" className="font-display text-2xl font-black">
                Cloud AI
              </h2>
              <p className="mt-2 max-w-[62ch] font-display leading-snug">
                When you ask the client a question or request a review, Creative Roulette sends the brief and images of
                your submitted work to the provider you choose. Their terms and prices apply.
              </p>
            </header>

            <fieldset>
              <legend className="font-mono text-xs tracking-wide opacity-70">Provider</legend>
              <div role="radiogroup" aria-label="Cloud provider" className="mt-2 grid gap-2 sm:grid-cols-2">
                {cloudProviders.map((p) => (
                  <ProviderOption
                    key={p.id}
                    id={p.id}
                    label={p.label}
                    blurb={p.blurb}
                    selected={draft.provider === p.id}
                    onSelect={(id) => update(switchProvider(view, draft, id))}
                  />
                ))}
              </div>
            </fieldset>

            {info?.needs_base_url ? (
              <Field label="Provider address" hint="The API address from your provider's docs, usually ending in /v1.">
                <TextInput
                  value={draft.baseUrl}
                  onChange={(e) => update({ ...draft, baseUrl: e.target.value })}
                  placeholder="https://openrouter.ai/api/v1"
                  autoComplete="off"
                  spellCheck={false}
                  inputMode="url"
                />
              </Field>
            ) : null}

            <ConnectionState view={view} connected={connected} label={info?.label ?? "this provider"} />

            <div>
              <label htmlFor="api-key" className="font-mono text-xs tracking-wide opacity-70">
                API key{draft.provider === "openai_compatible" ? " (if your provider needs one)" : ""}
              </label>
              <p className="mt-1 max-w-[62ch] font-display text-sm opacity-70">
                Your API key is used by Creative Brief Roulette to make requests to your selected AI provider. Never share
                your key with anyone.
              </p>
              <div className="mt-2">
                <TextInput
                  id="api-key"
                  type="password"
                  value={apiKey}
                  onChange={(e) => setApiKey(e.target.value)}
                  placeholder={connected ? "Connected. Paste a new key to replace it." : "Paste your key here"}
                  autoComplete="off"
                  spellCheck={false}
                  data-1p-ignore
                  data-lpignore="true"
                />
              </div>
              <p className="mt-2 font-mono text-xs leading-relaxed opacity-70">
                {info?.key_url ? (
                  <>
                    <a href={info.key_url} target="_blank" rel="noopener noreferrer" className="text-signal underline underline-offset-4">
                      Get an API key from {info.label}
                    </a>
                    {" · "}
                  </>
                ) : null}
                Connections last for this session only, up to {Math.round(view.policy.session_minutes / 60)} hours. They
                end when you sign out, disconnect, or the server restarts, and then you reconnect. Your key is kept in
                the server&apos;s memory, never saved to its database, and never shown again.
              </p>
            </div>

            <div className="flex flex-wrap gap-3">
              <Button type="button" onClick={connect} disabled={busy !== null}>
                {busy === "connect" ? "Connecting…" : connected ? "Reconnect" : "Connect"}
              </Button>
              <Button
                type="button"
                variant="outline"
                onClick={runTest}
                disabled={busy !== null || (!apiKey.trim() && !connected && draft.provider !== "openai_compatible")}
              >
                {busy === "test" ? "Testing…" : "Test connection"}
              </Button>
              {view.connection ? (
                <Button type="button" variant="danger" onClick={disconnect} disabled={busy !== null}>
                  {busy === "disconnect" ? "Disconnecting…" : "Disconnect"}
                </Button>
              ) : null}
            </div>
            <TestResultView result={result} />

            <div className="grid gap-6 md:grid-cols-2">
              <ModelPicker
                role="text"
                value={draft.textModel}
                onChange={(v) => update({ ...draft, textModel: v })}
                models={models}
                check={result?.text_model ?? null}
              />
              <ModelPicker
                role="vision"
                value={draft.visionModel}
                onChange={(v) => update({ ...draft, visionModel: v })}
                models={models}
                check={result?.vision_model ?? null}
              />
            </div>
            {!models ? (
              <p className="font-mono text-xs opacity-60">Connect or test to see every model your key can use.</p>
            ) : null}
          </motion.section>
        )}
      </AnimatePresence>

      <section aria-label="Save or reset" className="space-y-4 border-t-2 border-current pt-6">
        <div className="flex flex-wrap items-center gap-3">
          <Button type="button" onClick={save} disabled={busy !== null}>
            {busy === "save" ? "Saving…" : "Save settings"}
          </Button>
          <Button type="button" variant="ghost" onClick={reset} disabled={busy !== null}>
            {busy === "reset" ? "Resetting…" : "Reset to defaults"}
          </Button>
          {dirty ? <Meta>Unsaved changes</Meta> : null}
        </div>
        {message ? <Notice tone={message.tone}>{message.text}</Notice> : null}
      </section>
    </div>
  );
}

function ModeCard({
  mode,
  current,
  onSelect,
  title,
  points,
}: {
  mode: AIMode;
  current: AIMode;
  onSelect: (m: AIMode) => void;
  title: string;
  points: string[];
}) {
  const selected = mode === current;
  return (
    <label
      className={`block cursor-pointer border-2 px-5 py-5 transition-colors focus-within:outline focus-within:outline-2 focus-within:outline-signal ${
        selected ? "border-signal bg-signal text-chalk" : "border-current hover:bg-ink/5"
      }`}
    >
      <input
        type="radio"
        name="ai-mode"
        value={mode}
        checked={selected}
        onChange={() => onSelect(mode)}
        className="sr-only"
      />
      <span className="font-display text-2xl font-black">{title}</span>
      <ul className="mt-3 space-y-1 font-display leading-snug">
        {points.map((p) => (
          <li key={p}>— {p}</li>
        ))}
      </ul>
    </label>
  );
}

function ProviderOption({
  id,
  label,
  blurb,
  selected,
  onSelect,
}: {
  id: ProviderId;
  label: string;
  blurb: string;
  selected: boolean;
  onSelect: (id: ProviderId) => void;
}) {
  return (
    <label
      className={`block cursor-pointer border-2 px-4 py-3 focus-within:outline focus-within:outline-2 focus-within:outline-signal ${
        selected ? "border-signal" : "border-current/30 hover:border-current"
      }`}
    >
      <input type="radio" name="cloud-provider" value={id} checked={selected} onChange={() => onSelect(id)} className="sr-only" />
      <span className={`font-display font-bold ${selected ? "text-signal" : ""}`}>{label}</span>
      <span className="mt-1 block font-mono text-[11px] leading-relaxed opacity-70">{blurb}</span>
    </label>
  );
}

function ConnectionState({ view, connected, label }: { view: AISettingsView; connected: boolean; label: string }) {
  if (connected && view.connection) {
    return (
      <p className="flex flex-wrap items-center gap-2 font-mono text-xs" role="status">
        <span className="inline-block h-2 w-2 bg-signal" aria-hidden />
        Connected to {label} · {expiresText(view.connection.expires_at)}
      </p>
    );
  }
  return (
    <p className="flex flex-wrap items-center gap-2 font-mono text-xs opacity-70" role="status">
      <span className="inline-block h-2 w-2 border border-current" aria-hidden />
      Not connected to {label} yet
    </p>
  );
}

function CurrentlyUsing({ view }: { view: AISettingsView }) {
  const s = view.settings;
  let text: string;
  if (!view.server_default.ai_enabled) {
    text = "AI is switched off on this server. Everything else works; the client gives simple, rule-based answers.";
  } else if (!s) {
    text = `This server's built-in AI (Ollama: ${view.server_default.text_model} for chat, ${view.server_default.vision_model} for reviews).`;
  } else {
    const p = providerInfo(view, s.provider);
    const live = p?.kind !== "cloud" || (view.connection && view.connection.provider === s.provider);
    text = `Your ${p?.label ?? s.provider}: ${s.text_model} for chat, ${s.vision_model} for reviews.${
      live ? "" : " Not connected right now, so client answers are rule-based until you connect."
    }`;
  }
  return (
    <div className="border-l-4 border-signal py-1 pl-4">
      <Meta>Right now you&apos;re using</Meta>
      <p className="mt-1 max-w-[70ch] font-display text-lg leading-snug">{text}</p>
    </div>
  );
}

function Welcome() {
  return (
    <div className="bg-ink px-5 py-5 text-chalk md:px-8">
      <p className="font-display text-xl font-black">New here? You don&apos;t have to set anything up.</p>
      <p className="mt-2 max-w-[66ch] font-display leading-snug opacity-90">
        Briefs, timers and your portfolio work without any AI. AI adds two things: a client you can interview, and a
        creative-director review of your finished work. Pick <strong>Local AI</strong> to run it free on your own
        computer, or <strong>Cloud AI</strong> to use an account you already have with OpenAI, Anthropic or Google.
      </p>
    </div>
  );
}
