"use client";

import { motion } from "framer-motion";
import Link from "next/link";
import { forwardRef } from "react";

type ButtonProps = React.ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: "solid" | "outline" | "ghost" | "danger";
  size?: "sm" | "md" | "lg";
};

const base =
  "inline-flex items-center justify-center gap-2 font-display font-semibold tracking-tight transition-colors disabled:cursor-not-allowed disabled:opacity-40";

const variants: Record<string, string> = {
  solid: "bg-ink text-paper hover:bg-signal",
  outline: "border-2 border-current hover:bg-ink hover:text-paper",
  ghost: "hover:text-signal underline decoration-2 underline-offset-4",
  danger: "border-2 border-clay text-clay hover:bg-clay hover:text-chalk",
};

const sizes: Record<string, string> = {
  sm: "h-9 px-3 text-sm",
  md: "h-12 px-5 text-base",
  lg: "h-16 px-8 text-xl",
};

export const Button = forwardRef<HTMLButtonElement, ButtonProps>(function Button(
  { variant = "solid", size = "md", className = "", ...props },
  ref,
) {
  return <button ref={ref} className={`${base} ${variants[variant]} ${sizes[size]} ${className}`} {...props} />;
});

export function LinkButton({
  href,
  children,
  variant = "solid",
  size = "md",
  className = "",
}: {
  href: string;
  children: React.ReactNode;
  variant?: keyof typeof variants;
  size?: keyof typeof sizes;
  className?: string;
}) {
  return (
    <Link href={href} className={`${base} ${variants[variant]} ${sizes[size]} ${className}`}>
      {children}
    </Link>
  );
}

export function Field({
  label,
  hint,
  children,
}: {
  label: string;
  hint?: string;
  children: React.ReactNode;
}) {
  return (
    <label className="block">
      <span className="font-mono text-xs tracking-wide opacity-70">{label}</span>
      {hint ? <span className="mt-1 block font-display text-sm opacity-60">{hint}</span> : null}
      <div className="mt-2">{children}</div>
    </label>
  );
}

const inputClass =
  "w-full border-2 border-current bg-transparent px-3 py-3 text-sm placeholder:opacity-40 focus:border-signal";

export function TextInput(props: React.InputHTMLAttributes<HTMLInputElement>) {
  return <input {...props} className={`${inputClass} ${props.className ?? ""}`} />;
}

export function TextArea(props: React.TextareaHTMLAttributes<HTMLTextAreaElement>) {
  return <textarea {...props} className={`${inputClass} min-h-28 leading-relaxed ${props.className ?? ""}`} />;
}

export function Notice({ tone = "error", children }: { tone?: "error" | "info"; children: React.ReactNode }) {
  if (!children) return null;
  return (
    <motion.p
      initial={{ opacity: 0, y: -4 }}
      animate={{ opacity: 1, y: 0 }}
      role={tone === "error" ? "alert" : "status"}
      className={`border-l-4 py-2 pl-3 font-mono text-sm ${
        tone === "error" ? "border-clay text-clay" : "border-signal"
      }`}
    >
      {children}
    </motion.p>
  );
}

export function Meta({ children }: { children: React.ReactNode }) {
  return <span className="font-mono text-xs tracking-wide opacity-60">{children}</span>;
}

export function Spinner({ label = "Loading" }: { label?: string }) {
  return (
    <div className="flex items-center gap-3 font-mono text-sm opacity-70" role="status">
      <motion.span
        aria-hidden
        className="block h-3 w-3 bg-signal"
        animate={{ rotate: 360 }}
        transition={{ repeat: Infinity, duration: 1.1, ease: "linear" }}
      />
      {label}
    </div>
  );
}
