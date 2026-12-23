"use client";

import { AnimatePresence, motion } from "framer-motion";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useMemo, useState } from "react";
import { PracticeBanner } from "../../components/review/practice-banner";
import { BriefCard } from "../../components/brief-card";
import { SiteHeader } from "../../components/site-header";
import { SlotMachine, type Reel } from "../../components/slot-machine";
import { Button, Meta, Notice, Spinner } from "../../components/ui";
import { api, ApiError } from "../../lib/api";
import { useAuth, useRequireAuth } from "../../lib/auth";
import { usePracticeFromUrl } from "../../lib/use-practice";
import type { Brief, Session, Taxonomy } from "../../lib/types";

const REEL_SLOTS: { slot: string; label: string; kind: string }[] = [
  { slot: "client", label: "Client", kind: "client_type" },
  { slot: "location", label: "Location", kind: "location" },
  { slot: "project", label: "Project", kind: "project" },
  { slot: "mood", label: "Mood", kind: "mood" },
  { slot: "visual_language", label: "Visual language", kind: "visual_language" },
  { slot: "era", label: "Reference era", kind: "era" },
];

const MODES: { value: string; label: string; note: string }[] = [
  { value: "roulette", label: "Roulette", note: "Curated random. The default." },
  { value: "quick_fire", label: "Quick fire", note: "30 minutes, no negotiation." },
  { value: "no_mercy", label: "No mercy", note: "Three extra constraints from the start." },
  { value: "blind", label: "Blind", note: "The brief stays sealed until you start." },
  { value: "custom", label: "Custom", note: "Pin what you want to practise." },
];

const SIZES = [
  { value: "quick", label: "Quick", note: "15–30 min" },
  { value: "standard", label: "Standard", note: "1–2 hours" },
  { value: "deep", label: "Deep dive", note: "3 days" },
];

