import { expect, it } from "vitest";

import type { Publisher } from "@/lib/publisher";

import { fillPublisher } from "./fill";

const publisher: Publisher = {
  company_name: "LED Initiatives SARL",
  legal_form: "société à responsabilité limitée",
  share_capital: null,
  head_office: "Gombe, Kinshasa",
  offices: ["Goma, Complexe VISSO", "Bukavu, Av. Kabare 3"],
  head_office_history: [{ address: "Ancien siège, Kinshasa", until: "2026-12-01" }],
  rccm: "20-B-00343",
  id_nat: "01-932-N59916D",
  tax_number: "A2032445P",
  phones: "+243 992 405 948",
  emails: "info@ledinitiatives.com",
  website: "www.ledinitiatives.com",
  legal_representative: null,
  privacy_contact: null,
  host: null,
  platform_url: "www.traceo.com",
};

it("remplit l'identité de l'éditeur et liste chaque bureau", () => {
  const text = fillPublisher(
    [
      "- **{{societe}}**, capital {{capital}} ;",
      "- siège : {{siege}} ;",
      "{{bureaux}}",
      "",
      "{{anciens_sieges}}",
      "Site : {{site}}. Données : {{contact_donnees}}.",
    ].join("\n"),
    publisher,
  );
  expect(text).toBe(
    [
      "- **LED Initiatives SARL**, capital [capital social à compléter] ;",
      "- siège : Gombe, Kinshasa ;",
      "- bureau : Goma, Complexe VISSO ;",
      "- bureau : Bukavu, Av. Kabare 3 ;",
      "",
      "Anciens sièges sociaux : Ancien siège, Kinshasa (jusqu'au 01/12/2026).",
      "Site : [www.traceo.com](https://www.traceo.com). Données : info@ledinitiatives.com.",
    ].join("\n"),
  );
});

it("laisse tout à compléter sans réponse de l'API", () => {
  expect(fillPublisher("{{societe}}\n{{bureaux}}\n{{anciens_sieges}}", undefined)).toBe(
    "[dénomination sociale à compléter]",
  );
});
