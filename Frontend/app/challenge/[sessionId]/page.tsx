"use client";

import { motion } from "framer-motion";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";

import { BriefCard } from "../../../components/brief-card";
import { ClientIntercom } from "../../../components/client-intercom";
import { SiteHeader } from "../../../components/site-header";
import { Timer } from "../../../components/timer";
import { Button, LinkButton, Meta, Notice, Spinner } from "../../../components/ui";
import { api, ApiError } from "../../../lib/api";
import { useRequireAuth } from "../../../lib/auth";
import type { Brief, Session } from "../../../lib/types";

type Payload = { session: Session; brief: Brief };

export default function ChallengePage() {
  const { sessionId } = useParams<{ sessionId: string }>();
  const { loading: authLoading } = useRequireAuth();
  const router = useRouter();

  const [data, setData] = useState<Payload | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState<string[]>([]);
  const [confirmAbandon, setConfirmAbandon] = useState(false);

  const load = useCallback(async () => {
    try {
      setData(await api<Payload>(`/challenges/${sessionId}`));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Couldn't load this challenge.");
    }
  }, [sessionId]);

  useEffect(() => {
    load();
  }, [load]);

  // Checklist is a working aid, not a record; it stays on the device.
  useEffect(() => {
    const stored = window.localStorage.getItem(`cbr.checklist.${sessionId}`);
    if (stored) setDone(JSON.parse(stored));
  }, [sessionId]);

  useEffect(() => {
    window.localStorage.setItem(`cbr.checklist.${sessionId}`, JSON.stringify(done));
  }, [done, sessionId]);

  // Re-checking with the server keeps a background tab honest.
  useEffect(() => {
    if (data?.session.status !== "running") return;
    const id = window.setInterval(load, 60000);
    return () => window.clearInterval(id);
  }, [data?.session.status, load]);

  async function act(action: "pause" | "resume" | "finish") {
    setBusy(true);
    setError("");
    try {
      const session = await api<Session>(`/challenges/${sessionId}/${action}`, { method: "POST" });
      setData((current) => (current ? { ...current, session } : current));
      if (action === "finish") router.push(`/challenge/${sessionId}/submit`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "That didn't work.");
    } finally {
      setBusy(false);
    }
  }

  async function abandon() {
    setBusy(true);
    setError("");
    try {
      const form = new FormData();
      form.set("session_id", String(sessionId));
      await api("/projects/abandon", { method: "POST", form });
      router.push("/archive");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Couldn't record that.");
      setBusy(false);
    }
  }

  if (authLoading || (!data && !error)) {
    return (
      <div className="machine min-h-dvh">
        <SiteHeader tone="machine" />
        <div className="px-4 py-24 md:px-8">
          <Spinner label="Reading the clock" />
        </div>
      </div>
    );
  }

  if (!data) {
    return (
      <div className="min-h-dvh">
        <SiteHeader />
        <main className="mx-auto max-w-[900px] px-4 py-24 md:px-8">
          <Notice>{error}</Notice>
          <div className="mt-6">
            <LinkButton href="/spin">Back to the machine</LinkButton>
          </div>
        </main>
      </div>
    );
  }

  const { session, brief } = data;
  const over = session.status !== "running" && session.status !== "paused";
  const outOfTime = session.status === "expired" && session.end_reason === "time_expired";

  return (
    <div className="machine min-h-dvh">
      <SiteHeader tone="machine" />
      <main className="mx-auto max-w-[1400px] px-4 pb-28 pt-6 md:px-8">
        <div className="grid gap-8 lg:grid-cols-[1fr_380px]">
          <div className="order-2 lg:order-1">
            <BriefCard brief={brief} compact />
            <div className="mt-6">
              <ClientIntercom briefId={brief.id} clientName={brief.client_name ?? "the client"} />
            </div>
          </div>

          <div className="order-1 space-y-6 lg:sticky lg:top-24 lg:order-2 lg:self-start">
            <Timer session={session} totalMinutes={brief.time_limit_minutes} onExpire={load} />

            {over ? (
              <motion.div
                initial={{ opacity: 0, y: 10 }}
                animate={{ opacity: 1, y: 0 }}
                className="border-2 border-clay px-4 py-5"
              >
                <h2 className="font-display text-2xl font-black text-clay">
                  {outOfTime ? "Time is up" : session.status === "submitted" ? "Submitted" : "Challenge closed"}
                </h2>
                <p className="mt-2 font-display leading-snug opacity-80">
                  {outOfTime
                    ? "Work on this brief stops here. Record what you got to — an unfinished piece still counts as practice."
                    : "The clock is stopped. Submit what you made."}
                </p>
                {session.status !== "submitted" ? (
                  <div className="mt-4">
                    <LinkButton href={`/challenge/${sessionId}/submit`} className="w-full">
                      Record the result
                    </LinkButton>
                  </div>
                ) : (
                  <div className="mt-4">
                    <LinkButton href="/archive" className="w-full">
                      Open the portfolio
                    </LinkButton>
                  </div>
                )}
              </motion.div>
            ) : (
              <div className="space-y-3 border-2 hairline px-4 py-4">
                <div className="flex flex-wrap gap-2">
                  {session.status === "running" ? (
                    <Button variant="outline" onClick={() => act("pause")} disabled={busy || session.pause_count >= 2}>
                      Pause
                    </Button>
                  ) : (
                    <Button onClick={() => act("resume")} disabled={busy}>
                      Resume
                    </Button>
                  )}
                  <Button variant="outline" onClick={() => act("finish")} disabled={busy}>
                    Finish early
                  </Button>
                  <Button variant="danger" onClick={() => setConfirmAbandon((v) => !v)} disabled={busy}>
                    Abandon
                  </Button>
                </div>
                <Meta>{2 - session.pause_count} pause{2 - session.pause_count === 1 ? "" : "s"} left</Meta>
                {confirmAbandon ? (
                  <div className="border-t hairline pt-3">
                    <p className="font-display leading-snug">
                      Abandoning records this in your portfolio and ends the brief. Nothing to be ashamed of — it shows up
                      in your completion rate.
                    </p>
                    <div className="mt-3 flex gap-2">
                      <Button variant="danger" size="sm" onClick={abandon} disabled={busy}>
                        Abandon the challenge
                      </Button>
                      <Button variant="ghost" size="sm" onClick={() => setConfirmAbandon(false)}>
                        Keep going
                      </Button>
                    </div>
                  </div>
                ) : null}
                <Notice>{error}</Notice>
              </div>
            )}

            <section className="border-2 hairline">
              <h2 className="border-b-2 hairline px-4 py-3 font-mono text-xs uppercase tracking-[0.18em]">
                Deliverables
              </h2>
              <ul className="divide-y divide-[var(--rule)]">
                {brief.deliverables?.map((item) => {
                  const checked = done.includes(item.id);
                  return (
                    <li key={item.id}>
                      <label className="flex cursor-pointer items-start gap-3 px-4 py-3">
                        <input
                          type="checkbox"
                          checked={checked}
                          disabled={over}
                          onChange={() =>
                            setDone((current) =>
                              checked ? current.filter((id) => id !== item.id) : [...current, item.id],
                            )
                          }
                          className="mt-1 h-4 w-4 accent-[#2B2BE8]"
                        />
                        <span className={`font-display leading-snug ${checked ? "line-through opacity-50" : ""}`}>
                          {item.label}
                        </span>
                      </label>
                    </li>
                  );
                })}
              </ul>
            </section>

            <p className="font-mono text-xs leading-relaxed opacity-60">
              Make the work in whatever tool you use. Come back with JPG, PNG or PDF.{" "}
              <Link href="/archive" className="underline underline-offset-4">
                Portfolio
              </Link>
            </p>
          </div>
        </div>
      </main>
    </div>
  );
}
