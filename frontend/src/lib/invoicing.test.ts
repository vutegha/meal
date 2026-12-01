import { describe, expect, it } from "vitest";

import { fromValues, toValues } from "./invoicing";

describe("paramètres des factures", () => {
  it("un champ vide renvoie au niveau au-dessus (null)", () => {
    const values = toValues({ rccm: "20-B-00343", vat_rate: "16", bank_name: null });
    expect(values).toEqual({ rccm: "20-B-00343", vat_rate: "16", bank_name: "" });
    expect(fromValues({ ...values, rccm: "  " })).toEqual({
      rccm: null,
      vat_rate: "16",
      bank_name: null,
    });
  });
});
