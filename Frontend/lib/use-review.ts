"use client";

import { useCallback, useEffect, useState } from "react";

import { api, ApiError } from "../lib/api";
import type { Evaluation, EvaluationSummary, ReviewStatus } from "./types";

const POLL_MS = 2500;
const ACTIVE = ["queued", "running"];

function message(err: unknown, fallback: string): string {
  return err instanceof ApiError ? err.message : fallback;
}

/**
 * Loads a project's reviews, follows the selected one, and polls while it is
 * queued or running. Polling stops by itself when the review finishes or the
 * component unmounts.
 */
export function useReview(projectId: string, enabled: boolean) {
  const [availability, setAvailability] = useState<ReviewStatus | null>(null);
  const [history, setHistory] = useState<EvaluationSummary[] | null>(null);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [detail, setDetail] = useState<Evaluation | null>(null);
  const [starting, setStarting] = useState(false);
  const [error, setError] = useState("");

  const loadHistory = useCallback(async (): Promise<EvaluationSummary[]> => {
    const rows = await api<EvaluationSummary[]>(`/projects/${projectId}/evaluations`);
    setHistory(rows);
    return rows;
  }, [projectId]);

  useEffect(() => {
    if (!enabled) return;
    let cancelled = false;
    api<ReviewStatus>("/review/status")
      .then((s) => !cancelled && setAvailability(s))
      .catch(() => null);
    loadHistory()
      .then((rows) => {
        if (cancelled) return;
        const current = rows.find((r) => r.is_current) ?? rows[0];
        if (current) setSelectedId(current.id);
      })
      .catch((err) => !cancelled && setError(message(err, "Couldn't load the reviews.")));
    return () => {
      cancelled = true;
    };
  }, [enabled, loadHistory]);

  useEffect(() => {
    if (!selectedId) {
      setDetail(null);
      return;
    }
    let cancelled = false;
    let timer: number | undefined;

    const tick = async () => {
      try {
        const ev = await api<Evaluation>(`/evaluations/${selectedId}`);
        if (cancelled) return;
        setDetail(ev);
        setError("");
        if (ACTIVE.includes(ev.status)) {
          timer = window.setTimeout(tick, POLL_MS);
        } else {
          loadHistory().catch(() => null);
        }
      } catch (err) {
        if (cancelled) return;
        if (err instanceof ApiError && err.status === 0) {
          timer = window.setTimeout(tick, POLL_MS * 2); // brief network blip: keep trying
        } else {
          setError(message(err, "Couldn't read this review."));
        }
      }
    };
    tick();

    return () => {
      cancelled = true;
      if (timer) window.clearTimeout(timer);
    };
  }, [selectedId, loadHistory]);

  const start = useCallback(async () => {
    setStarting(true);
    setError("");
    try {
      const ev = await api<EvaluationSummary>(`/projects/${projectId}/evaluations`, { method: "POST" });
      setSelectedId(ev.id);
      await loadHistory();
    } catch (err) {
      setError(message(err, "Couldn't start the review."));
    } finally {
      setStarting(false);
    }
  }, [projectId, loadHistory]);

  const activeDetail = detail && detail.id === selectedId ? detail : null;

  return {
    availability,
    history,
    selectedId,
    select: setSelectedId,
    detail: activeDetail,
    start,
    starting,
    error,
  };
}
