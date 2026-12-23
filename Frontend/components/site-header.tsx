"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

import { useAuth } from "../lib/auth";

const links = [
  { href: "/spin", label: "Spin" },
  { href: "/archive", label: "Portfolio" },
  { href: "/stats", label: "Statistics" },
  { href: "/settings", label: "Settings" },
];

export function SiteHeader({ tone = "paper" }: { tone?: "paper" | "machine" }) {
  const { user, signOut } = useAuth();
  const pathname = usePathname();

  return (
    <header className={`sticky top-0 z-40 border-b-2 hairline ${tone === "machine" ? "" : "bg-paper/85"} backdrop-blur`}>
      <div className="mx-auto flex max-w-[1400px] flex-wrap items-center gap-x-6 gap-y-2 px-4 py-3 md:px-8">
        <Link href="/" className="font-display text-sm font-black uppercase leading-none tracking-tight">
          Creative
          <br />
          Roulette
        </Link>
        <nav className="flex flex-1 items-center gap-4 font-mono text-xs">
          {links.map((link) => (
            <Link
              key={link.href}
              href={link.href}
              className={`py-1 ${pathname.startsWith(link.href) ? "text-signal underline decoration-2 underline-offset-4" : "opacity-70 hover:opacity-100"}`}
            >
              {link.label}
            </Link>
          ))}
        </nav>
        {user ? (
          <div className="flex items-center gap-4 font-mono text-xs">
            <Link href={`/p/${user.handle}`} className="opacity-70 hover:opacity-100">
              {user.handle}
            </Link>
            <button onClick={signOut} className="opacity-70 underline underline-offset-4 hover:opacity-100">
              Sign out
            </button>
          </div>
        ) : (
          <Link href="/login" className="font-mono text-xs underline underline-offset-4">
            Sign in
          </Link>
        )}
      </div>
    </header>
  );
}
