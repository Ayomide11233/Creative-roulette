"use client";

import { AnimatePresence, motion } from "framer-motion";

import { DifficultyMeter } from "../components/difficulty";
import { Meta } from "../components/ui";
import { duration } from "../lib/format";
import type { Brief } from "../lib/types";

const FACTS: { slot: string; label: string }[] = [
  { slot: "client", label: "Client" },
  { slot: "location", label: "Location" },
  { slot: "industry", label: "Industry" },
  { slot: "project", label: "Project" },
  { slot: "mood", label: "Mood" },
  { slot: "visual_language", label: "Visual language" },
  { slot: "energy", label: "Energy" },
  { slot: "era", label: "Reference era" },
];

export function BriefCard({
  brief,
  rerollSlot,
  rerolling,
  compact = false,
}: {
  brief: Brief;
  rerollSlot?: (slot: string) => void;
  rerolling?: string | null;
  compact?: boolean;
}) {
  const personality = brief.client_personality;

  return (
    <article className="border-2 border-current bg-[var(--paper)]">
      <header className="border-b-2 border-current px-5 py-5 md:px-8 md:py-7">
        <div className="flex flex-wrap items-baseline justify-between gap-3">
          <Meta>brief · {brief.seed}</Meta>
          <Meta>
            {brief.size_label} · {brief.size_range} · {duration(brief.time_limit_minutes)} on the clock
          </Meta>
        </div>
        <h1 className="mt-4 font-display text-huge font-black">
          {brief.components.project?.label} for {brief.client_name}
        </h1>
        <p className="mt-3 max-w-[60ch] font-display text-lg leading-snug md:text-xl">{brief.problem}</p>
        <div className="mt-5">
          <DifficultyMeter value={brief.difficulty} steps={brief.harder_steps} />
        </div>
      </header>

      <dl className="grid grid-cols-2 gap-px bg-current/20 md:grid-cols-4">
        {FACTS.map((fact) => {
          const component = brief.components[fact.slot];
          if (!component) return null;
          const canReroll = Boolean(rerollSlot) && ["client", "location", "project", "mood", "visual_language"].includes(fact.slot);
          return (
            <div key={fact.slot} className="group relative bg-[var(--paper)] px-5 py-4">
              <dt className="font-mono text-[10px] uppercase tracking-[0.18em] opacity-60">{fact.label}</dt>
              <AnimatePresence mode="wait" initial={false}>
                <motion.dd
                  key={component.label}
                  initial={{ opacity: 0, y: 10 }}
                  animate={{ opacity: 1, y: 0 }}
                  exit={{ opacity: 0, y: -10 }}
                  transition={{ duration: 0.22 }}
                  className="mt-1 font-display text-lg font-semibold leading-tight"
                >
                  {fact.slot === "client" ? brief.client_name : component.label}
                </motion.dd>
              </AnimatePresence>
              {canReroll && brief.rerolls_remaining > 0 ? (
                <button
                  onClick={() => rerollSlot?.(fact.slot)}
                  disabled={Boolean(rerolling)}
                  className="mt-2 font-mono text-[11px] underline underline-offset-4 opacity-0 transition-opacity focus-visible:opacity-100 group-hover:opacity-70 disabled:opacity-30 md:opacity-0"
                >
                  {rerolling === fact.slot ? "rerolling…" : "reroll this"}
                </button>
              ) : null}
            </div>
          );
        })}
      </dl>

      <div className="grid gap-px bg-current/20 md:grid-cols-2">
        <section className="bg-[var(--paper)] px-5 py-5 md:px-8">
          <h2 className="font-mono text-xs uppercase tracking-[0.18em] opacity-60">Audience</h2>
          <p className="mt-2 max-w-[46ch] font-display text-lg leading-snug">{brief.audience}</p>
        </section>
        {personality ? (
          <section className="bg-[var(--paper)] px-5 py-5 md:px-8">
            <h2 className="font-mono text-xs uppercase tracking-[0.18em] opacity-60">The client</h2>
            <p className="mt-2 max-w-[46ch] font-display text-lg leading-snug">{personality.voice}</p>
            <ul className="mt-3 space-y-1 font-mono text-xs leading-relaxed opacity-80">
              {personality.values?.map((value) => <li key={value}>Cares about {value}.</li>)}
              <li>Wants the audience to feel {personality.wants_audience_to_feel}.</li>
              <li>{personality.red_line}</li>
            </ul>
          </section>
        ) : null}
      </div>

      <div className="grid gap-px bg-current/20 md:grid-cols-2">
        <section className="bg-[var(--paper)] px-5 py-5 md:px-8">
          <div className="flex items-baseline justify-between">
            <h2 className="font-mono text-xs uppercase tracking-[0.18em] opacity-60">Deliverables</h2>
            {rerollSlot && brief.rerolls_remaining > 0 ? (
              <button
                onClick={() => rerollSlot("deliverables")}
                disabled={Boolean(rerolling)}
                className="font-mono text-[11px] underline underline-offset-4 opacity-60 hover:opacity-100"
              >
                {rerolling === "deliverables" ? "rerolling…" : "reroll"}
              </button>
            ) : null}
          </div>
          <ol className="mt-3 space-y-3">
            {brief.deliverables?.map((item, index) => (
              <li key={item.id} className="flex gap-3">
                <span className="font-mono text-xs tabular opacity-50">{String(index + 1).padStart(2, "0")}</span>
                <span>
                  <span className="block font-display font-semibold leading-tight">{item.label}</span>
                  {item.detail ? <span className="font-mono text-xs opacity-70">{item.detail}</span> : null}
                </span>
              </li>
            ))}
          </ol>
        </section>

        <section className="bg-[var(--paper)] px-5 py-5 md:px-8">
          <div className="flex items-baseline justify-between">
            <h2 className="font-mono text-xs uppercase tracking-[0.18em] opacity-60">Constraints</h2>
            {rerollSlot && brief.rerolls_remaining > 0 ? (
              <button
                onClick={() => rerollSlot("constraint")}
                disabled={Boolean(rerolling)}
                className="font-mono text-[11px] underline underline-offset-4 opacity-60 hover:opacity-100"
              >
                {rerolling === "constraint" ? "rerolling…" : "swap one"}
              </button>
            ) : null}
          </div>
          <ul className="mt-3 space-y-2">
            <AnimatePresence initial={false}>
              {brief.constraints?.map((constraint) => (
                <motion.li
                  key={constraint.id}
                  layout
                  initial={{ opacity: 0, x: -18 }}
                  animate={{ opacity: 1, x: 0 }}
                  exit={{ opacity: 0, x: 18 }}
                  transition={{ type: "spring", stiffness: 320, damping: 28 }}
                  className={`border-l-4 py-1 pl-3 font-display leading-snug ${
                    constraint.added_by_harder ? "border-clay" : "border-signal"
                  }`}
                >
                  {constraint.text}
                  {constraint.added_by_harder ? (
                    <span className="ml-2 font-mono text-[10px] uppercase tracking-widest text-clay">escalation</span>
                  ) : null}
                </motion.li>
              ))}
            </AnimatePresence>
          </ul>
        </section>
      </div>

      {!compact ? (
        <footer className="border-t-2 border-current px-5 py-4 md:px-8">
          <Meta>{brief.headline}</Meta>
        </footer>
      ) : null}
    </article>
  );
}
