"use client";

import { useId, useState } from "react";

import { TextInput } from "../ui";
import { visionLabel } from "../../lib/ai-settings";
import type { AIModelCheck, AIModelInfo } from "../../lib/types";

const OTHER = "__other__";

/**
 * Pick a model from the list the backend found, or type any name.
 * Vision pickers list image-capable models first and label every option.
 */
export function ModelPicker({
  role,
  value,
  onChange,
  models,
  check,
}: {
  role: "text" | "vision";
  value: string;
  onChange: (value: string) => void;
  models: AIModelInfo[] | null;
  check: AIModelCheck | null;
}) {
  const id = useId();
  const listed = models ?? [];
  const inList = listed.some((m) => m.name === value);
  const [manual, setManual] = useState(false);
  const typing = manual || listed.length === 0 || (!!value && !inList);

  const ordered =
    role === "vision"
      ? [...listed].sort((a, b) => rank(a.vision) - rank(b.vision) || a.name.localeCompare(b.name))
      : [...listed].sort((a, b) => a.name.localeCompare(b.name));

  const title = role === "text" ? "Text model" : "Vision model";
  const hint =
    role === "text"
      ? "Plays your client when you ask questions. Any chat model works."
      : "Looks at your submitted images and PDFs to review them. It must be able to see images.";

  return (
    <div>
      <label htmlFor={`${id}-${typing ? "input" : "select"}`} className="font-mono text-xs tracking-wide opacity-70">
        {title}
      </label>
      <p className="mt-1 font-display text-sm opacity-60">{hint}</p>
      <div className="mt-2 space-y-2">
        {listed.length > 0 ? (
          <select
            id={`${id}-select`}
            value={typing ? OTHER : value}
            onChange={(e) => {
              if (e.target.value === OTHER) {
                setManual(true);
                return;
              }
              setManual(false);
              onChange(e.target.value);
            }}
            className="w-full border-2 border-current bg-transparent px-3 py-3 text-sm focus:border-signal"
          >
            {!value && !typing ? <option value="">Choose a model…</option> : null}
            {ordered.map((m) => (
              <option key={m.name} value={m.name}>
                {m.name} · {visionLabel(m.vision)}
              </option>
            ))}
            <option value={OTHER}>Type a model name…</option>
          </select>
        ) : null}
        {typing ? (
          <TextInput
            id={`${id}-input`}
            value={value}
            onChange={(e) => onChange(e.target.value)}
            placeholder={role === "text" ? "e.g. llama3.2" : "e.g. gemma3:4b"}
            autoComplete="off"
            spellCheck={false}
            aria-describedby={check?.message ? `${id}-msg` : undefined}
          />
        ) : null}
        {check?.message ? (
          <p id={`${id}-msg`} className={`font-mono text-xs ${check.found && check.vision !== false ? "" : "text-clay"}`}>
            {check.message}
          </p>
        ) : null}
        {check?.install_command ? <InstallCommand command={check.install_command} /> : null}
      </div>
    </div>
  );
}

function rank(vision: boolean | null): number {
  return vision === true ? 0 : vision === null ? 1 : 2;
}

export function InstallCommand({ command }: { command: string }) {
  const [copied, setCopied] = useState(false);
  return (
    <div className="flex flex-wrap items-center gap-2">
      <code className="bg-ink px-2 py-1 font-mono text-xs text-chalk">{command}</code>
      <button
        type="button"
        className="font-mono text-xs underline underline-offset-4 opacity-70 hover:opacity-100"
        onClick={() => {
          navigator.clipboard?.writeText(command).then(
            () => setCopied(true),
            () => setCopied(false),
          );
        }}
      >
        {copied ? "Copied" : "Copy"}
      </button>
      <span className="font-mono text-[11px] opacity-60">Run this in a terminal on the computer where Ollama runs.</span>
    </div>
  );
}
