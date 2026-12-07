/** Timesheet mensuel : mois par défaut et saisie des heures. */

/** « 2026-11 » du mois en cours, ou du mois écoulé pendant les 5 premiers jours. */
export function defaultMonth(today = new Date()): string {
  const d = new Date(today.getFullYear(), today.getMonth() - (today.getDate() <= 5 ? 1 : 0), 1);
  return monthKey(d);
}

export const monthKey = (d: Date) =>
  `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`;

/** « 4,5 » ou « 4.5 » → 4.5 ; vide → null ; invalide (≤ 0, > 999) → undefined. */
export function parseHours(text: string): number | null | undefined {
  const clean = text.trim().replace(",", ".");
  if (!clean) return null;
  const value = Number(clean);
  if (!Number.isFinite(value) || value <= 0 || value > 999) return undefined;
  return Math.round(value * 100) / 100;
}