export default function SpinPage() {
  const { loading } = useRequireAuth("/spin");
  const { user } = useAuth();
  const router = useRouter();

  const [taxonomy, setTaxonomy] = useState<Taxonomy | null>(null);
  const [mode, setMode] = useState("roulette");
  const [size, setSize] = useState("standard");
  const [locked, setLocked] = useState<Record<string, string>>({});
  const [phase, setPhase] = useState<"idle" | "spinning" | "revealed">("idle");
  const [brief, setBrief] = useState<Brief | null>(null);
  const [rerolling, setRerolling] = useState<string | null>(null);
  const [error, setError] = useState("");
  const [starting, setStarting] = useState(false);
  const { practice, clear: clearPractice } = usePracticeFromUrl((s) => {
    setMode(s.mode);
    setSize(s.size);
    setLocked(s.locked);
  });



  useEffect(() => {
    // Signed in, so Custom mode can also pin your own generated material.
    api<Taxonomy>("/taxonomy").then(setTaxonomy).catch(() => null);
  }, []);

  useEffect(() => {
    if (mode === "quick_fire") setSize("quick");
  }, [mode]);

  const reels: Reel[] = useMemo(() => {
    if (!taxonomy) return [];
    return REEL_SLOTS.map((reel) => ({
      slot: reel.slot,
      label: reel.label,
      options: (taxonomy.kinds[reel.kind] ?? [{ slug: "—", label: "—" }]).map((t) => t.label),
    }));
  }, [taxonomy]);

  const sealed = Boolean(brief && (brief.hidden || (brief.blind && !brief.accepted)));

  const result = useMemo(() => {
    if (!brief) return null;
    if (sealed) {
      return REEL_SLOTS.reduce<Record<string, string>>((acc, reel) => {
        acc[reel.slot] = "Sealed";
        return acc;
      }, {});
    }
    return REEL_SLOTS.reduce<Record<string, string>>((acc, reel) => {
      acc[reel.slot] = reel.slot === "client" ? (brief.client_name ?? "") : (brief.components[reel.slot]?.label ?? "");
      return acc;
    }, {});
  }, [brief, sealed]);

  const spin = useCallback(async () => {
    setError("");
    setBrief(null);
    setPhase("spinning");
    try {
      const data = await api<Brief>("/briefs/spin", {
        method: "POST",
        body: { size, mode, locked: mode === "custom" ? locked : {} },
      });
      setBrief(data);
    } catch (err) {
      setPhase("idle");
      setError(err instanceof ApiError ? err.message : "The machine jammed. Try again.");
    }
  }, [size, mode, locked]);

  async function reroll(slot: string) {
    if (!brief) return;
    setRerolling(slot);
    setError("");
    try {
      const data = await api<{ brief: Brief }>(`/briefs/${brief.id}/reroll`, { method: "POST", body: { slot } });
      setBrief(data.brief);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Reroll failed.");
    } finally {
      setRerolling(null);
    }
  }

  async function harder() {
    if (!brief) return;
    setError("");
    try {
      const data = await api<{ brief: Brief }>(`/briefs/${brief.id}/harder`, { method: "POST" });
      setBrief(data.brief);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Couldn't escalate this one.");
    }
  }

  async function start() {
    if (!brief) return;
    setStarting(true);
    setError("");
    try {
      const data = await api<{ session: Session }>(`/briefs/${brief.id}/accept`, { method: "POST" });
      router.push(`/challenge/${data.session.id}`);
    } catch (err) {
      setStarting(false);
      setError(err instanceof ApiError ? err.message : "Couldn't start the clock.");
    }
  }

  if (loading || !user) {
    return (
      <div className="machine min-h-dvh">
        <SiteHeader tone="machine" />
        <div className="px-4 py-24 md:px-8">
          <Spinner label="Opening the machine" />
        </div>
      </div>
    );
  }

  return (
    <div className={phase === "revealed" ? "min-h-dvh" : "machine min-h-dvh"}>
      <SiteHeader tone={phase === "revealed" ? "paper" : "machine"} />

      <main className="mx-auto max-w-[1400px] px-4 pb-28 pt-8 md:px-8">
        <AnimatePresence mode="wait">
          {phase !== "revealed" ? (
            <motion.section key="machine" exit={{ opacity: 0, y: -24 }} transition={{ duration: 0.4 }}>
              <div className="flex flex-wrap items-end justify-between gap-6">
                <h1 className="font-display text-huge font-black uppercase">The machine</h1>
                <Meta>{phase === "spinning" ? "generating…" : "set the terms, then pull"}</Meta>
              </div>

              <PracticeBanner
                practice={practice}
                onClear={() => {
                  clearPractice();
                  setMode("roulette");
                  setLocked({});
                }}
              />

              <div className="mt-8 grid gap-6 md:grid-cols-[1fr_320px]">
                <div>
                  {reels.length ? (
                    <SlotMachine
                      reels={reels}
                      running={phase === "spinning"}
                      result={result}
                      onSettled={() => setPhase("revealed")}
                    />
                  ) : (
                    <div className="border-2 hairline px-5 py-16">
                      <Spinner label="Loading the catalog" />
                    </div>
                  )}

                  <div className="mt-6">
                    <Button
                      onClick={spin}
                      size="lg"
                      disabled={phase === "spinning" || !reels.length}
                      className="w-full bg-signal text-chalk hover:bg-[var(--ink)] hover:text-[var(--paper)]"
                    >
                      {phase === "spinning" ? "Spinning…" : "Spin the roulette"}
                    </Button>
                    <div className="mt-3">
                      <Notice>{error}</Notice>
                    </div>
                  </div>
                </div>

                <aside className="space-y-6 border-2 hairline px-4 py-5">
                  <fieldset>
                    <legend className="font-mono text-xs uppercase tracking-[0.18em] opacity-60">Challenge size</legend>
                    <div className="mt-3 space-y-2">
                      {SIZES.map((option) => (
                        <button
                          key={option.value}
                          onClick={() => setSize(option.value)}
                          disabled={mode === "quick_fire"}
                          className={`flex w-full items-baseline justify-between border-2 px-3 py-2 text-left font-display ${
                            size === option.value ? "border-signal text-signal" : "border-current/25 opacity-70"
                          } disabled:opacity-30`}
                        >
                          <span className="font-semibold">{option.label}</span>
                          <span className="font-mono text-[11px]">{option.note}</span>
                        </button>
                      ))}
                    </div>
                  </fieldset>

                  <fieldset>
                    <legend className="font-mono text-xs uppercase tracking-[0.18em] opacity-60">Mode</legend>
                    <div className="mt-3 space-y-2">
                      {MODES.map((option) => (
                        <button
                          key={option.value}
                          onClick={() => setMode(option.value)}
                          className={`block w-full border-2 px-3 py-2 text-left ${
                            mode === option.value ? "border-signal text-signal" : "border-current/25 opacity-70"
                          }`}
                        >
                          <span className="block font-display font-semibold">{option.label}</span>
                          <span className="block font-mono text-[11px] leading-snug">{option.note}</span>
                        </button>
                      ))}
                    </div>
                  </fieldset>

                  {mode === "custom" && taxonomy ? (
                    <fieldset className="space-y-3">
                      <legend className="font-mono text-xs uppercase tracking-[0.18em] opacity-60">Pin</legend>
                      {(["industry", "project", "location"] as const).map((kindSlot) => {
                        const kind = kindSlot === "industry" ? "industry" : kindSlot;
                        return (
                          <label key={kindSlot} className="block">
                            <span className="font-mono text-[11px] opacity-60">{kindSlot}</span>
                            <select
                              value={locked[kindSlot] ?? ""}
                              onChange={(e) =>
                                setLocked((current) => {
                                  const next = { ...current };
                                  if (e.target.value) next[kindSlot] = e.target.value;
                                  else delete next[kindSlot];
                                  return next;
                                })
                              }
                              className="mt-1 w-full border-2 border-current bg-transparent px-2 py-2 text-sm"
                            >
                              <option value="">Machine decides</option>
                              {(taxonomy.kinds[kind] ?? []).map((term) => (
                                <option key={term.slug} value={term.slug} className="text-ink">
                                  {term.label}
                                </option>
                              ))}
                            </select>
                          </label>
                        );
                      })}
                    </fieldset>
                  ) : null}
                </aside>
              </div>
            </motion.section>
          ) : brief ? (
            <motion.section
              key="brief"
              initial={{ opacity: 0, y: 28 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.45, ease: [0.16, 1, 0.3, 1] }}
            >
              {sealed ? (
                <div className="border-2 border-current px-6 py-16 text-center">
                  <h1 className="font-display text-huge font-black uppercase">Sealed</h1>
                  <p className="mx-auto mt-4 max-w-[40ch] font-display text-xl leading-snug opacity-75">
                    Blind mode. You get {brief.size_range} and{" "}
                    {brief.constraint_count ?? brief.constraints?.length ?? "several"} constraints.
                    Everything else opens when the clock starts.
                  </p>
                </div>
              ) : (
                <BriefCard brief={brief} rerollSlot={reroll} rerolling={rerolling} />
              )}

              <div className="sticky bottom-0 mt-6 border-2 border-current bg-[var(--paper)] px-4 py-4">
                <div className="flex flex-wrap items-center gap-3">
                  <Button onClick={start} size="lg" disabled={starting} className="grow sm:grow-0">
                    {starting ? "Starting…" : "Start the challenge"}
                  </Button>
                  <Button variant="outline" onClick={harder} disabled={brief.accepted}>
                    Make it harder
                  </Button>
                  <Button
                    variant="ghost"
                    onClick={() => {
                      setBrief(null);
                      setPhase("idle");
                    }}
                  >
                    Spin again
                  </Button>
                  <Meta>
                    {brief.rerolls_remaining} reroll{brief.rerolls_remaining === 1 ? "" : "s"} left · escalations{" "}
                    {brief.harder_steps}/4
                  </Meta>
                </div>
                <div className="mt-2">
                  <Notice>{error}</Notice>
                </div>
              </div>
            </motion.section>
          ) : null}
        </AnimatePresence>
      </main>
    </div>
  );
}
