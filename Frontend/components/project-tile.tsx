"use client";

import { motion } from "framer-motion";
import Link from "next/link";

import { duration, fmtRating, shortDate } from "../lib/format";
import type { Project, ReviewSummary } from "../lib/types";

export function ProjectTile({
  project,
  href,
  review,
}: {
  project: Project;
  href: string;
  review?: ReviewSummary;
}) {
  const image = project.submissions.find((s) => s.content_type.startsWith("image/"));
  const brief = project.brief;

  return (
    <motion.article layout initial={{ opacity: 0, y: 14 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.28 }}>
      <Link href={href} className="group block border-2 border-current">
        <div className="relative aspect-[4/5] overflow-hidden border-b-2 border-current bg-current/5">
          {image ? (
            // eslint-disable-next-line @next/next/no-img-element
            <img
              src={image.url}
              alt={project.title}
              className="h-full w-full object-cover transition-transform duration-500 group-hover:scale-[1.03]"
              loading="lazy"
            />
          ) : (
            <div className="flex h-full items-center justify-center p-6 text-center font-mono text-xs opacity-60">
              {project.status === "abandoned" ? "abandoned" : "PDF submission"}
            </div>
          )}
          {project.status !== "completed" ? (
            <span className="absolute left-0 top-0 bg-clay px-2 py-1 font-mono text-[10px] uppercase tracking-widest text-chalk">
              {project.status}
            </span>
          ) : null}
          {review && (review.status === "complete" || review.status === "queued" || review.status === "running") ? (
            <span
              className="absolute bottom-0 left-0 bg-ink px-2 py-1 font-mono text-[10px] uppercase tracking-widest text-chalk"
              title="AI review"
            >
              {review.status === "complete" ? `review ${fmtRating(review.overall_score)}/5` : "reviewing…"}
            </span>
          ) : null}
          {project.is_public ? (
            <span className="absolute right-0 top-0 bg-signal px-2 py-1 font-mono text-[10px] uppercase tracking-widest text-chalk">
              public
            </span>
          ) : null}
        </div>
        <div className="px-4 py-3">
          <h3 className="font-display text-lg font-bold leading-tight">{project.title}</h3>
          <p className="mt-1 font-mono text-[11px] leading-relaxed opacity-60">
            {brief?.components.project?.label} · {brief?.components.location?.label} ·{" "}
            {project.minutes_spent ? duration(project.minutes_spent) : "—"} · {shortDate(project.created_at)}
          </p>
        </div>
      </Link>
    </motion.article>
  );
}
