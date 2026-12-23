"use client";

import { motion } from "framer-motion";
import { useEffect, useState } from "react";

import { LinkButton, Meta, Notice, Spinner } from "../../components/ui";
import { api, ApiError } from "../../lib/api";
import { fmtRating, toRating } from "../../lib/format";
import type { ReviewStats } from "../../lib/types";

function Change({ value }: { value: number | null }) {
  if (value === null) return null;
  if (Math.abs(value) < 2) return <span className="font-mono text-[11px] opacity-60">steady</span>;
  const up = value > 0;
  return (
    <span className={`font-mono text-[11px] ${up ? "text-signal" : "text-clay"}`}>
      {up ? "▲ up" : "▼ down"} lately
    </span>
  );
}

export function ReviewTrends() {
  const [stats, setStats] = useState<ReviewStats | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api<ReviewStats>("/stats/reviews")
      .then(setStats)
      .catch((err) => setError(err instanceof ApiError ? err.message : "Couldn't load your review trends."));
  }, []);

  if (!stats && !error) return <Spinner label="Reading your reviews" />;
  if (error) return <Notice>{error}</Notice>;
  if (!stats) return null;

  if (stats.reviewed === 0) {
    return (
      <section className="border-2 border-dashed border-current/40 px-5 py-6">
        <h2 className="font-display text-2xl font-black">Your reviews</h2>
        <p className="mt-2 max-w-[56ch] font-display leading-snug opacity-75">
          Nothing reviewed yet. Open a finished project in the archive and choose &ldquo;Get the review&rdquo;. After a
          couple, this page shows where you&apos;re strong, where you&apos;re slipping, and a practice round for it.
        </p>
      </section>
    );
  }

  const trendLabel = stats.trend.map((t) => `${fmtRating(t.overall)} of 5`).join(", ");

  return (
    <section className="space-y-8 border-2 border-current px-5 py-6 md:px-8">
      <header className="flex flex-wrap items-baseline justify-between gap-3">
        <h2 className="font-display text-2xl font-black">Your reviews</h2>
        <Meta>AI second opinions · private to you</Meta>
      </header>

      <dl className="grid grid-cols-3 gap-px border-2 border-current bg-current/20">
        {[
          ["Reviewed", String(stats.reviewed)],
          ["Average", stats.average_overall !== null ? `${fmtRating(stats.average_overall)}/5` : "—"],
          ["Best", stats.best ? `${fmtRating(stats.best.overall)}/5` : "—"],
        ].map(([label, value]) => (
          <div key={label} className="bg-paper px-4 py-4">
            <dt className="font-mono text-xs opacity-60">{label}</dt>
            <dd className="mt-1 font-display text-3xl font-black tabular">{value}</dd>
          </div>
        ))}
      </dl>

      {stats.trend.length >= 2 ? (
        <div>
          <h3 className="font-mono text-xs uppercase tracking-[0.18em] opacity-60">Overall score, oldest to newest</h3>
          <div
            role="img"
            aria-label={`Overall review scores over time: ${trendLabel}`}
            className="mt-3 flex h-24 items-end gap-1 border-b-2 border-current"
          >
            {stats.trend.map((point, i) => (
              <motion.div
                key={i}
                initial={{ scaleY: 0 }}
                animate={{ scaleY: 1 }}
                transition={{ delay: i * 0.03, duration: 0.4, ease: [0.16, 1, 0.3, 1] }}
                style={{ height: `${Math.max(4, point.overall)}%`, transformOrigin: "bottom" }}
                title={`${point.title ?? "Project"}: ${fmtRating(point.overall)}/5`}
                className={`flex-1 ${(toRating(point.overall) ?? 1) < 3 ? "bg-clay" : "bg-signal"}`}
              />
            ))}
          </div>
        </div>
      ) : null}

      <div>
        <h3 className="font-mono text-xs uppercase tracking-[0.18em] opacity-60">By criterion</h3>
        <ul className="mt-4 space-y-4">
          {stats.criteria.map((c) => (
            <li key={c.criterion}>
              <div className="flex flex-wrap items-baseline justify-between gap-x-4">
                <span className="font-display font-bold">{c.label}</span>
                <span className="flex items-baseline gap-3">
                  <Change value={c.change} />
                  <span className="font-display text-xl font-black tabular">{fmtRating(c.average)}/5</span>
                </span>
              </div>
              <div className="mt-1 h-2 border border-current/40">
                <motion.div
                  initial={{ scaleX: 0 }}
                  animate={{ scaleX: c.average / 100 }}
                  transition={{ duration: 0.5, ease: [0.16, 1, 0.3, 1] }}
                  style={{ transformOrigin: "left" }}
                  className={`h-full ${(toRating(c.average) ?? 0) < 3 ? "bg-clay" : "bg-signal"}`}
                />
              </div>
              <p className="mt-1 font-mono text-[11px] opacity-60">
                {c.count} review{c.count === 1 ? "" : "s"}
                {c.low_confidence ? " · the reviewer was often unsure about this one" : ""}
              </p>
            </li>
          ))}
        </ul>
      </div>

      {stats.notes.length ? (
        <div className="space-y-3">
          {stats.notes.map((note) => (
            <p key={note} className="max-w-[62ch] border-l-4 border-signal py-0.5 pl-4 font-display text-lg leading-snug">
              {note}
            </p>
          ))}
        </div>
      ) : null}

      {stats.practice ? (
        <div className="border-2 border-signal px-5 py-5">
          <Meta>practise your weakest area</Meta>
          <h3 className="mt-1 font-display text-2xl font-black">{stats.practice.label}</h3>
          <p className="mt-2 max-w-[60ch] font-display leading-snug">{stats.practice.why}</p>
          <div className="mt-4">
            <LinkButton href={`/spin?practice=${stats.practice.criterion}`}>Start a practice round</LinkButton>
          </div>
        </div>
      ) : stats.reviewed < 2 ? (
        <p className="font-mono text-xs opacity-60">
          Get at least two reviews and this page will name the area to practise next.
        </p>
      ) : null}
    </section>
  );
}
