import type { Itt, IttRow } from "./api";

export interface TrendPoint {
  label: string;
  target: number | null;
  actual: number | null;
}

/** Série cible / réalisé : en cumul pour un indicateur additionné, période par période sinon.
 * Le réalisé s'arrête à la dernière période renseignée. */
export function trendSeries(itt: Itt, row: IttRow): TrendPoint[] {
  const cumulative = row.aggregation === "sum";
  const last = row.cells.reduce((at, cell, index) => (cell.actual != null ? index : at), -1);
  let target = 0;
  let actual = 0;
  let anyTarget = false;
  return itt.periods.map((period, index) => {
    const cell = row.cells[index] ?? {};
    const t = cell.target == null ? null : Number(cell.target);
    const a = cell.actual == null ? null : Number(cell.actual);
    if (t != null) anyTarget = true;
    target += t ?? 0;
    actual += a ?? 0;
    return {
      label: period.label,
      target: cumulative ? (anyTarget ? target : null) : t,
      actual: index > last ? null : cumulative ? actual : a,
    };
  });
}
