"use client";

import { motion } from "framer-motion";

import { Meta } from "../../components/ui";
import { toRating } from "../../lib/format";
import type { Evaluation, ReviewCheck } from "../../lib/types";

function bandTone(band: string | null): string {
  if (band === "not_yet" || band === "developing") return "text-clay";
  if (band === "strong" || band === "exceptional") return "text-signal";
  return "";
}

const STATUS_TONE: Record<string, string> = {
  met: "text-signal",
  present: "text-signal",
  partial: "",
  violated: "text-clay",
  missing: "text-clay",
  unclear: "opacity-60",
};

function Checks({ title, rows }: { title: string; rows: ReviewCheck[] }) {
  if (!rows.length) return null;
  return (
    <div>
      <h4 className="font-mono text-xs uppercase tracking-[0.18em] opacity-60">{title}</h4>
      <ul className="mt-3 space-y-2">
        {rows.map((row) => (
          <li key={row.id} className="font-display leading-snug">
            <span className={`mr-2 font-mono text-[11px] uppercase tracking-widest ${STATUS_TONE[row.status] ?? ""}`}>
              {row.status}
            </span>
            {row.item}
            {row.evidence ? <span className="block font-mono text-xs opacity-60">{row.evidence}</span> : null}
          </li>
        ))}
      </ul>
    </div>
  );
}

function Bullets({ title, items }: { title: string; items: string[] }) {
  if (!items.length) return null;
  return (
    <div>
      <h4 className="font-mono text-xs uppercase tracking-[0.18em] opacity-60">{title}</h4>
      <ul className="mt-3 space-y-3">
        {items.map((item, i) => (
          <li key={i} className="border-l-4 border-signal py-0.5 pl-3 font-display leading-snug">
            {item}
          </li>
        ))}
      </ul>
    </div>
  );
}

function SelfComparison({ rating, selfRating }: { rating: number; selfRating: number }) {
  const gap = selfRating - rating;
  const text =
    gap >= 1
      ? "You were noticeably more positive about this work than the review was."
      : gap <= -1
        ? "You were noticeably harder on this work than the review was."
        : "Your own view and the review are close.";
  return (
    <div className="border-2 border-current px-4 py-3">
      <Meta>you vs the review</Meta>
      <p className="mt-1 font-display text-lg leading-snug">
        You rated it {selfRating} of 5. The review gave {rating.toFixed(1)} of 5. {text}
      </p>
    </div>
  );
}

