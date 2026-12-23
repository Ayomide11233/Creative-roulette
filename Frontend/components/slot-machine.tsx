"use client";

import { AnimatePresence, motion, useReducedMotion } from "framer-motion";
import { useEffect, useRef, useState } from "react";

export type Reel = { slot: string; label: string; options: string[] };

/**
 * Six reels cycle through real catalog values and stop one by one, left to
 * right. The final values arrive from the API mid-spin; the reels keep turning
 * until their own stop time so the reveal is paced, not instant.
 */
export function SlotMachine({
  reels,
  running,
  result,
  onSettled,
}: {
  reels: Reel[];
  running: boolean;
  result: Record<string, string> | null;
  onSettled?: () => void;
}) {
  const reduce = useReducedMotion();
  const [frames, setFrames] = useState<Record<string, string>>({});
  const [stopped, setStopped] = useState<Record<string, boolean>>({});
  const timers = useRef<number[]>([]);

  useEffect(() => {
    if (!running) return;
    setStopped({});
    const interval = window.setInterval(() => {
      setFrames((current) => {
        const next = { ...current };
        for (const reel of reels) {
          next[reel.slot] = reel.options[Math.floor(Math.random() * reel.options.length)] ?? "—";
        }
        return next;
      });
    }, reduce ? 260 : 70);
    return () => window.clearInterval(interval);
  }, [running, reels, reduce]);

  useEffect(() => {
    if (!running || !result) return;
    timers.current.forEach((t) => window.clearTimeout(t));
    timers.current = reels.map((reel, index) =>
      window.setTimeout(
        () => {
          setFrames((current) => ({ ...current, [reel.slot]: result[reel.slot] ?? current[reel.slot] }));
          setStopped((current) => ({ ...current, [reel.slot]: true }));
          if (index === reels.length - 1) onSettled?.();
        },
        reduce ? 120 * index : 420 + index * 260,
      ),
    );
    return () => timers.current.forEach((t) => window.clearTimeout(t));
  }, [running, result, reels, reduce, onSettled]);

  return (
    <div className="grid grid-cols-2 gap-px border-2 hairline bg-current/10 md:grid-cols-3">
      {reels.map((reel) => {
        const value = frames[reel.slot] ?? "—";
        const isStopped = stopped[reel.slot];
        return (
          <div
            key={reel.slot}
            className={`relative flex min-h-[104px] flex-col justify-between overflow-hidden px-4 py-3 transition-colors md:min-h-[128px] ${
              isStopped ? "bg-signal text-chalk" : "bg-[var(--paper)]"
            }`}
          >
            <span className="font-mono text-[10px] uppercase tracking-[0.2em] opacity-70">{reel.label}</span>
            <AnimatePresence mode="popLayout" initial={false}>
              <motion.span
                key={value + String(isStopped)}
                initial={reduce ? false : { y: "70%", opacity: 0 }}
                animate={{ y: 0, opacity: 1 }}
                exit={reduce ? undefined : { y: "-70%", opacity: 0 }}
                transition={{ duration: isStopped ? 0.34 : 0.07, ease: isStopped ? [0.16, 1, 0.3, 1] : "linear" }}
                className="block font-display text-xl font-bold leading-[1.05] tracking-tight md:text-2xl"
              >
                {value}
              </motion.span>
            </AnimatePresence>
          </div>
        );
      })}
    </div>
  );
}
