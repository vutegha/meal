import { expect, it } from "vitest";

import { suggestRole } from "./roleSuggestion";

it("propose un rôle d'après la fonction", () => {
  expect(suggestRole("Chargé de suivi-évaluation")).toBe("meal_officer");
  expect(suggestRole("Coordinateur MEAL")).toBe("meal_officer");
  expect(suggestRole("Directeur financier")).toBe("finance");
  expect(suggestRole("Comptable")).toBe("finance");
  expect(suggestRole("Chef de projet WASH")).toBe("project_manager");
  expect(suggestRole("Coordonnatrice de programme")).toBe("project_manager");
  expect(suggestRole("Directrice pays")).toBe("admin");
  expect(suggestRole("Animateur communautaire")).toBe("field_agent");
  expect(suggestRole("Enquêteur")).toBe("field_agent");
  expect(suggestRole("Consultant externe")).toBe("viewer");
});

it("ne propose rien sans indice", () => {
  expect(suggestRole("")).toBeNull();
  expect(suggestRole(null)).toBeNull();
  expect(suggestRole("Chauffeur")).toBeNull();
});
