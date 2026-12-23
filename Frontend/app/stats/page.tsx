"use client";

import { motion } from "framer-motion";
import { useEffect, useState } from "react";
import { ReviewTrends } from "../../components/review/review-trends";
import { EmptyState } from "../../components/empty-state";
import { SiteHeader } from "../../components/site-header";
import { Meta, Notice, Spinner } from "../../components/ui";
import { api, ApiError } from "../../lib/api";
import { useRequireAuth } from "../../lib/auth";
import { duration } from "../../lib/format";
import type { Stats } from "../../lib/types";

function Distribution({ title, rows }: { title: string; rows: { label: string; count: number }[] }) {
  const max = Math.max(1, ...rows.map((r) => r.count));
  return (
    <section>
      <h2 className="font-mono text-xs uppercase tracking-[0.18em] opacity-60">{title}</h2>
      {rows.length === 0 ? (
        <p className="mt-3 font-display opacity-50">Nothing yet.</p>
      ) : (
        <ul className="mt-3 space-y-2">
          {rows.map((row) => (
            <li key={row.label} className="flex items-center gap-3">
              <span className="w-40 shrink-0 truncate font-display font-semibold">{row.label}</span>
              <motion.span
                initial={{ scaleX: 0 }}
                animate={{ scaleX: 1 }}
                transition={{ duration: 0.5, ease: [0.16, 1, 0.3, 1] }}
                style={{ width: `${(row.count / max) * 100}%`, transformOrigin: "left" }}
                className="h-3 bg-signal"
              />
              <span className="font-mono text-xs tabular opacity-60">{row.count}</span>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

export default function StatsPage() {
  const { loading: authLoading } = useRequireAuth("/stats");
  const [stats, setStats] = useState<Stats | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api<Stats>("/stats/overview")
      .then(setStats)
      .catch((err) => setError(err instanceof ApiError ? err.message : "Couldn't load your statistics."));
  }, []);

  if (authLoading || (!stats && !error)) {
    return (
      <div className="min-h-dvh">
        <SiteHeader />
        <div className="px-4 py-24 md:px-8">
          <Spinner label="Counting" />
        </div>
      </div>
    );
  }

  if (!stats) {
    return (
      <div className="min-h-dvh">
        <SiteHeader />
        <main className="mx-auto max-w-[900px] px-4 py-24 md:px-8">
          <Notice>{error}</Notice>
        </main>
      </div>
    );
  }

  const headline = [
    { label: "Completed", value: stats.projects_completed },
    { label: "Taken on", value: stats.challenges_started },
    { label: "Completion rate", value: `${Math.round(stats.completion_rate * 100)}%` },
    { label: "Average time", value: stats.average_minutes ? duration(stats.average_minutes) : "—" },
  ];

  return (
    <div className="min-h-dvh">
      <SiteHeader />
      <main className="mx-auto max-w-[1200px] px-4 pb-24 pt-10 md:px-8">
        <h1 className="font-display text-huge font-black uppercase">Your practice</h1>
        <Meta>Habits, not scores. Nothing here is public.</Meta>

        {stats.challenges_started === 0 ? (
          <div className="mt-10">
            <EmptyState
              title="No data yet"
              body="Finish a challenge or two and this page starts telling you things about your own taste that you probably won't like."
              action={{ href: "/spin", label: "Spin the roulette" }}
            />
          </div>
        ) : (
          <>
            <dl className="mt-8 grid grid-cols-2 gap-px border-2 border-current bg-current/20 md:grid-cols-4">
              {headline.map((item) => (
                <div key={item.label} className="bg-paper px-5 py-6">
                  <dt className="font-mono text-xs opacity-60">{item.label}</dt>
                  <dd className="mt-2 font-display text-4xl font-black tabular">{item.value}</dd>
                </div>
              ))}
            </dl>

            {stats.observations.length ? (
              <section className="mt-10 space-y-4">
                {stats.observations.map((note) => (
                  <motion.p
                    key={note}
                    initial={{ opacity: 0, x: -10 }}
                    animate={{ opacity: 1, x: 0 }}
                    className="max-w-[62ch] border-l-4 border-signal py-1 pl-4 font-display text-xl leading-snug"
                  >
                    {note}
                  </motion.p>
                ))}
              </section>
            ) : null}

             <div className="mt-12">
              <ReviewTrends />
            </div>

            <div className="mt-12 grid gap-10 md:grid-cols-2">
              <Distribution title="Project types" rows={stats.by_project_type} />
              <Distribution title="Industries" rows={stats.by_industry} />
              <Distribution title="Moods" rows={stats.by_mood} />
              <Distribution title="Visual languages" rows={stats.by_visual_language} />
              <Distribution title="Locations" rows={stats.by_location} />
              <section>
                <h2 className="font-mono text-xs uppercase tracking-[0.18em] opacity-60">Streak</h2>
                <p className="mt-3 font-display text-5xl font-black tabular">{stats.current_streak} days</p>
                <p className="mt-1 font-mono text-xs opacity-60">longest {stats.longest_streak} days</p>
                <p className="mt-3 max-w-[40ch] font-display leading-snug opacity-70">
                  A streak is a side effect of practising, not the reason to practise. Breaking one costs nothing here.
                </p>
              </section>
            </div>
          </>
        )}
      </main>
    </div>
  );
}
