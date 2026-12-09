import type { Indicator, LogframeNode } from "./api";

/** Minuscules sans accents, pour une recherche tolérante. */
const fold = (text: string) => text.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();

/** Désagrégations saisies en une ligne : « Sexe, Âge ; Province » → trois entrées. */
export function parseList(text: string): string[] {
  return text
    .split(/[,;\n]/)
    .map((item) => item.trim())
    .filter(Boolean);
}

/**
 * Indicateurs rattachés à un élément du cadre logique ou à ses descendants, et dont le code,
 * le libellé, la source ou une désagrégation contient la recherche.
 */
export function filterIndicators(
  indicators: Indicator[],
  nodes: Pick<LogframeNode, "id" | "parent_id">[],
  { query, nodeId }: { query: string; nodeId: string },
): Indicator[] {
  let scope: Set<string> | null = null;
  if (nodeId) {
    const parent = new Map(nodes.map((n) => [n.id, n.parent_id]));
    const within = (id: string | null): boolean =>
      id === nodeId || (id !== null && within(parent.get(id) ?? null));
    scope = new Set(nodes.filter((n) => within(n.id)).map((n) => n.id));
  }
  const words = fold(query).split(/\s+/).filter(Boolean);
  return indicators.filter((indicator) => {
    if (scope && !scope.has(indicator.node_id)) return false;
    const haystack = fold(
      [
        indicator.code,
        indicator.name,
        indicator.source_of_verification,
        ...indicator.disaggregations,
      ].join(" "),
    );
    return words.every((word) => haystack.includes(word));
  });
}

/** Ventilation saisie : une dimension (Sexe) et ses catégories (Femmes : 30). */
export interface BreakdownRow {
  category: string;
  value: string;
}

/** Nombre saisi avec virgule ou point ; NaN si vide ou invalide. */
const toNumber = (text: string) => (text.trim() ? Number(text.replace(",", ".")) : Number.NaN);

/** Ventilation prête à envoyer : lignes vides retirées, virgules remplacées par des points. */
export function breakdownBody(
  rows: Record<string, BreakdownRow[]>,
): Record<string, Record<string, string>> {
  const out: Record<string, Record<string, string>> = {};
  for (const [dimension, items] of Object.entries(rows)) {
    const filled = items.filter((r) => r.category.trim() && r.value.trim());
    if (filled.length)
      out[dimension] = Object.fromEntries(
        filled.map((r) => [r.category.trim(), r.value.trim().replace(",", ".")]),
      );
  }
  return out;
}

/**
 * Dimensions dont la somme ne retombe pas sur le total, pour un indicateur cumulé (« sum ») :
 * 30 femmes et 20 hommes doivent faire 50. Une dimension non remplie n'est pas contrôlée.
 */
export function breakdownMismatches(
  total: string,
  rows: Record<string, BreakdownRow[]>,
): { dimension: string; sum: number }[] {
  const expected = toNumber(total);
  if (Number.isNaN(expected)) return [];
  return Object.entries(breakdownBody(rows))
    .map(([dimension, items]) => ({
      dimension,
      sum: Object.values(items).reduce((acc, v) => acc + toNumber(v), 0),
    }))
    .filter(({ sum }) => Math.abs(sum - expected) > 1e-9);
}

/** Pourcentage d'un numérateur sur un dénominateur, arrondi à deux décimales (null si vide). */
export function percentOf(numerator: string, denominator: string): number | null {
  const num = Number(numerator);
  const den = Number(denominator);
  if (numerator === "" || denominator === "" || !Number.isFinite(num) || !(den > 0)) return null;
  return Math.round((num * 10000) / den) / 100;
}
