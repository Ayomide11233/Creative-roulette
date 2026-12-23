"use client";

import { useRouter } from "next/navigation";
import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";

import { api, TOKEN_KEY } from "../lib/api";
import type { User } from "../lib/types";

type AuthValue = {
  user: User | null;
  token: string | null;
  loading: boolean;
  signIn: (email: string, password: string) => Promise<void>;
  signUp: (input: { email: string; password: string; display_name: string; handle: string }) => Promise<void>;
  signOut: () => void;
};

const AuthContext = createContext<AuthValue | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [token, setToken] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const stored = window.localStorage.getItem(TOKEN_KEY);
    if (!stored) {
      setLoading(false);
      return;
    }
    setToken(stored);
    api<User>("/auth/me", { token: stored })
      .then(setUser)
      .catch(() => {
        window.localStorage.removeItem(TOKEN_KEY);
        setToken(null);
      })
      .finally(() => setLoading(false));
  }, []);

  const accept = useCallback((data: { access_token: string; user: User }) => {
    window.localStorage.setItem(TOKEN_KEY, data.access_token);
    setToken(data.access_token);
    setUser(data.user);
  }, []);

  const signIn = useCallback(
    async (email: string, password: string) => {
      accept(await api("/auth/login", { method: "POST", body: { email, password }, auth: false }));
    },
    [accept],
  );

  const signUp = useCallback(
    async (input: { email: string; password: string; display_name: string; handle: string }) => {
      accept(await api("/auth/register", { method: "POST", body: input, auth: false }));
    },
    [accept],
  );

  const signOut = useCallback(() => {
    const current = window.localStorage.getItem(TOKEN_KEY);
    // Tell the server first (best effort) so it drops any session-only AI key for this user.
    if (current) api("/auth/logout", { method: "POST", token: current }).catch(() => null);
    window.localStorage.removeItem(TOKEN_KEY);
    setToken(null);
    setUser(null);
  }, []);

  const value = useMemo(
    () => ({ user, token, loading, signIn, signUp, signOut }),
    [user, token, loading, signIn, signUp, signOut],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}

/** Sends signed-out visitors to the sign-in screen and back again afterwards. */
export function useRequireAuth(next?: string) {
  const { user, loading } = useAuth();
  const router = useRouter();
  useEffect(() => {
    if (!loading && !user) {
      const target = next ?? (typeof window !== "undefined" ? window.location.pathname : "/");
      router.replace(`/login?next=${encodeURIComponent(target)}`);
    }
  }, [loading, user, router, next]);
  return { user, loading };
}
