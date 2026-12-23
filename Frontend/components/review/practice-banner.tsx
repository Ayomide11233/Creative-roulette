"use client";

import { Meta } from "../../components/ui";
import type { PracticeSuggestion } from "../../lib/types";

function pinned(practice: PracticeSuggestion): string {
  const pins = Object.entries(practice.locked).map(
    ([slot, slug]) => `${slot.replace(/_/g, " ")}: ${slug.replace(/-/g, " ")}`,
  );
  if (practice.mode === "no_mercy") return "No mercy mode: extra constraints from the start.";
  return pins.length ? `Pinned for you: ${pins.join(" · ")}.` : "";
}

export function PracticeBanner({
  practice,
  onClear,
}: {
  practice: PracticeSuggestion | null;
  onClear: () => void;
}) {
  if (!practice) return null;
  return (
    <div className="mt-6 border-2 border-signal px-4 py-4">
      <Meta>practice round · {practice.label}</Meta>
      <p className="mt-1 max-w-[62ch] font-display text-lg leading-snug">{practice.why}</p>
      <p className="mt-2 font-mono text-xs opacity-70">{pinned(practice)} Everything else is still the machine&apos;s call.</p>
      <button onClick={onClear} className="mt-3 font-mono text-xs underline underline-offset-4 opacity-70 hover:opacity-100">
        Clear this and spin freely
      </button>
    </div>
  );
}
