import { describe, expect, it } from "vitest";

import { demoAddress } from "./demo";

const at = (protocol: string, hostname: string, port = "") => ({ protocol, hostname, port });

describe("demoAddress", () => {
  it("remplace www. par demo. et garde le port", () => {
    expect(demoAddress(undefined, at("https:", "www.traceo.ledinitiatives.com"))).toBe(
      "https://demo.traceo.ledinitiatives.com/login",
    );
    expect(demoAddress(undefined, at("http:", "localhost", "8282"))).toBe(
      "http://demo.localhost:8282/login",
    );
  });

  it("préfère l'adresse réglée sur le serveur", () => {
    expect(demoAddress({ enabled: false, url: "https://essai.example.org" })).toBe(
      "https://essai.example.org",
    );
  });

  it("reste sur place dans la démonstration", () => {
    expect(demoAddress({ enabled: true, url: "" })).toBe("/login");
  });
});
