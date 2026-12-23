"use client";

import { AnimatePresence, motion } from "framer-motion";
import { useEffect, useState } from "react";

import { SettingsLink } from "./settings/settings-link";
import { Button, Notice, TextInput } from "../components/ui";
import { api, ApiError } from "../lib/api";
import type { AIStatus } from "../lib/types";

type Notice_ = { kind: string; message: string; fix_in_settings: boolean };
type Exchange = { question: string; answer: string; engine: string; notice: Notice_ | null };

/** Ask the fictional client. They answer about the business, never about your design. */
export function ClientIntercom({ briefId, clientName }: { briefId: string; clientName: string }) {
  const [question, setQuestion] = useState("");
  const [log, setLog] = useState<Exchange[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [status, setStatus] = useState<AIStatus | null>(null);

  useEffect(() => {
    // Signed in, so this reports *your* AI (your settings, else the server default).
    api<AIStatus>("/ai/status").then(setStatus).catch(() => null);
  }, []);

  async function ask(event: React.FormEvent) {
    event.preventDefault();
    if (!question.trim() || busy) return;
    setBusy(true);
    setError("");
    const asked = question.trim();
    try {
      const data = await api<{ answer: string; engine: string; notice: Notice_ | null }>(
        `/ai/briefs/${briefId}/ask-client`,
        { method: "POST", body: { question: asked } },
      );
      setLog((current) => [
        { question: asked, answer: data.answer, engine: data.engine, notice: data.notice ?? null },
        ...current,
      ]);
      setQuestion("");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "The client didn't answer. Try again.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="border-2 border-current">
      <h2 className="border-b-2 border-current px-5 py-3 font-mono text-xs uppercase tracking-[0.18em]">
        Ask {clientName}
      </h2>
      <form onSubmit={ask} className="flex flex-col gap-3 px-5 py-4 sm:flex-row">
        <TextInput
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          placeholder="Who already knows about you?"
          aria-label={`Question for ${clientName}`}
          maxLength={600}
        />
        <Button type="submit" disabled={busy || !question.trim()} className="shrink-0">
          {busy ? "Asking…" : "Ask"}
        </Button>
      </form>
      <div className="px-5 pb-4">
        <Notice>{error}</Notice>
        {status && status.engine === "rules" ? (
          <div className="mb-2 space-y-1">
            <p className="font-mono text-[11px] leading-relaxed opacity-70">
              Simple mode: {status.reason ?? "the AI isn't connected."} Answers come from the brief&apos;s rules
              instead.
            </p>
            <SettingsLink>{status.source === "server" ? "Choose your AI in Settings" : "Fix this in Settings"}</SettingsLink>
          </div>
        ) : null}
        <AnimatePresence initial={false}>
          {log.map((item, index) => (
            <motion.div
              key={`${item.question}-${index}`}
              initial={{ opacity: 0, height: 0 }}
              animate={{ opacity: 1, height: "auto" }}
              className="border-t hairline py-3"
            >
              <p className="font-mono text-xs opacity-60">{item.question}</p>
              <p className="mt-1 font-display leading-snug">{item.answer}</p>
              {item.engine === "rules" ? (
                <p className="mt-1 font-mono text-[10px] uppercase tracking-widest opacity-40">rule-based answer</p>
              ) : null}
              {item.notice ? (
                <p className="mt-1 font-mono text-[11px] leading-relaxed text-clay">
                  {item.notice.message} {item.notice.fix_in_settings ? <SettingsLink /> : null}
                </p>
              ) : null}
            </motion.div>
          ))}
        </AnimatePresence>
        {log.length === 0 ? (
          <p className="font-mono text-xs opacity-50">
            They&apos;ll talk about the business, the room and what they hate. They won&apos;t design it for you.
          </p>
        ) : null}
      </div>
    </section>
  );
}
