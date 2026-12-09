import { describe, expect, it } from "vitest";

import type { Indicator } from "./api";
import {
  breakdownBody,
  breakdownMismatches,
  filterIndicators,
  parseList,
  percentOf,
} from "./indicators";

const indicator = (id: string, nodeId: string, name: string, extra: Partial<Indicator> = {}) =>
  ({
    id,
    node_id: nodeId,
    code: id,
    name,
    source_of_verification: "",
    disaggregations: [],
    ...extra,
  }) as Indicator;

const nodes = [
  { id: "OS1", parent_id: "OG" },
  { id: "R1.1", parent_id: "OS1" },
  { id: "A1.1.1", parent_id: "R1.1" },
  { id: "R1.2", parent_id: "OS1" },
];

const all = [
  indicator("I1", "R1.1", "Nombre de concertations", { source_of_verification: "Rapports" }),
  indicator("I2", "A1.1.1", "Ateliers organisés", { disaggregations: ["Sexe"] }),
  indicator("I3", "R1.2", "Degré de collaboration"),
];

const ids = (list: Indicator[]) => list.map((i) => i.id);

describe("filterIndicators", () => {
  it("garde les indicateurs du résultat et de ses activités", () => {
    expect(ids(filterIndicators(all, nodes, { query: "", nodeId: "R1.1" }))).toEqual(["I1", "I2"]);
    expect(ids(filterIndicators(all, nodes, { query: "", nodeId: "OS1" }))).toEqual([
      "I1",
      "I2",
      "I3",
    ]);
  });

  it("cherche dans le libellé, la source et les désagrégations, sans tenir compte des accents", () => {
    expect(ids(filterIndicators(all, nodes, { query: "degre", nodeId: "" }))).toEqual(["I3"]);
    expect(ids(filterIndicators(all, nodes, { query: "rapports", nodeId: "" }))).toEqual(["I1"]);
    expect(ids(filterIndicators(all, nodes, { query: "sexe", nodeId: "R1.1" }))).toEqual(["I2"]);
  });
});

describe("parseList", () => {
  it("sépare sur les virgules et points-virgules", () => {
    expect(parseList("Sexe, Âge ; Province ,")).toEqual(["Sexe", "Âge", "Province"]);
  });
});

describe("ventilation d'une valeur", () => {
  const rows = {
    Sexe: [
      { category: "Femmes", value: "30" },
      { category: "Hommes", value: "20,5" },
      { category: "", value: "" },
    ],
    Âge: [{ category: "", value: "" }],
  };

  it("garde les lignes remplies et normalise les décimales", () => {
    expect(breakdownBody(rows)).toEqual({ Sexe: { Femmes: "30", Hommes: "20.5" } });
  });

  it("signale une dimension qui ne retombe pas sur le total", () => {
    expect(breakdownMismatches("50.5", rows)).toEqual([]);
    expect(breakdownMismatches("50", rows)).toEqual([{ dimension: "Sexe", sum: 50.5 }]);
    expect(breakdownMismatches("", rows)).toEqual([]);
  });
});

describe("percentOf", () => {
  it("calcule le pourcentage et refuse un dénominateur nul", () => {
    expect(percentOf("45", "100")).toBe(45);
    expect(percentOf("2", "3")).toBe(66.67);
    expect(percentOf("2", "0")).toBeNull();
    expect(percentOf("", "10")).toBeNull();
  });
});
