"use client";

import { motion, useReducedMotion } from "framer-motion";
import { useEffect, useState } from "react";

import { SiteHeader } from "../components/site-header";
import { LinkButton, Meta } from "../components/ui";
import { api } from "../lib/api";
import { useAuth } from "../lib/auth";
import type { Stats, Taxonomy } from "../lib/types";

const LOOP = [
  { step: "Spin", body: "Nine reels, one coherent problem. Client, city, audience, mood, constraints." },
  { step: "Accept", body: "Three rerolls. Escalate the difficulty if it looks too comfortable." },
  { step: "Make it", body: "The clock is strict. Work in whatever tool you already love." },
  { step: "Reflect", body: "Submit the work, say what broke, keep the case study." },
];

export default function LandingPage() {
  const { user } = useAuth();
  const reduce = useReducedMotion();
  const [taxonomy, setTaxonomy] = useState<Taxonomy | null>(null);
  const [stats, setStats] = useState<Stats | null>(null);

  useEffect(() => {
    api<Taxonomy>("/taxonomy", { auth: false }).then(setTaxonomy).catch(() => null);
  }, []);

  useEffect(() => {
    if (!user) return;
    api<Stats>("/stats/overview").then(setStats).catch(() => null);
  }, [user]);

  const ticker = taxonomy
    ? [
        ...(taxonomy.kinds.location ?? []),
        ...(taxonomy.kinds.client_type ?? []),
        ...(taxonomy.kinds.project ?? []),
        ...(taxonomy.kinds.mood ?? []),
      ].map((t) => t.label)
    : [];

  return (
    <div className="machine min-h-dvh">
      <SiteHeader tone="machine" />

      <main className="mx-auto max-w-[1400px] px-4 pb-24 md:px-8">
        <section className="grid gap-10 pt-12 md:grid-cols-[1.35fr_0.65fr] md:pt-20">
          <div>
            <motion.h1
              initial={reduce ? false : { opacity: 0, y: 24 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.7, ease: [0.16, 1, 0.3, 1] }}
              className="font-display text-mega font-black uppercase"
            >
              Creative
              <br />
              <span className="text-signal">Roulette</span>
            </motion.h1>

            <motion.p
              initial={reduce ? false : { opacity: 0 }}
              animate={{ opacity: 1 }}
              transition={{ delay: 0.35, duration: 0.6 }}
              className="mt-8 max-w-[34ch] font-display text-2xl leading-[1.1] md:text-4xl"
            >
              You don&apos;t choose the brief.
              <br />
              The brief chooses you.
            </motion.p>

            <motion.div
              initial={reduce ? false : { opacity: 0, y: 16 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ delay: 0.5, duration: 0.5 }}
              className="mt-10 flex flex-wrap items-center gap-4"
            >
              <LinkButton
                href={user ? "/spin" : "/login?next=/spin"}
                size="lg"
                className="bg-signal text-chalk hover:bg-[var(--ink)] hover:text-[var(--paper)]"
              >
                Spin the roulette
              </LinkButton>
              <Meta>
                {taxonomy
                  ? `${taxonomy.counts.client_type ?? 0} clients · ${taxonomy.counts.location ?? 0} cities · ${taxonomy.counts.constraint ?? 0} constraints`
                  : "loading the machine…"}
              </Meta>
            </motion.div>
          </div>

          <aside className="self-end border-2 hairline">
            <h2 className="border-b-2 hairline px-4 py-3 font-mono text-xs uppercase tracking-[0.2em]">
              {user ? "Your practice" : "The principle"}
            </h2>
            {user && stats ? (
              <dl className="divide-y divide-[var(--rule)]">
                {[
                  ["Projects completed", stats.projects_completed],
                  ["Challenges taken", stats.challenges_started],
                  ["Current streak", `${stats.current_streak} d`],
                ].map(([label, value]) => (
                  <div key={String(label)} className="flex items-baseline justify-between px-4 py-4">
                    <dt className="font-mono text-xs opacity-70">{label}</dt>
                    <dd className="font-display text-3xl font-black tabular">{value}</dd>
                  </div>
                ))}
              </dl>
            ) : (
              <p className="px-4 py-6 font-display text-xl leading-snug">
                The machine creates the problem. The human creates the solution. No AI does your thinking, and no
                committee softens the constraint.
              </p>
            )}
          </aside>
        </section>

        {ticker.length ? (
          <div className="mt-16 overflow-hidden border-y-2 hairline py-3">
            <div className="flex w-max animate-marquee gap-8 whitespace-nowrap font-mono text-sm opacity-70">
              {[...ticker, ...ticker].map((label, i) => (
                <span key={`${label}-${i}`}>{label}</span>
              ))}
            </div>
          </div>
        ) : null}

        <section className="mt-16 grid gap-px bg-[var(--rule)] md:grid-cols-4">
          {LOOP.map((item, index) => (
            <div key={item.step} className="bg-[var(--paper)] px-5 py-8">
              <span className="font-mono text-xs opacity-50">{String(index + 1).padStart(2, "0")}</span>
              <h3 className="mt-3 font-display text-2xl font-black">{item.step}</h3>
              <p className="mt-2 max-w-[32ch] font-display leading-snug opacity-75">{item.body}</p>
            </div>
          ))}
        </section>

        <section className="mt-20 max-w-[52ch]">
          <p className="font-display text-2xl leading-tight md:text-3xl">
            Built for design students who keep redesigning the same coffee brand, and for professionals whose last
            unbriefed idea was in art school.
          </p>
        </section>
      </main>

      <footer className="border-t-2 hairline px-4 py-6 md:px-8">
        <Meta>Creative Roulette — deliberate practice for designers</Meta>
      </footer>
    </div>
  );
}
