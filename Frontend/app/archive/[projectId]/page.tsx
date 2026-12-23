"use client";

import { motion } from "framer-motion";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";

import { BriefCard } from "../../../components/brief-card";
import { ReviewPanel } from "../../../components/review/review-panel";
import { SiteHeader } from "../../../components/site-header";
import { Button, LinkButton, Meta, Notice, Spinner, TextInput } from "../../../components/ui";
import { api, ApiError } from "../../../lib/api";
import { useAuth, useRequireAuth } from "../../../lib/auth";
import { duration, shortDate } from "../../../lib/format";
import type { Project } from "../../../lib/types";

export default function ProjectPage() {
  const { projectId } = useParams<{ projectId: string }>();
  const { loading: authLoading } = useRequireAuth();
  const { user } = useAuth();

  const [project, setProject] = useState<Project | null>(null);
  const [headline, setHeadline] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api<Project>(`/projects/${projectId}`)
      .then((data) => {
        setProject(data);
        setHeadline(data.headline ?? "");
      })
      .catch((err) => setError(err instanceof ApiError ? err.message : "Couldn't open this project."));
  }, [projectId]);

  async function publish(next: boolean) {
    setBusy(true);
    setError("");
    try {
      setProject(
        await api<Project>(`/projects/${projectId}`, {
          method: "PATCH",
          body: { publish: next, headline: headline || null },
        }),
      );
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Couldn't change that.");
    } finally {
      setBusy(false);
    }
  }

  if (authLoading || (!project && !error)) {
    return (
      <div className="min-h-dvh">
        <SiteHeader />
        <div className="px-4 py-24 md:px-8">
          <Spinner label="Opening the case study" />
        </div>
      </div>
    );
  }

  if (!project) {
    return (
      <div className="min-h-dvh">
        <SiteHeader />
        <main className="mx-auto max-w-[900px] px-4 py-24 md:px-8">
          <Notice>{error}</Notice>
          <div className="mt-6">
            <LinkButton href="/archive">Back to the portfolio</LinkButton>
          </div>
        </main>
      </div>
    );
  }

  return (
    <div className="min-h-dvh">
      <SiteHeader />
      <main className="mx-auto max-w-[1200px] px-4 pb-24 pt-10 md:px-8">
        <Link href="/archive" className="font-mono text-xs underline underline-offset-4 opacity-60">
          Portfolio
        </Link>

        <header className="mt-4 flex flex-wrap items-end justify-between gap-6 border-b-2 border-current pb-6">
          <div>
            <h1 className="font-display text-huge font-black">{project.title}</h1>
            <p className="mt-3 max-w-[48ch] font-display text-xl leading-snug opacity-75">{project.description}</p>
          </div>
          <Meta>
            {shortDate(project.created_at)} · {project.status} ·{" "}
            {project.minutes_spent ? duration(project.minutes_spent) : "—"}
          </Meta>
        </header>

        {project.submissions.length ? (
          <section className="mt-10 grid gap-6 md:grid-cols-2">
            {project.submissions.map((file) => (
              <motion.figure
                key={file.id}
                initial={{ opacity: 0, y: 16 }}
                animate={{ opacity: 1, y: 0 }}
                className="border-2 border-current"
              >
                {file.content_type.startsWith("image/") ? (
                  // eslint-disable-next-line @next/next/no-img-element
                  <img src={file.url} alt={file.filename} className="w-full" />
                ) : (
                  <a
                    href={file.url}
                    target="_blank"
                    rel="noreferrer"
                    className="block px-5 py-10 text-center font-display text-xl underline underline-offset-4"
                  >
                    Open {file.filename}
                  </a>
                )}
              </motion.figure>
            ))}
          </section>
        ) : null}

        <section className="mt-12 grid gap-10 md:grid-cols-2">
          {[
            ["Concept", project.concept],
            ["Inspiration", project.inspiration],
            ["What was difficult", project.reflection?.difficult],
            ["What I'd change", project.reflection?.would_change],
            ["The constraint that helped", project.reflection?.constraint_that_helped],
          ]
            .filter(([, value]) => Boolean(value))
            .map(([label, value]) => (
              <div key={String(label)}>
                <h2 className="font-mono text-xs uppercase tracking-[0.18em] opacity-60">{label}</h2>
                <p className="mt-2 max-w-[52ch] whitespace-pre-line font-display text-lg leading-snug">{value}</p>
              </div>
            ))}
        </section>

        <ReviewPanel project={project} />

        {project.brief ? (
          <section className="mt-14">
            <h2 className="mb-4 font-mono text-xs uppercase tracking-[0.18em] opacity-60">The brief it came from</h2>
            <BriefCard brief={project.brief} compact />
          </section>
        ) : null}

        <section className="mt-12 border-2 border-current px-5 py-6 md:px-8">
          <h2 className="font-display text-2xl font-black">Portfolio</h2>
          <p className="mt-2 max-w-[54ch] font-display leading-snug opacity-75">
            Publishing puts this case study — brief, work, process and reflection — on your public page. Only completed
            challenges can go public.
          </p>
          <div className="mt-4 max-w-md">
            <TextInput
              value={headline}
              onChange={(e) => setHeadline(e.target.value)}
              placeholder="Optional headline for the public page"
              maxLength={240}
            />
          </div>
          <div className="mt-4 flex flex-wrap items-center gap-4">
            {project.is_public ? (
              <>
                <Button variant="outline" onClick={() => publish(false)} disabled={busy}>
                  Unpublish
                </Button>
                {user ? (
                  <Link
                    href={`/p/${user.handle}/${project.public_slug}`}
                    className="font-mono text-xs underline underline-offset-4"
                  >
                    View the public page
                  </Link>
                ) : null}
              </>
            ) : (
              <Button onClick={() => publish(true)} disabled={busy || project.status !== "completed"}>
                Publish to portfolio
              </Button>
            )}
          </div>
          <div className="mt-3">
            <Notice>{error}</Notice>
          </div>
        </section>
      </main>
    </div>
  );
}