export function ReviewResult({ ev, selfRating }: { ev: Evaluation; selfRating: number | null }) {
  const applicable = ev.criteria.filter((c) => c.applicable && c.score !== null);
  const skipped = ev.criteria.filter((c) => !c.applicable);
  const labelFor = (slug: string) => ev.criteria.find((c) => c.criterion === slug)?.label ?? slug;
  const rating = ev.rating ?? toRating(ev.overall_score);

  return (
    <div className="space-y-10">
      <div className="flex flex-wrap items-end gap-x-8 gap-y-4">
        <div>
          <motion.span
            initial={{ opacity: 0, y: 12 }}
            animate={{ opacity: 1, y: 0 }}
            className={`font-display text-mega font-black tabular ${bandTone(ev.band)}`}
          >
            {rating !== null ? rating.toFixed(1) : "–"}
          </motion.span>
          <span className="font-display text-2xl font-black opacity-50">/5</span>
        </div>
        <div className="pb-2">
          <p className={`font-display text-3xl font-black ${bandTone(ev.band)}`}>{ev.band_label}</p>
          <Meta>
            confidence {ev.confidence ?? "unknown"}
            {ev.overall_score !== null ? ` · ${ev.overall_score} of 100` : ""}
            {ev.seconds ? ` · reviewed in ${Math.round(ev.seconds)}s` : ""} · {ev.model}
          </Meta>
        </div>
      </div>

      {ev.verdict ? (
        <blockquote className="max-w-[60ch] border-l-4 border-current pl-5 font-display text-xl leading-snug md:text-2xl">
          {ev.verdict}
        </blockquote>
      ) : null}

      {selfRating && rating ? <SelfComparison rating={rating} selfRating={selfRating} /> : null}

      <section>
        <h3 className="font-mono text-xs uppercase tracking-[0.18em] opacity-60">Criteria</h3>
        <ul className="mt-4 space-y-6">
          {applicable.map((c) => {
            const r = c.rating ?? toRating(c.score) ?? 0;
            return (
            <li key={c.criterion}>
              <div className="flex items-baseline justify-between gap-4">
                <span className="font-display text-lg font-bold">{c.label}</span>
                <span className="font-display text-2xl font-black tabular">
                  {r.toFixed(1)}
                  <span className="text-base opacity-50">/5</span>
                </span>
              </div>
              <div className="mt-2 grid h-3 grid-cols-5 gap-1" role="img" aria-label={`${r.toFixed(1)} of 5`}>
                {[1, 2, 3, 4, 5].map((n) => (
                  <div key={n} className="border border-current/40">
                    <motion.div
                      initial={{ scaleX: 0 }}
                      animate={{ scaleX: Math.min(1, Math.max(0, r - (n - 1))) }}
                      transition={{ delay: n * 0.06, duration: 0.3 }}
                      style={{ transformOrigin: "left" }}
                      className={`h-full ${r < 3 ? "bg-clay" : "bg-signal"}`}
                    />
                  </div>
                ))}
              </div>
              <p className="mt-2 font-mono text-[11px] opacity-60">
                {c.score} of 100 · counts for {Math.round(c.weight * 100)}% · confidence {c.confidence ?? "unknown"}
                {c.confidence === "low" ? " · the reviewer couldn't see enough to be sure" : ""}
              </p>
              {c.comment ? <p className="mt-1 max-w-[62ch] font-display leading-snug">{c.comment}</p> : null}
              {c.evidence ? (
                <details className="mt-1">
                  <summary className="cursor-pointer font-mono text-[11px] underline underline-offset-4 opacity-60">
                    what this is based on
                  </summary>
                  <p className="mt-1 max-w-[62ch] font-mono text-xs leading-relaxed opacity-80">{c.evidence}</p>
                </details>
              ) : null}
            </li>
            );
          })}
        </ul>
        {skipped.length ? (
          <p className="mt-4 font-mono text-xs opacity-60">
            Not applicable to this brief: {skipped.map((c) => c.label).join(", ")}.
          </p>
        ) : null}
      </section>

      {ev.adjustments.length ? (
        <section className="border-2 border-clay px-4 py-3">
          <h3 className="font-mono text-xs uppercase tracking-[0.18em] text-clay">Adjusted by the rules</h3>
          <ul className="mt-2 space-y-1 font-display leading-snug">
            {ev.adjustments.map((a, i) => (
              <li key={i}>
                {labelFor(a.criterion)}: {a.from} → {a.to}. {a.reason}
              </li>
            ))}
          </ul>
        </section>
      ) : null}

      <div className="grid gap-8 md:grid-cols-3">
        <Bullets title="What worked" items={ev.strengths} />
        <Bullets title="What to improve" items={ev.improvements} />
        <Bullets title="Try next" items={ev.suggestions} />
      </div>

      <div className="grid gap-8 md:grid-cols-2">
        <Checks title="Constraints" rows={ev.constraint_checks} />
        <Checks title="Deliverables" rows={ev.deliverable_checks} />
      </div>

      {ev.observations.length ? (
        <details className="border-2 hairline px-4 py-3">
          <summary className="cursor-pointer font-mono text-xs uppercase tracking-[0.18em]">
            What the reviewer saw
          </summary>
          <p className="mt-2 font-mono text-xs opacity-60">
            If any of this is wrong, the scores above are less reliable. Trust your own eyes first.
          </p>
          <ul className="mt-4 space-y-4">
            {ev.observations.map((o, i) => (
              <li key={i} className="font-display leading-snug">
                <span className="block font-bold">{o.label}</span>
                {o.summary}
                <span className="mt-1 block font-mono text-xs opacity-70">
                  {[o.kind && `kind: ${o.kind}`, o.colours && `colours: ${o.colours}`, o.typefaces && `type: ${o.typefaces}`,
                    o.visible_text && o.visible_text !== "none" && `text: ${o.visible_text}`]
                    .filter(Boolean)
                    .join(" · ")}
                </span>
              </li>
            ))}
          </ul>
        </details>
      ) : null}

      {ev.notes.length ? (
        <ul className="space-y-1 font-mono text-xs opacity-60">
          {ev.notes.map((n, i) => (
            <li key={i}>Note: {n}</li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}
