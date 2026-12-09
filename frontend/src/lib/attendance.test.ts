import { describe, expect, it } from "vitest";

import { parseAttendance } from "./attendance";

describe("parseAttendance", () => {
  it("lit code, catégorie et handicap, et signale les lignes illisibles", () => {
    const { items, errors } = parseAttendance(
      "kw-001;F\nKW-002\tfemme\toui\n\nKW-003,H\nMarie Kahindo;F\nKW-004;inconnu",
    );
    expect(items).toEqual([
      { code: "KW-001", category: "women", with_disability: false },
      { code: "KW-002", category: "women", with_disability: true },
      { code: "KW-003", category: "men", with_disability: false },
    ]);
    expect(errors).toEqual([5, 6]);
  });
});
