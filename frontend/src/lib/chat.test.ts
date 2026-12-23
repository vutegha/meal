import { describe, expect, it } from "vitest";

import type { ChatMessage, ChatPage } from "./api";
import { byDay, firstNew, flatten, splitLinks } from "./chat";

const message = (id: string, author: string, at: string): ChatMessage => ({
  id,
  author_id: author,
  author_name: author,
  body: id,
  created_at: new Date(at).toISOString(),
  can_delete: false,
  reported: false,
});
const page = (...items: ChatMessage[]): ChatPage => ({
  items,
  has_more: false,
  last_read_at: "2026-12-01T00:00:00Z",
  retention_months: 12,
});

// Heures locales : le découpage par jour suit le fuseau de la personne.
const a = message("a", "u1", "2026-12-22T23:58:00");
const b = message("b", "u1", "2026-12-23T00:01:00");
const c = message("c", "u1", "2026-12-23T00:02:00");
const d = message("d", "u1", "2026-12-23T00:20:00");
const e = message("e", "u2", "2026-12-23T00:21:00");

describe("discussion", () => {
  it("remet les pages dans l'ordre, sans doublon", () => {
    const data = { pages: [page(c, d, e), page(a, b, c)], pageParams: [null, "c"] };
    expect(flatten(data).map((m) => m.id)).toEqual(["a", "b", "c", "d", "e"]);
  });

  it("regroupe par jour et par personne", () => {
    const shape = (days: ReturnType<typeof byDay>) =>
      days.map((x) => x.groups.map((g) => g.messages.map((m) => m.id).join("")));
    expect(shape(byDay([a, b, c, d, e]))).toEqual([["a"], ["bc", "d", "e"]]);
    expect(shape(byDay([a, b, c, d, e], "c"))).toEqual([["a"], ["b", "c", "d", "e"]]);
  });

  it("repère le premier message des autres non lu", () => {
    const since = (from: ChatMessage, to: ChatMessage, me: string) =>
      firstNew([a, d, e], from.created_at, to.created_at, me);
    expect(since(a, e, "u1")).toBe("e");
    expect(since(a, e, "u2")).toBe("d");
    expect(since(e, e, "u1")).toBeNull();
    // Arrivé après l'ouverture : lu en direct, pas de repère.
    expect(since(a, d, "u1")).toBeNull();
  });

  it("isole les adresses web", () => {
    expect(splitLinks("Voir https://ledinitiatives.com/a?b=1. Merci")).toEqual([
      { text: "Voir " },
      { text: "https://ledinitiatives.com/a?b=1", href: "https://ledinitiatives.com/a?b=1" },
      { text: ". Merci" },
    ]);
    expect(splitLinks("javascript:alert(1)")).toEqual([{ text: "javascript:alert(1)" }]);
  });
});
