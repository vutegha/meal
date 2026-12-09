export function formatNumber(value: string | number | null | undefined, language = "fr"): string {
  if (value === null || value === undefined || value === "") return "–";
  return new Intl.NumberFormat(language, { maximumFractionDigits: 2 }).format(Number(value));
}

export function formatMoney(value: string | number, currency: string, language = "fr"): string {
  return new Intl.NumberFormat(language, {
    style: "currency",
    currency,
    maximumFractionDigits: 0,
  }).format(Number(value));
}

export function formatRate(rate: number | null | undefined, language = "fr"): string {
  if (rate === null || rate === undefined) return "–";
  return new Intl.NumberFormat(language, { style: "percent", maximumFractionDigits: 0 }).format(
    rate,
  );
}

export function flattenTree<T extends { children: T[] }>(nodes: T[]): T[] {
  return nodes.flatMap((node) => [node, ...flattenTree(node.children)]);
}

/** Date ISO (AAAA-MM-JJ) au format court de la langue, sans décalage de fuseau. */
export function formatDate(value: string, language = "fr"): string {
  const [year, month, day] = value.slice(0, 10).split("-").map(Number);
  return new Intl.DateTimeFormat(language, { dateStyle: "medium" }).format(
    new Date(year, month - 1, day),
  );
}

export function formatDateTime(value: string, language = "fr"): string {
  return new Intl.DateTimeFormat(language, { dateStyle: "medium", timeStyle: "short" }).format(
    new Date(value),
  );
}
