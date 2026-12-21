import { describe, expect, it } from "vitest";

import { parseLinks, webAddress } from "./links";

describe("liens externes", () => {
  it("complète https et refuse les autres protocoles", () => {
    expect(webAddress("drive.google.com/drive/folders/x")).toBe(
      "https://drive.google.com/drive/folders/x",
    );
    expect(webAddress("https://photos.app.goo.gl/abc")).toBe("https://photos.app.goo.gl/abc");
    expect(webAddress("javascript:alert(1)")).toBeNull();
    expect(webAddress("mailto:a@b.org")).toBeNull();
    expect(webAddress("photos de la formation")).toBeNull();
  });

  it("un lien par ligne, lignes vides ignorées", () => {
    expect(parseLinks("drive.google.com/a\n\nhttps://youtu.be/v\ndrive.google.com/a")).toEqual({
      links: [{ url: "https://drive.google.com/a" }, { url: "https://youtu.be/v" }],
    });
    expect(parseLinks("https://youtu.be/v\npas un lien").invalidLine).toBe(2);
  });
});
