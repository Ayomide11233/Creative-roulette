"use client";

import { motion } from "framer-motion";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";

import { SiteHeader } from "../../components/site-header";
import { Button, Field, Notice, TextInput } from "../../components/ui";
import { ApiError } from "../../lib/api";
import { useAuth } from "../../lib/auth";

function LoginInner() {
  const { user, signIn, signUp } = useAuth();
  const router = useRouter();
  const params = useSearchParams();
  const next = params.get("next") ?? "/spin";

  const [mode, setMode] = useState<"in" | "up">("in");
  const [form, setForm] = useState({ email: "", password: "", display_name: "", handle: "" });
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (user) router.replace(next);
  }, [user, next, router]);

  function update(key: keyof typeof form) {
    return (e: React.ChangeEvent<HTMLInputElement>) => setForm((f) => ({ ...f, [key]: e.target.value }));
  }

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      if (mode === "in") await signIn(form.email, form.password);
      else await signUp(form);
      router.replace(next);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "That didn't work. Try again.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="min-h-dvh">
      <SiteHeader />
      <main className="mx-auto grid max-w-[1400px] gap-12 px-4 py-16 md:grid-cols-2 md:px-8">
        <div>
          <h1 className="font-display text-huge font-black uppercase">
            {mode === "in" ? "Back to the machine" : "Start practising"}
          </h1>
          <p className="mt-4 max-w-[38ch] font-display text-xl leading-snug opacity-75">
            Your briefs, your portfolio and your statistics are private. You choose, one project at a time, what becomes
            public.
          </p>
        </div>

        <motion.form
          onSubmit={submit}
          layout
          className="space-y-5 border-2 border-current px-5 py-6 md:px-8 md:py-8"
        >
          <div className="flex gap-2 font-mono text-xs">
            {(["in", "up"] as const).map((value) => (
              <button
                key={value}
                type="button"
                onClick={() => setMode(value)}
                className={`border-2 px-3 py-2 ${mode === value ? "border-signal text-signal" : "border-current/30 opacity-60"}`}
              >
                {value === "in" ? "Sign in" : "Create account"}
              </button>
            ))}
          </div>

          {mode === "up" ? (
            <>
              <Field label="Your name">
                <TextInput value={form.display_name} onChange={update("display_name")} required maxLength={120} />
              </Field>
              <Field label="Handle" hint="Your public portfolio lives at /p/handle">
                <TextInput
                  value={form.handle}
                  onChange={update("handle")}
                  required
                  pattern="[A-Za-z0-9_-]{2,64}"
                  placeholder="mira-k"
                />
              </Field>
            </>
          ) : null}

          <Field label="Email">
            <TextInput type="email" value={form.email} onChange={update("email")} required autoComplete="email" />
          </Field>
          <Field label="Password" hint={mode === "up" ? "At least 8 characters" : undefined}>
            <TextInput
              type="password"
              value={form.password}
              onChange={update("password")}
              required
              minLength={mode === "up" ? 8 : undefined}
              autoComplete={mode === "up" ? "new-password" : "current-password"}
            />
          </Field>

          <Notice>{error}</Notice>
          <Button type="submit" size="lg" disabled={busy} className="w-full">
            {busy ? "One moment…" : mode === "in" ? "Sign in" : "Create account"}
          </Button>
        </motion.form>
      </main>
    </div>
  );
}

export default function LoginPage() {
  return (
    <Suspense fallback={null}>
      <LoginInner />
    </Suspense>
  );
}
