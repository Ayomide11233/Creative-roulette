"use client";

import { motion, useReducedMotion } from "framer-motion";
import { useEffect, useMemo, useRef, useState } from "react";

import { clock } from "../lib/format";
import type { Session } from "../lib/types";

/**
 * Display only. The server owns the deadline: we anchor to `server_time` so a
 * wrong device clock can't buy extra minutes, and every expiry is confirmed by
 * the API before anything is recorded.
 */
export function Timer({
  session,
  totalMinutes,
  onExpire,
}: {
  session: Session;
  totalMinutes: number;
  onExpire: () => void;
}) {
  const reduce = useReducedMotion();
  const [remaining, setRemaining] = useState(session.seconds_remaining);
  const fired = useRef(false);

  const anchor = useMemo(
    () => ({ at: Date.now(), seconds: session.seconds_remaining, status: session.status }),
    [session.seconds_remaining, session.status],
  );

  useEffect(() => {
    setRemaining(anchor.seconds);
    fired.current = false;
    if (anchor.status !== "running") return;
    const id = window.setInterval(() => {
      const next = Math.max(0, anchor.seconds - Math.floor((Date.now() - anchor.at) / 1000));
      setRemaining(next);
      if (next === 0 && !fired.current) {
        fired.current = true;
        onExpire();
      }
    }, 250);
    return () => window.clearInterval(id);
  }, [anchor, onExpire]);

  const total = totalMinutes * 60;
  const progress = total > 0 ? Math.min(1, Math.max(0, 1 - remaining / total)) : 1;
  const critical = session.status === "running" && remaining <= 60;
  const low = session.status === "running" && remaining <= total * 0.1;

  return (
    <div className="border-2 border-current">
      <div className="relative h-2 w-full overflow-hidden border-b-2 border-current">
        <motion.span
          className={`absolute inset-y-0 left-0 ${low ? "bg-clay" : "bg-signal"}`}
          animate={{ width: `${progress * 100}%` }}
          transition={{ duration: 0.4, ease: "linear" }}
        />
      </div>
      <div className="flex items-baseline justify-between gap-4 px-5 py-4">
        <motion.span
          className={`font-display text-5xl font-black tabular md:text-7xl ${critical ? "text-clay" : ""}`}
          animate={critical && !reduce ? { opacity: [1, 0.45, 1] } : { opacity: 1 }}
          transition={critical ? { repeat: Infinity, duration: 1 } : { duration: 0.2 }}
        >
          {clock(remaining)}
        </motion.span>
        <span className="font-mono text-xs uppercase tracking-[0.2em] opacity-70">
          {session.status === "paused"
            ? "paused"
            : session.status === "running"
              ? remaining === 0
                ? "time up"
                : "on the clock"
              : session.status}
        </span>
      </div>
    </div>
  );
}
