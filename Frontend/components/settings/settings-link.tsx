import Link from "next/link";

/** The "next step" link shown beside AI problems a user can fix themselves. */
export function SettingsLink({ children = "Open Settings" }: { children?: React.ReactNode }) {
  return (
    <Link href="/settings" className="font-mono text-xs font-semibold text-signal underline underline-offset-4">
      {children} →
    </Link>
  );
}
