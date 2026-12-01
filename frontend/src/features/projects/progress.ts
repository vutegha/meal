/** Fraction affichée : jamais 100 % avant la fin réelle, la durée n'étant qu'une estimation. */
export function progressOf(elapsed: number, expected: number | null | undefined): number | null {
  if (!expected) return null;
  return Math.min(0.95, Math.max(0.03, elapsed / expected));
}
