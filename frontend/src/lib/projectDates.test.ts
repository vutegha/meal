import { describe, expect, it } from "vitest";

import { durationBetween, endDateFrom } from "./projectDates";

describe("endDateFrom", () => {
  it("compte le dernier jour : 12 mois depuis le 1er janvier finissent le 31 décembre", () => {
    expect(endDateFrom("2027-01-01", { value: 12, unit: "months" })).toBe("2027-12-31");
  });
  it("gère les mois courts et les années bissextiles", () => {
    expect(endDateFrom("2027-03-15", { value: 6, unit: "months" })).toBe("2027-09-14");
    expect(endDateFrom("2028-01-31", { value: 1, unit: "months" })).toBe("2028-02-28");
    expect(endDateFrom("2027-11-01", { value: 18, unit: "months" })).toBe("2029-04-30");
  });
  it("accepte une durée en jours", () => {
    expect(endDateFrom("2027-01-01", { value: 90, unit: "days" })).toBe("2027-03-31");
    expect(endDateFrom("2027-01-01", { value: 1, unit: "days" })).toBe("2027-01-01");
  });
  it("ne calcule rien sans début ou sans durée valable", () => {
    expect(endDateFrom("", { value: 12, unit: "months" })).toBeNull();
    expect(endDateFrom("2027-01-01", { value: 0, unit: "months" })).toBeNull();
    expect(endDateFrom("2027-01-01", { value: 1.5, unit: "months" })).toBeNull();
  });
});

describe("durationBetween", () => {
  it("retrouve la durée en mois quand la fin tombe juste", () => {
    expect(durationBetween("2027-01-01", "2027-12-31")).toEqual({ value: 12, unit: "months" });
    expect(durationBetween("2027-03-15", "2027-09-14")).toEqual({ value: 6, unit: "months" });
    expect(durationBetween("2027-11-01", "2029-04-30")).toEqual({ value: 18, unit: "months" });
  });
  it("passe en jours sinon", () => {
    expect(durationBetween("2027-01-01", "2027-03-30")).toEqual({ value: 89, unit: "days" });
    expect(durationBetween("2027-01-01", "2027-01-01")).toEqual({ value: 1, unit: "days" });
  });
  it("refuse une fin avant le début", () => {
    expect(durationBetween("2027-02-01", "2027-01-01")).toBeNull();
  });
});
