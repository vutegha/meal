import { expect, it } from "vitest";

import { parseBlocks } from "./parse";

it("découpe titres, paragraphes, listes et tableaux", () => {
  const blocks = parseBlocks(
    [
      "# Titre",
      "",
      "Un paragraphe",
      "sur deux lignes.",
      "",
      "- premier",
      "- second",
      "  suite",
      "",
      "1. un",
      "2. deux",
      "",
      "| A | B |",
      "| --- | --- |",
      "| 1 | 2 |",
    ].join("\n"),
  );
  expect(blocks).toEqual([
    { kind: "heading", level: 1, text: "Titre" },
    { kind: "paragraph", text: "Un paragraphe sur deux lignes." },
    { kind: "list", ordered: false, items: ["premier", "second suite"] },
    { kind: "list", ordered: true, items: ["un", "deux"] },
    { kind: "table", head: ["A", "B"], rows: [["1", "2"]] },
  ]);
});
