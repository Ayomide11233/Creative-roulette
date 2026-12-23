"use client";

import { motion } from "framer-motion";
import { useParams, useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { SiteHeader } from "../../../../components/site-header";
import { Button, Field, LinkButton, Meta, Notice, Spinner, TextArea, TextInput } from "../../../../components/ui";
import { api, ApiError } from "../../../../lib/api";
import { useRequireAuth } from "../../../../lib/auth";
import { bytes } from "../../../../lib/format";
import type { Brief, Project, Session } from "../../../../lib/types";

const ACCEPT = "image/jpeg,image/png,application/pdf";

export default function SubmitPage() {
  const { sessionId } = useParams<{ sessionId: string }>();
  const { loading: authLoading } = useRequireAuth();
  const router = useRouter();

  const [context, setContext] = useState<{ session: Session; brief: Brief } | null>(null);
  const [files, setFiles] = useState<File[]>([]);
  const [dragging, setDragging] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [form, setForm] = useState({
    title: "",
    description: "",
    concept: "",
    inspiration: "",
    difficult: "",
    would_change: "",
    constraint_that_helped: "",
    satisfaction: "",
  });

  useEffect(() => {
    api<{ session: Session; brief: Brief }>(`/challenges/${sessionId}`)
      .then(setContext)
      .catch((err) => setError(err instanceof ApiError ? err.message : "Couldn't load the challenge."));
  }, [sessionId]);

  function update(key: keyof typeof form) {
    return (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement>) =>
      setForm((f) => ({ ...f, [key]: e.target.value }));
  }

  function addFiles(list: FileList | null) {
    if (!list) return;
    setFiles((current) => [...current, ...Array.from(list)].slice(0, 10));
  }

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    if (!files.length) {
      setError("Attach the work: JPG, PNG or PDF.");
      return;
    }
    setBusy(true);
    setError("");
    const body = new FormData();
    body.set("session_id", String(sessionId));
    Object.entries(form).forEach(([key, value]) => {
      if (key === "satisfaction" && !value) return;
      body.set(key, value);
    });
    files.forEach((file) => body.append("files", file));
    try {
      const project = await api<Project>("/projects", { method: "POST", form: body });
      router.push(`/archive/${project.id}?new=1`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Submission failed. Try again.");
      setBusy(false);
    }
  }

  if (authLoading || (!context && !error)) {
    return (
      <div className="min-h-dvh">
        <SiteHeader />
        <div className="px-4 py-24 md:px-8">
          <Spinner label="Opening the submission" />
        </div>
      </div>
    );
  }

  const expired = context?.session.status === "expired" && context.session.end_reason === "time_expired";

  return (
    <div className="min-h-dvh">
      <SiteHeader />
      <main className="mx-auto max-w-[1000px] px-4 pb-24 pt-10 md:px-8">
        <h1 className="font-display text-huge font-black uppercase">Submit the work</h1>
        <p className="mt-3 max-w-[54ch] font-display text-xl leading-snug opacity-75">
          {expired
            ? "The clock ran out. Record what exists — the reflection is the part that compounds."
            : "Upload what you made, then write the part nobody sees: how you got there and what fought back."}
        </p>
        {context ? (
          <div className="mt-4">
            <Meta>
              {context.brief.components.project?.label} for {context.brief.client_name} ·{" "}
              {context.brief.components.location?.label}
            </Meta>
          </div>
        ) : null}

        <form onSubmit={submit} className="mt-10 space-y-8">
          <div
            onDragOver={(e) => {
              e.preventDefault();
              setDragging(true);
            }}
            onDragLeave={() => setDragging(false)}
            onDrop={(e) => {
              e.preventDefault();
              setDragging(false);
              addFiles(e.dataTransfer.files);
            }}
            className={`border-2 border-dashed px-6 py-10 text-center transition-colors ${
              dragging ? "border-signal bg-signal/5" : "border-current/40"
            }`}
          >
            <p className="font-display text-xl">Drop JPG, PNG or PDF here</p>
            <p className="mt-1 font-mono text-xs opacity-60">Up to 10 files, 25MB each</p>
            <label className="mt-4 inline-flex cursor-pointer items-center border-2 border-current px-4 py-2 font-display font-semibold">
              Choose files
              <input
                type="file"
                accept={ACCEPT}
                multiple
                className="sr-only"
                onChange={(e) => addFiles(e.target.files)}
              />
            </label>
            {files.length ? (
              <ul className="mx-auto mt-5 max-w-md space-y-2 text-left">
                {files.map((file, index) => (
                  <motion.li
                    key={`${file.name}-${index}`}
                    initial={{ opacity: 0, x: -8 }}
                    animate={{ opacity: 1, x: 0 }}
                    className="flex items-center justify-between border-b hairline pb-2 font-mono text-xs"
                  >
                    <span className="truncate">{file.name}</span>
                    <span className="flex items-center gap-3 opacity-70">
                      {bytes(file.size)}
                      <button
                        type="button"
                        onClick={() => setFiles((current) => current.filter((_, i) => i !== index))}
                        className="underline underline-offset-4"
                      >
                        remove
                      </button>
                    </span>
                  </motion.li>
                ))}
              </ul>
            ) : null}
          </div>

          <div className="grid gap-6 md:grid-cols-2">
            <Field label="Project title">
              <TextInput value={form.title} onChange={update("title")} required maxLength={180} />
            </Field>
            <Field label="One-line description">
              <TextInput value={form.description} onChange={update("description")} maxLength={240} />
            </Field>
          </div>

          <Field label="Concept" hint="What is the idea, in your own words?">
            <TextArea value={form.concept} onChange={update("concept")} />
          </Field>
          <Field label="Inspiration" hint="What did you look at, listen to, or steal the energy from?">
            <TextArea value={form.inspiration} onChange={update("inspiration")} />
          </Field>

          <fieldset className="space-y-6 border-2 border-current px-5 py-6 md:px-8">
            <legend className="px-2 font-mono text-xs uppercase tracking-[0.18em]">Reflection</legend>
            <Field label="What was difficult?">
              <TextArea value={form.difficult} onChange={update("difficult")} />
            </Field>
            <Field label="What would you change?">
              <TextArea value={form.would_change} onChange={update("would_change")} />
            </Field>
            <Field label="Which constraint helped most?">
              <TextInput value={form.constraint_that_helped} onChange={update("constraint_that_helped")} />
            </Field>
            <Field label="How satisfied are you, 1–5?">
              <select
                value={form.satisfaction}
                onChange={update("satisfaction")}
                className="w-full border-2 border-current bg-transparent px-3 py-3 text-sm"
              >
                <option value="">Skip</option>
                {[1, 2, 3, 4, 5].map((n) => (
                  <option key={n} value={n}>
                    {n}
                  </option>
                ))}
              </select>
            </Field>
          </fieldset>

          <Notice>{error}</Notice>
          <div className="flex flex-wrap items-center gap-4">
            <Button type="submit" size="lg" disabled={busy}>
              {busy ? "Uploading…" : "Submit and archive"}
            </Button>
            <LinkButton href={`/challenge/${sessionId}`} variant="ghost">
              Back to the challenge
            </LinkButton>
          </div>
        </form>
      </main>
    </div>
  );
}
