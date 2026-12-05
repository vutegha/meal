import { pageSeo, SEO_PAGES } from "./seo";

describe("référencement du site public", () => {
  const entries = Object.entries(SEO_PAGES).flatMap(([path, langs]) =>
    Object.entries(langs).map(([lang, seo]) => ({ path, lang, ...seo })),
  );

  it.each(entries)("$path ($lang) : titre et description à la bonne longueur", (page) => {
    expect(page.title.length).toBeLessThanOrEqual(60);
    expect(page.description.length).toBeGreaterThanOrEqual(40);
    expect(page.description.length).toBeLessThanOrEqual(160);
  });

  it("titres tous différents, marque écrite « Trasséo »", () => {
    const titles = entries.map((page) => page.title);
    expect(new Set(titles).size).toBe(titles.length);
    for (const page of entries) expect(`${page.title} ${page.description}`).toContain("Trasséo");
  });

  it("respecte les règles de rédaction", () => {
    for (const page of entries) {
      const text = `${page.title} ${page.description}`.toLowerCase();
      expect(text).not.toMatch(/carte bancaire|credit card|l'ia rédige|ai writes/);
    }
  });

  it("trouve la page publique, même avec une barre finale", () => {
    expect(pageSeo("/tarifs/", "en")?.title).toMatch(/^Pricing/);
    expect(pageSeo("/orgs/x", "fr")).toBeNull();
  });
});
