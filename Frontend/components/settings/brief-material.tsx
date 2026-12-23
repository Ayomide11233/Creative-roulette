"use client";

import { AnimatePresence, motion } from "framer-motion";
import { useCallback, useEffect, useMemo, useState } from "react";

import { Button, Meta, Notice, Spinner } from "../ui";
import { api, ApiError } from "../../lib/api";
import type { MaterialView } from "../../lib/types";

const POLL_MS = 3000;

function errorText(err: unknown, fallback: string): string {
  return err instanceof ApiError ? err.message : fallback;
}

/**
 * Your brief material: see how much of the ingredient pool you've already met,
 * ask your AI to invent more, switch on automatic top-ups, and remove what you don't like.
 */
export function BriefMaterial() {
  const [view, setView] = useState<MaterialView | null>(null);
  const [chosen, setChosen] = useState<string[] | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    try {
      const next = await api<MaterialView>("/settings/material");
      setView(next);
      setChosen((c) => c ?? next.kinds.filter((k) => k.auto).map((k) => k.id));
    } catch (err) {
      setError(errorText(err, "Couldn't load your brief material."));
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const running = view?.status.state === "running";
  useEffect(() => {
    if (!running) return;
    const timer = window.setInterval(load, POLL_MS);
    return () => window.clearInterval(timer);
  }, [running, load]);

  const titles = useMemo(() => Object.fromEntries((view?.kinds ?? []).map((k) => [k.id, k.title])), [view]);
  const grouped = useMemo(() => {
    const out: Record<string, MaterialView["terms"]> = {};
    for (const t of view?.terms ?? []) (out[t.kind] ??= []).push(t);
    return out;
  }, [view]);

  if (!view) {
    return (
      <section aria-labelledby="material-heading" className="space-y-3">
        <h2 id="material-heading" className="font-display text-3xl font-black">
          Your brief material
        </h2>
        {error ? <Notice>{error}</Notice> : <Spinner label="Loading your brief material" />}
      </section>
    );
  }

  const selected = chosen ?? [];
  const perRun = view.kinds.filter((k) => selected.includes(k.id)).reduce((n, k) => n + k.per_run, 0);

  async function act(fn: () => Promise<MaterialView>, fallback: string) {
    setBusy(true);
    setError("");
    try {
      setView(await fn());
    } catch (err) {
      setError(errorText(err, fallback));
    } finally {
      setBusy(false);
    }
  }

  const generate = () =>
    act(
      () => api<MaterialView>("/settings/material/generate", { method: "POST", body: { kinds: selected } }),
      "Generation didn't start. Try again.",
    );
  const setAuto = (on: boolean) =>
    act(() => api<MaterialView>("/settings/material", { method: "PUT", body: { auto_generate: on } }), "Couldn't save that.");
  const remove = (id: string) =>
    act(() => api<MaterialView>(`/settings/material/terms/${id}`, { method: "DELETE" }), "Couldn't remove that.");
  const removeAll = () => {
    if (!window.confirm("Remove all the material your AI made? Briefs you already have keep working.")) return;
    act(() => api<MaterialView>("/settings/material/terms", { method: "DELETE" }), "Couldn't remove your material.");
  };

  const toggle = (id: string) =>
    setChosen((c) => ((c ?? []).includes(id) ? (c ?? []).filter((k) => k !== id) : [...(c ?? []), id]));

  return (
    <section aria-labelledby="material-heading" className="space-y-8">
      <header>
        <h2 id="material-heading" className="font-display text-3xl font-black">
          Your brief material
        </h2>
        <p className="mt-2 max-w-[64ch] font-display text-lg leading-snug opacity-80">
          Every brief is built from ingredients: cities, client types, client names, constraints and more. After a while
          you start to recognise them. Ask your AI to invent new ones. They&apos;re private to you, and they mix into
          your spins, rerolls and MAKE IT HARDER.
        </p>
        <p className="mt-2 max-w-[64ch] font-mono text-xs leading-relaxed opacity-70">
          Spins already steer away from what you saw in your last few briefs, with or without AI.
        </p>
      </header>

      <div className={`border-l-4 py-1 pl-4 ${view.ai.available ? "border-signal" : "border-clay"}`}>
        <Meta>Invented by</Meta>
        {view.ai.available ? (
          <p className="mt-1 font-display leading-snug">
            {view.ai.source === "server" ? "This server's built-in AI" : `Your ${view.ai.provider_label}`} ·{" "}
            <span className="font-mono text-sm">{view.ai.model}</span> (your text model)
          </p>
        ) : (
          <p className="mt-1 font-display leading-snug text-clay">
            {view.ai.reason ?? "Your AI isn't ready."}{" "}
            <a href="#ai-choice" className="font-mono text-xs font-semibold text-signal underline underline-offset-4">
              Set up your AI above →
            </a>
          </p>
        )}
      </div>

      <fieldset>
        <legend className="font-mono text-xs tracking-wide opacity-70">What should your AI invent?</legend>
        <div className="mt-3 grid gap-2 sm:grid-cols-2">
          {view.kinds.map((k) => {
            const on = selected.includes(k.id);
            return (
              <label
                key={k.id}
                className={`flex cursor-pointer gap-3 border-2 px-3 py-3 focus-within:outline focus-within:outline-2 focus-within:outline-signal ${
                  on ? "border-signal" : "border-current/25 hover:border-current"
                }`}
              >
                <input type="checkbox" checked={on} onChange={() => toggle(k.id)} className="mt-1 accent-[#2B2BE8]" />
                <span className="min-w-0 flex-1">
                  <span className="flex flex-wrap items-baseline justify-between gap-x-3">
                    <span className="font-display font-bold">{k.title}</span>
                    <span className="font-mono text-[11px] opacity-70">
                      {k.builtin} built in{k.yours ? ` + ${k.yours} yours` : ""}
                    </span>
                  </span>
                  <span className="mt-2 block h-1.5 bg-current/10" aria-hidden>
                    <span
                      className={`block h-full ${k.seen_share >= 0.6 ? "bg-clay" : "bg-signal"}`}
                      style={{ width: `${Math.round(k.seen_share * 100)}%` }}
                    />
                  </span>
                  <span className="mt-1 block font-mono text-[11px] opacity-60">
                    {Math.round(k.seen_share * 100)}% seen in your recent briefs
                    {k.seen_share >= 0.6 ? " · running low" : ""}
                  </span>
                </span>
              </label>
            );
          })}
        </div>
      </fieldset>

      <div className="space-y-3">
        <div className="flex flex-wrap items-center gap-3">
          <Button type="button" onClick={generate} disabled={busy || running || !view.ai.available || !selected.length}>
            {running ? "Inventing…" : "Generate new material"}
          </Button>
          {selected.length ? <Meta>About {perRun} new items · checked before they&apos;re added</Meta> : null}
        </div>
        <AnimatePresence mode="wait">
          {running ? (
            <motion.div key="run" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}>
              <Spinner
                label={`Your AI is inventing new material${view.status.trigger === "auto" ? " (automatic top-up)" : ""}. This can take a minute or two on local AI. You can keep using the app.`}
              />
            </motion.div>
          ) : view.status.state === "done" && view.status.message ? (
            <Notice tone="info">{view.status.message}</Notice>
          ) : view.status.state === "failed" && view.status.message ? (
            <Notice>{view.status.message}</Notice>
          ) : null}
        </AnimatePresence>
        {error ? <Notice>{error}</Notice> : null}
      </div>

      <label className="flex max-w-[64ch] cursor-pointer gap-3 border-2 border-current px-4 py-4">
        <input
          type="checkbox"
          checked={view.auto_generate}
          onChange={(e) => setAuto(e.target.checked)}
          disabled={busy}
          className="mt-1 accent-[#2B2BE8]"
        />
        <span>
          <span className="font-display font-bold">Top up automatically</span>
          <span className="mt-1 block font-display text-sm leading-snug opacity-80">
            When you&apos;ve seen most of your cities, client types, client names or constraints, Creative Roulette asks
            your AI for more in the background, at most every 6 hours. With a cloud AI this uses your account, so it&apos;s
            off unless you switch it on.
          </span>
        </span>
      </label>

      <div>
        <div className="flex flex-wrap items-baseline justify-between gap-3">
          <h3 className="font-mono text-xs uppercase tracking-[0.18em] opacity-60">
            Made by your AI · {view.limits.used} of {view.limits.max_terms}
          </h3>
          {view.terms.length ? (
            <Button type="button" variant="ghost" size="sm" onClick={removeAll} disabled={busy}>
              Remove all
            </Button>
          ) : null}
        </div>
        {view.terms.length === 0 ? (
          <p className="mt-3 font-display opacity-60">Nothing yet. Generate some material and it shows up here.</p>
        ) : (
          <div className="mt-4 space-y-6">
            {Object.entries(grouped).map(([kind, terms]) => (
              <div key={kind}>
                <h4 className="font-display font-bold">{titles[kind] ?? kind}</h4>
                <ul className="mt-2 divide-y divide-current/15 border-y border-current/15">
                  {terms.map((t) => (
                    <li key={t.id} className="flex items-start justify-between gap-3 py-2">
                      <span className="min-w-0">
                        <span className="font-display font-semibold">{t.label}</span>
                        {t.summary ? <span className="block font-mono text-[11px] opacity-60">{t.summary}</span> : null}
                      </span>
                      <button
                        type="button"
                        onClick={() => remove(t.id)}
                        disabled={busy}
                        aria-label={`Remove ${t.label}`}
                        className="shrink-0 font-mono text-xs underline underline-offset-4 opacity-60 hover:text-clay hover:opacity-100"
                      >
                        Remove
                      </button>
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          </div>
        )}
      </div>
    </section>
  );
}
