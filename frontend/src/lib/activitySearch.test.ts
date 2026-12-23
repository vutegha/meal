import { describe, expect, it } from "vitest";

import { matchesActivity, searchActivities } from "./activitySearch";

const items = [
  { code: "A1.1.1", title: "Former 30 AVEC" },
  { code: "A1.1.2", title: "Distribuer les kits" },
  { code: "1.2.1", title: "Évaluer la redevabilité foncière" },
  { code: "", title: "Atelier de lancement" },
];

describe("recherche d'activité", () => {
  it("par titre, sans tenir compte des accents ni de la casse", () => {
    expect(searchActivities(items, "evaluer").map((a) => a.code)).toEqual(["1.2.1"]);
    expect(searchActivities(items, "KITS distribuer").map((a) => a.code)).toEqual(["A1.1.2"]);
  });

  it("par code ou numéro de référence, avec ou sans lettre", () => {
    expect(searchActivities(items, "A1.1.2").map((a) => a.code)).toEqual(["A1.1.2"]);
    expect(searchActivities(items, "1.1.2").map((a) => a.code)).toEqual(["A1.1.2"]);
    expect(searchActivities(items, "1.1").map((a) => a.code)).toEqual(["A1.1.1", "A1.1.2"]);
    expect(searchActivities(items, "1-2-1").map((a) => a.code)).toEqual(["1.2.1"]);
  });

  it("une recherche vide garde tout", () => {
    expect(searchActivities(items, "  ")).toHaveLength(4);
    expect(matchesActivity(items[3]!, "lancement")).toBe(true);
  });
});
