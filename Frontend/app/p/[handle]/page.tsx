"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";

import { ProjectTile } from "../../../components/project-tile";
import { SiteHeader } from "../../../components/site-header";
import { EmptyState } from "../../../components/empty-state";
import { Meta, Notice, Spinner } from "../../../components/ui";
import { api, ApiError } from "../../../lib/api";
import type { Project } from "../../../lib/types";

type Portfolio = { handle: string; display_name: string; projects: Project[] };

export default function PortfolioPage() {
  const { handle } = useParams<{ handle: string }>();
  const [data, setData] = useState<Portfolio | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api<Portfolio>(`/portfolio/${handle}`, { auth: false })
      .then(setData)
      .catch((err) => setError(err instanceof ApiError ? err.message : "No portfolio here."));
  }, [handle]);

  if (!data && !error) {
    return (
      <div className="min-h-dvh">
        <SiteHeader />
        <div className="px-4 py-24 md:px-8">
          <Spinner label="Loading the portfolio" />
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-dvh">
      <SiteHeader />
      <main className="mx-auto max-w-[1400px] px-4 pb-24 pt-12 md:px-8">
        {data ? (
          <>
            <h1 className="font-display text-mega font-black uppercase">{data.display_name}</h1>
            <Meta>
              @{data.handle} — work made under briefs this designer didn&apos;t choose
            </Meta>
            {data.projects.length === 0 ? (
              <div className="mt-10">
                <EmptyState title="Nothing published yet" body="This designer hasn't made any case study public." />
              </div>
            ) : (
              <div className="mt-10 grid grid-cols-2 gap-5 md:grid-cols-3 xl:grid-cols-4">
                {data.projects.map((project) => (
                  <ProjectTile
                    key={project.id}
                    project={project}
                    href={`/p/${data.handle}/${project.public_slug ?? project.slug}`}
                  />
                ))}
              </div>
            )}
            <p className="mt-16 font-mono text-xs opacity-60">
              Made with{" "}
              <Link href="/" className="underline underline-offset-4">
                Creative Roulette
              </Link>
            </p>
          </>
        ) : (
          <Notice>{error}</Notice>
        )}
      </main>
    </div>
  );
}
