"use client";

import { useEffect, useState } from "react";

import { AISettingsForm } from "../../components/settings/ai-settings-form";
import { BriefMaterial } from "../../components/settings/brief-material";
import { SiteHeader } from "../../components/site-header";
import { Button, Meta, Notice, Spinner } from "../../components/ui";
import { api, ApiError } from "../../lib/api";
import { useRequireAuth } from "../../lib/auth";
import type { AISettingsView } from "../../lib/types";

export default function SettingsPage() {
  const { user, loading } = useRequireAuth("/settings");
  const [view, setView] = useState<AISettingsView | null>(null);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    if (!user) return;
    let cancelled = false;
    setError("");
    api<AISettingsView>("/settings/ai")
      .then((v) => !cancelled && setView(v))
      .catch((err) => !cancelled && setError(err instanceof ApiError ? err.message : "Couldn't load your settings."));
    return () => {
      cancelled = true;
    };
  }, [user, attempt]);

  return (
    <div className="min-h-dvh">
      <SiteHeader />
      <main className="mx-auto max-w-[1000px] px-4 pb-24 pt-10 md:px-8">
        <h1 className="font-display text-huge font-black uppercase">Settings</h1>
        <Meta>Your AI, your way. Only you can see these.</Meta>
        <div className="mt-10">
          {loading || (!view && !error) ? <Spinner label="Loading your settings" /> : null}
          {error ? (
            <div className="space-y-3">
              <Notice>{error}</Notice>
              <Button variant="outline" size="sm" onClick={() => setAttempt((n) => n + 1)}>
                Try again
              </Button>
            </div>
          ) : null}
          {view ? <AISettingsForm initial={view} /> : null}
          {view ? (
            <div className="mt-16 border-t-4 border-current pt-10">
              <BriefMaterial />
            </div>
          ) : null}
        </div>
      </main>
    </div>
  );
}
