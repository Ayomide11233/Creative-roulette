"use client";

import { motion } from "framer-motion";

import { ReviewResult } from "../../components/review/review-result";
import { SettingsLink } from "../../components/settings/settings-link";
import { Button, Meta, Notice, Spinner } from "../../components/ui";
import { useReview } from "../../lib/use-review";
import { fmtRating, shortDate } from "../../lib/format";
import type { EvaluationSummary, Project } from "../../lib/types";

const COUNTED = ["queued", "running", "complete"];

function Progress({ progress, position }: { progress: string | null; position: number | null }) {
  return (
    <div className="space-y-3">
      <Spinner label={progress ?? (position && position > 0 ? "Waiting for its turn" : "Starting the review")} />
      {position && position > 0 ? (
        <Meta>
          {position} review{position === 1 ? "" : "s"} ahead of this one
        </Meta>
      ) : null}
      <motion.div
        className="h-1 w-full overflow-hidden bg-current/10"
        aria-hidden
      >
        <motion.span
          className="block h-full w-1/3 bg-signal"
          animate={{ x: ["-100%", "300%"] }}
          transition={{ repeat: Infinity, duration: 1.6, ease: "linear" }}
        />
      </motion.div>
      <p className="font-mono text-xs opacity-60">
        This takes a few minutes. You can leave this page; the review keeps running and will be here when you come back.
      </p>
    </div>
  );
}

function AttemptChips({
  rows,
  selectedId,
  onSelect,
}: {
  rows: EvaluationSummary[];
  selectedId: string | null;
  onSelect: (id: string) => void;
}) {
  if (rows.length < 2) return null;
  return (
    <div className="flex flex-wrap items-center gap-2">
      <Meta>reviews</Meta>
      {rows.map((row) => (
        <button
          key={row.id}
          onClick={() => onSelect(row.id)}
          aria-pressed={row.id === selectedId}
          className={`border-2 px-2 py-1 font-mono text-[11px] ${
            row.id === selectedId ? "border-signal text-signal" : "border-current/30 opacity-70"
          }`}
        >
          #{row.attempt} ·{" "}
          {row.status === "complete" ? `${fmtRating(row.overall_score)}/5` : row.status === "queued" || row.status === "running" ? "…" : row.status.replace("_", " ")}
          {row.created_at ? ` · ${shortDate(row.created_at)}` : ""}
        </button>
      ))}
    </div>
  );
}

export function ReviewPanel({ project }: { project: Project }) {
  const reviewable = project.status !== "abandoned" && project.submissions.length > 0;
  const { availability, history, selectedId, select, detail, start, starting, error } = useReview(
    project.id,
    reviewable,
  );

  if (!reviewable) return null;

  const used = (history ?? []).filter((h) => COUNTED.includes(h.status)).length;
  const max = availability?.max_runs_per_project ?? 3;
  const left = Math.max(0, max - used);
  const active = (history ?? []).some((h) => h.status === "queued" || h.status === "running");
  const canStart = Boolean(availability?.available) && left > 0 && !starting && !active;
  const hasReviews = (history ?? []).length > 0;

  const blockedReason = !availability
    ? null
    : !availability.available
      ? availability.reason
      : left === 0
        ? `This project has used its ${max} reviews. Make a new project for a fresh critique.`
        : null;

  return (
    <section className="mt-12 border-2 border-current" aria-labelledby="review-heading">
      <header className="flex flex-wrap items-baseline justify-between gap-3 border-b-2 border-current px-5 py-4 md:px-8">
        <h2 id="review-heading" className="font-display text-2xl font-black">
          Creative review
        </h2>
        <Meta>AI critique{availability ? ` · ${availability.model}` : ""}</Meta>
      </header>

      <div className="space-y-8 px-5 py-6 md:px-8">
        {history === null && !error ? <Spinner label="Checking for reviews" /> : null}

        {history !== null && !hasReviews ? (
          <div className="space-y-4">
            <p className="max-w-[60ch] font-display text-xl leading-snug">
              Get honest feedback from an AI creative director. It looks at the files you submitted, checks them against
              this brief&apos;s constraints and deliverables, and scores what applies.
            </p>
            <p className="max-w-[60ch] font-mono text-xs leading-relaxed opacity-60">
              It&apos;s a second opinion from an AI model, not a final verdict. It can misread detail, especially small
              type. It takes a few minutes. You choose which AI reviews your work in{" "}
              <a href="/settings" className="underline underline-offset-4">
                Settings
              </a>
              .
            </p>
          </div>
        ) : null}

        {history !== null ? (
          <div className="flex flex-wrap items-center gap-4">
            <Button onClick={start} disabled={!canStart}>
              {starting ? "Starting…" : hasReviews ? "Run another review" : "Get the review"}
            </Button>
            <Meta>
              {left} of {max} review{max === 1 ? "" : "s"} left for this project
            </Meta>
          </div>
        ) : null}

        {blockedReason ? (
          <div className="space-y-2">
            <Notice tone="info">{blockedReason}</Notice>
            {availability && !availability.available ? (
              <SettingsLink>{availability.fix_in_settings ? "Fix this in Settings" : "Choose your AI in Settings"}</SettingsLink>
            ) : null}
          </div>
        ) : null}
        <Notice>{error}</Notice>
        {error && /settings/i.test(error) ? <SettingsLink /> : null}

        {history && hasReviews ? (
          <AttemptChips rows={history} selectedId={selectedId} onSelect={select} />
        ) : null}

        {detail ? (
          detail.status === "queued" || detail.status === "running" ? (
            <Progress progress={detail.progress} position={detail.queue_position} />
          ) : detail.status === "complete" ? (
            <ReviewResult ev={detail} selfRating={project.reflection?.satisfaction ?? null} />
          ) : (
            <div className="border-2 border-clay px-4 py-4">
              <h3 className="font-display text-xl font-black text-clay">
                {detail.status === "not_assessable" ? "This work couldn't be reviewed" : "The review didn't finish"}
              </h3>
              <p className="mt-2 max-w-[60ch] font-display leading-snug">{detail.error}</p>
              {detail.fix_in_settings ? (
                <p className="mt-2">
                  <SettingsLink />
                </p>
              ) : null}
              <p className="mt-2 font-mono text-xs opacity-60">This attempt doesn&apos;t count against your reviews.</p>
            </div>
          )
        ) : selectedId && !error ? (
          <Spinner label="Loading the review" />
        ) : null}
      </div>
    </section>
  );
}
