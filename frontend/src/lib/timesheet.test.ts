import { describe, expect, it } from "vitest";

import { defaultMonth, parseHours } from "./timesheet";

describe("timesheet", () => {
  it("lit les heures en français ou en anglais", () => {
    expect(parseHours("4,5")).toBe(4.5);
    expect(parseHours(" 6.25 ")).toBe(6.25);
    expect(parseHours("")).toBeNull();
    expect(parseHours("0")).toBeUndefined();
    expect(parseHours("1000")).toBeUndefined();
    expect(parseHours("abc")).toBeUndefined();
  });

  it("propose le mois écoulé les 5 premiers jours, sinon le mois en cours", () => {
    expect(defaultMonth(new Date(2026, 11, 3))).toBe("2026-11");
    expect(defaultMonth(new Date(2026, 11, 7))).toBe("2026-12");
    expect(defaultMonth(new Date(2027, 0, 2))).toBe("2026-12");
  });
});
