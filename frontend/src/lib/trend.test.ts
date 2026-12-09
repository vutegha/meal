import { describe, expect, it } from "vitest";

import type { Itt, IttRow } from "./api";
import { trendSeries } from "./trend";

const itt = {
  step: "quarter",
  truncated: false,
  periods: [
    { start: "2026-01-01", end: "2026-03-31", label: "T1 2026" },
    { start: "2026-04-01", end: "2026-06-30", label: "T2 2026" },
    { start: "2026-07-01", end: "2026-09-30", label: "T3 2026" },
  ],
  rows: [],
} as unknown as Itt;

describe("trendSeries", () => {
  it("cumule cible et réalisé et s'arrête à la dernière période renseignée", () => {
    const row = {
      aggregation: "sum",
      cells: [
        { target: "100", actual: "95" },
        { target: "150", actual: "120" },
        { target: "200", actual: null },
      ],
    } as unknown as IttRow;
    expect(trendSeries(itt, row)).toEqual([
      { label: "T1 2026", target: 100, actual: 95 },
      { label: "T2 2026", target: 250, actual: 215 },
      { label: "T3 2026", target: 450, actual: null },
    ]);
  });
  it("garde les valeurs de chaque période pour un indicateur non additionné", () => {
    const row = {
      aggregation: "latest",
      cells: [{ target: "50", actual: "45" }, { target: null, actual: "60" }, {}],
    } as unknown as IttRow;
    expect(trendSeries(itt, row).map((p) => p.actual)).toEqual([45, 60, null]);
  });
});
