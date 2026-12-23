export function clock(totalSeconds: number): string {
  const s = Math.max(0, Math.floor(totalSeconds));
  const hours = Math.floor(s / 3600);
  const minutes = Math.floor((s % 3600) / 60);
  const seconds = s % 60;
  const pad = (n: number) => String(n).padStart(2, "0");
  return hours > 0 ? `${pad(hours)}:${pad(minutes)}:${pad(seconds)}` : `${pad(minutes)}:${pad(seconds)}`;
}

export function duration(minutes: number): string {
  if (minutes < 60) return `${minutes} min`;
  if (minutes < 60 * 24) {
    const h = Math.floor(minutes / 60);
    const m = minutes % 60;
    return m ? `${h}h ${m}m` : `${h}h`;
  }
  return `${Math.round(minutes / (60 * 24))} days`;
}

export function shortDate(iso: string): string {
  return new Date(iso).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" });
}

export function bytes(n: number): string {
  if (n < 1024) return `${n} B`;
  if (n < 1024 * 1024) return `${Math.round(n / 1024)} KB`;
  return `${(n / (1024 * 1024)).toFixed(1)} MB`;
}

/** 0-100 review score -> rating out of 5, one decimal (20 points = 1.0, so 52 -> 2.6). */
export function toRating(score: number | null | undefined): number | null {
  if (score === null || score === undefined) return null;
  return Math.round(Math.min(100, Math.max(0, score)) / 2) / 10;
}

/** Rating out of 5 as text with one decimal, e.g. "2.6". */
export function fmtRating(score: number | null | undefined): string {
  const r = toRating(score);
  return r === null ? "–" : r.toFixed(1);
}
