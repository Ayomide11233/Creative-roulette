"use client";

import { motion } from "framer-motion";

import type { AITestResult } from "../../lib/types";

/** What a connection test found, in plain words. Model-specific problems show under each picker. */
export function TestResultView({ result }: { result: AITestResult | null }) {
  if (!result) return null;
  const tone = result.ok ? "border-signal" : "border-clay";
  return (
    <motion.div
      initial={{ opacity: 0, y: -4 }}
      animate={{ opacity: 1, y: 0 }}
      role="status"
      aria-live="polite"
      className={`border-l-4 ${tone} py-2 pl-3`}
    >
      {!result.reachable ? (
        <p className="font-display leading-snug text-clay">{result.error?.message ?? "We couldn't connect."}</p>
      ) : result.ok ? (
        <p className="font-display leading-snug">
          Connected. Found {result.models.length} model{result.models.length === 1 ? "" : "s"}, and both of your choices
          are ready.
        </p>
      ) : (
        <>
          <p className="font-display leading-snug">
            Connected, and found {result.models.length} model{result.models.length === 1 ? "" : "s"}. A few things need
            your attention:
          </p>
          <ul className="mt-1 list-disc pl-5 font-mono text-xs text-clay">
            {result.problems.map((p) => (
              <li key={p}>{p}</li>
            ))}
          </ul>
        </>
      )}
      {result.warnings.length ? (
        <ul className="mt-1 list-disc pl-5 font-mono text-xs opacity-70">
          {result.warnings.map((w) => (
            <li key={w}>{w}</li>
          ))}
        </ul>
      ) : null}
    </motion.div>
  );
}
