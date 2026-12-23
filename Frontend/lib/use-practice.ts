"use client";

import { useEffect, useRef, useState } from "react";

import { api } from "../lib/api";
import type { PracticeSuggestion } from "../lib/types";

/**
 * Reads ?practice=<criterion> from the address bar, asks the API for the matching
 * practice round, and hands it to `apply` once so the page can set its own mode,
 * size and pins. Does nothing when the parameter is absent.
 */
export function usePracticeFromUrl(apply: (s: PracticeSuggestion) => void) {
  const [practice, setPractice] = useState<PracticeSuggestion | null>(null);
  const applyRef = useRef(apply);
  applyRef.current = apply;

  useEffect(() => {
    const criterion = new URLSearchParams(window.location.search).get("practice");
    if (!criterion) return;
    let cancelled = false;
    api<PracticeSuggestion>(`/stats/practice?criterion=${encodeURIComponent(criterion)}`)
      .then((s) => {
        if (cancelled) return;
        setPractice(s);
        applyRef.current(s);
      })
      .catch(() => null); // a stale link just opens the normal machine
    return () => {
      cancelled = true;
    };
  }, []);

  const clear = () => {
    setPractice(null);
    window.history.replaceState(null, "", window.location.pathname);
  };

  return { practice, clear };
}
