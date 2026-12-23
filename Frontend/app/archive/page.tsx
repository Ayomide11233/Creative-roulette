"use client";

import { AnimatePresence, motion } from "framer-motion";
import { useEffect, useMemo, useState } from "react";

import { EmptyState } from "../../components/empty-state";
import { ProjectTile } from "../../components/project-tile";
import { SiteHeader } from "../../components/site-header";
import { Meta, Notice, Spinner } from "../../components/ui";
import { api, ApiError } from "../../lib/api";
import { useRequireAuth } from "../../lib/auth";
import type { Project, ReviewSummary } from "../../lib/types";

type Filters = { status: string; project: string; industry: string; location: string; publicOnly: boolean };

const EMPTY: Filters = { status: "", project: "", industry: "", location: "", publicOnly: false };

export default function PortfolioPage() {
  const { loading: authLoading } = useRequireAuth("/archive");
  const [projects, setProjects] = useState<Project[] | null>(null);
  const [filters, setFilters] = useState<Filters>(EMPTY);
  const [error, setError] = useState("");
  const [reviews, setReviews] = useState<Record<string, ReviewSummary>>({});

  useEffect(() => {
    api<Project[]>("/projects")
      .then(setProjects)
      .catch((err) => setError(err instanceof ApiError ? err.message : "Couldn't open the portfolio."));
  }, []);

  useEffect(() => {
    api<ReviewSummary[]>("/evaluations/summary")
      .then((rows) => setReviews(Object.fromEntries(rows.map((r) => [r.project_id, r]))))
      .catch(() => null); // badges are optional; the archive works without them
  }, []);

  const options = useMemo(() => {
    const build = (slot: string) => {
      const map = new Map<string, string>();
      (projects ?? []).forEach((p) => {
        const component = p.brief?.components[slot];
        if (component) map.set(component.slug, component.label);
      });
      return [...map.entries()];
    };
    return { project: build("project"), industry: build("industry"), location: build("location") };
  }, [projects]);

  const visible = useMemo(() => {
    return (projects ?? []).filter((p) => {
      const comps = p.brief?.components ?? {};
      if (filters.status && p.status !== filters.status) return false;
      if (filters.project && comps.project?.slug !== filters.project) return false;
      if (filters.industry && comps.industry?.slug !== filters.industry) return false;
      if (filters.location && comps.location?.slug !== filters.location) return false;
      if (filters.publicOnly && !p.is_public) return false;
      return true;
    });
  }, [projects, filters]);

  if (authLoading || (!projects && !error)) {
    return (
      <div className="min-h-dvh">
        <SiteHeader />
        <div className="px-4 py-24 md:px-8">
          <Spinner label="Opening the portfolio" />
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-dvh">
      <SiteHeader />
      <main className="mx-auto max-w-[1400px] px-4 pb-24 pt-10 md:px-8">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <h1 className="font-display text-huge font-black uppercase">Portfolio</h1>
          <Meta>
            {visible.length} of {projects?.length ?? 0} — private unless you publish it
          </Meta>
        </div>

        <Notice>{error}</Notice>

        {projects && projects.length > 0 ? (
          <div className="mt-8 flex flex-wrap gap-3 border-y-2 hairline py-4 font-mono text-xs">
            <select
              value={filters.status}
              onChange={(e) => setFilters((f) => ({ ...f, status: e.target.value }))}
              className="border-2 border-current bg-transparent px-2 py-2"
              aria-label="Filter by outcome"
            >
              <option value="">All outcomes</option>
              <option value="completed">Completed</option>
              <option value="expired">Out of time</option>
              <option value="abandoned">Abandoned</option>
            </select>
            {(["project", "industry", "location"] as const).map((key) => (
              <select
                key={key}
                value={filters[key]}
                onChange={(e) => setFilters((f) => ({ ...f, [key]: e.target.value }))}
                className="border-2 border-current bg-transparent px-2 py-2"
                aria-label={`Filter by ${key}`}
              >
                <option value="">All {key === "project" ? "project types" : `${key}s`}</option>
                {options[key].map(([slug, label]) => (
                  <option key={slug} value={slug}>
                    {label}
                  </option>
                ))}
              </select>
            ))}
            <label className="flex items-center gap-2 border-2 border-current px-3 py-2">
              <input
                type="checkbox"
                checked={filters.publicOnly}
                onChange={(e) => setFilters((f) => ({ ...f, publicOnly: e.target.checked }))}
                className="accent-[#2B2BE8]"
              />
              Public only
            </label>
            <button onClick={() => setFilters(EMPTY)} className="px-2 py-2 underline underline-offset-4 opacity-60">
              Clear
            </button>
          </div>
        ) : null}

        {projects && projects.length === 0 ? (
          <div className="mt-10">
            <EmptyState
              title="Nothing in here yet"
              body="Every challenge you finish or abandon lands here, with its brief attached. Spin once and the portfolio starts building itself."
              action={{ href: "/spin", label: "Spin the roulette" }}
            />
          </div>
        ) : visible.length === 0 ? (
          <div className="mt-10">
            <EmptyState title="No matches" body="Nothing in the portfolio fits those filters. Loosen one." />
          </div>
        ) : (
          <motion.div layout className="mt-8 grid grid-cols-2 gap-5 md:grid-cols-3 xl:grid-cols-4">
            <AnimatePresence mode="popLayout">
              {visible.map((project) => (
                <ProjectTile key={project.id} project={project} href={`/archive/${project.id}`} review={reviews[project.id]} />
              ))}
            </AnimatePresence>
          </motion.div>
        )}
      </main>
    </div>
  );
}
