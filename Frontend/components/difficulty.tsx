"use client";

import { motion } from "framer-motion";

export function DifficultyMeter({ value, steps = 0 }: { value: number; steps?: number }) {
  const cells = Array.from({ length: 10 }, (_, i) => i < value);
  return (
    <div className="flex items-center gap-3">
      <div className="flex gap-1" aria-hidden>
        {cells.map((filled, i) => (
          <motion.span
            key={i}
            initial={false}
            animate={{
              backgroundColor: filled ? (i >= 7 ? "#D33A20" : "#2B2BE8") : "transparent",
              scaleY: filled ? 1 : 0.45,
            }}
            transition={{ duration: 0.25, delay: filled ? i * 0.02 : 0 }}
            className="h-5 w-2 border border-current/40"
          />
        ))}
      </div>
      <span className="font-mono text-xs tabular">
        difficulty {value}/10{steps ? ` · ${steps} escalation${steps > 1 ? "s" : ""}` : ""}
      </span>
    </div>
  );
}
