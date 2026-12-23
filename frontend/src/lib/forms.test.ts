import { describe, expect, it } from "vitest";

import type { FormField } from "./api";
import {
  blankField,
  formatAnswer,
  formLanguages,
  isVisible,
  shownText,
  toAnswers,
  toDrafts,
  withKeys,
} from "./forms";

const field = (patch: Partial<FormField>): FormField => ({ ...blankField([]), ...patch });

describe("withKeys", () => {
  it("dérive des clés uniques des libellés et retire les choix inutiles", () => {
    const fields = withKeys([
      field({ label: "Ménage satisfait ?", type: "yesno", options: ["a"] }),
      field({ label: "Ménage satisfait ?", type: "select", options: ["Oui", "Non"] }),
    ]);
    expect(fields.map((f) => f.key)).toEqual(["menage_satisfait", "menage_satisfait_2"]);
    expect(fields[0].options).toEqual([]);
    expect(fields[1].options).toEqual(["Oui", "Non"]);
  });

  it("garde les clés d'un formulaire qui a déjà des réponses", () => {
    const fields = [field({ key: "q1", label: "Autre libellé" }), field({ key: "", label: "Q1" })];
    expect(withKeys(fields, new Set(["q1"])).map((f) => f.key)).toEqual(["q1", "q1_2"]);
  });
});

describe("toAnswers", () => {
  it("convertit les nombres, garde l'ordre des choix et omet les vides", () => {
    const fields = [
      field({ key: "n", type: "integer" }),
      field({ key: "m", type: "number" }),
      field({ key: "c", type: "multiselect", options: ["Riz", "Huile", "Sel"] }),
      field({ key: "y", type: "yesno" }),
      field({ key: "t", type: "text" }),
      field({ key: "vide", type: "multiselect", options: ["a", "b"] }),
    ];
    expect(
      toAnswers(fields, { n: "4", m: "2,5", c: ["Sel", "Riz"], y: false, t: "  ", vide: [] }),
    ).toEqual({ n: 4, m: 2.5, c: ["Riz", "Sel"], y: false });
  });

  it("envoie les groupes répétés entrée par entrée et la photo par son identifiant local", () => {
    const fields = [
      field({
        key: "membres",
        type: "repeat",
        fields: [field({ key: "age", type: "integer" }), field({ key: "nom", type: "text" })],
      }),
      field({ key: "photo", type: "photo" }),
    ];
    const photo = {
      client_uuid: "p-1",
      data: new ArrayBuffer(1),
      type: "image/jpeg",
      filename: "a.jpg",
      consent: true,
    };
    expect(
      toAnswers(fields, {
        membres: {
          entries: [
            { age: "12", nom: "Awa" },
            { age: "40", nom: " " },
          ],
        },
        photo,
      }),
    ).toEqual({
      membres: [{ age: 12, nom: "Awa" }, { age: 40 }],
      photo: { photo_client_uuid: "p-1" },
    });
  });
});

describe("formatAnswer", () => {
  it("affiche oui/non, listes et nombres", () => {
    const yesNo = { yes: "Oui", no: "Non" };
    expect(formatAnswer(true, yesNo, "fr")).toBe("Oui");
    expect(formatAnswer(["a", "b"], yesNo, "fr")).toBe("a, b");
    expect(formatAnswer(1500, yesNo, "en")).toBe("1,500");
    expect(formatAnswer(undefined, yesNo, "fr")).toBe("");
  });
});

describe("conditions d'affichage", () => {
  const member = field({ key: "membre", label: "Membre ?", type: "yesno" });
  const savings = field({
    key: "epargne",
    label: "Épargne",
    type: "number",
    show_if: [{ key: "membre", op: "equals", value: true }],
  });

  it("masque la question tant que la condition n'est pas remplie, et n'envoie rien", () => {
    expect(isVisible(savings, {})).toBe(false);
    expect(isVisible(savings, { membre: true })).toBe(true);
    expect(toAnswers([member, savings], { membre: false, epargne: "12" })).toEqual({
      membre: false,
    });
    expect(toAnswers([member, savings], { membre: true, epargne: "12" })).toEqual({
      membre: true,
      epargne: 12,
    });
  });

  it("suit la question visée quand sa clé change avec son libellé", () => {
    const renamed = withKeys([{ ...member, label: "Fait partie d'une AVEC" }, savings]);
    expect(renamed[1].show_if?.[0].key).toBe(renamed[0].key);
  });

  it("affiche une position", () => {
    expect(formatAnswer({ latitude: -1.5, longitude: 29.2 }, { yes: "Oui", no: "Non" }, "fr")).toBe(
      "-1.5, 29.2",
    );
  });
});

describe("questionnaire multilingue (C11)", () => {
  const field = {
    key: "usage",
    label: "Usage",
    type: "select" as const,
    required: false,
    options: ["Vente", "Autre"],
    hint: "",
    personal: false,
    translations: { sw: { label: "Matumizi", hint: "", options: ["Kuuza", ""] } },
  };
  it("affiche la traduction avec repli sur l'original", () => {
    const shown = shownText(field, "sw");
    expect(shown.label).toBe("Matumizi");
    expect([shown.option(0), shown.option(1)]).toEqual(["Kuuza", "Autre"]);
    expect(shownText(field, null).label).toBe("Usage");
    expect(shownText(field, "pt").label).toBe("Usage");
  });
  it("liste les langues traduites, groupes répétés compris", () => {
    const group = {
      ...field,
      key: "g",
      type: "repeat" as const,
      translations: {},
      fields: [field],
    };
    expect(formLanguages([group])).toEqual(["sw"]);
    expect(formLanguages([{ ...field, translations: {} }])).toEqual([]);
  });
});

describe("toDrafts", () => {
  it("reopens refused answers exactly as they were typed", () => {
    const fields = [
      field({ key: "n", type: "integer" }),
      field({ key: "o", type: "yesno" }),
      field({ key: "vide" }),
      field({
        key: "r",
        type: "repeat",
        fields: [field({ key: "p", type: "photo" }), field({ key: "nom" })],
      }),
    ];
    const photo = {
      client_uuid: "u1",
      data: new ArrayBuffer(1),
      type: "image/jpeg",
      filename: "p.jpg",
      consent: true,
    };
    const drafts = { n: "4", o: false, vide: "", r: { entries: [{ p: photo, nom: "Awa" }] } };
    expect(toDrafts(fields, toAnswers(fields, drafts), [photo])).toEqual(drafts);
  });
});
