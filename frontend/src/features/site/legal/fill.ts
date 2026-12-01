import { type Publisher, siteLink } from "@/lib/publisher";

/**
 * Remplace les repères `{{…}}` des textes juridiques par l'identité de l'éditeur réglée au
 * back-office. Une valeur absente devient `[… à compléter]`, surlignée comme les autres
 * passages entre crochets. Sans réponse de l'API, tous les repères restent à compléter.
 */
export function fillPublisher(source: string, publisher: Publisher | undefined): string {
  const p = publisher;
  const missing = (what: string) => `[${what} à compléter]`;
  const value = (text: string | null | undefined, what: string) => text?.trim() || missing(what);
  const dateFr = (iso: string) => new Date(`${iso}T00:00:00Z`).toLocaleDateString("fr-FR");

  const values: Record<string, string> = {
    societe: value(p?.company_name, "dénomination sociale"),
    forme: value(p?.legal_form, "forme juridique"),
    capital: value(p?.share_capital, "capital social"),
    siege: value(p?.head_office, "adresse du siège social"),
    rccm: value(p?.rccm, "numéro RCCM"),
    idnat: value(p?.id_nat, "Id. Nat."),
    impot: value(p?.tax_number, "numéro d'impôt"),
    telephones: value(p?.phones, "téléphone"),
    emails: value(p?.emails, "courriel"),
    site_editeur: p?.website ? siteLink(p.website) : missing("site de l'éditeur"),
    site: p?.platform_url ? siteLink(p.platform_url) : missing("adresse du site"),
    gerant: value(p?.legal_representative, "nom et fonction du gérant ou de la gérante"),
    contact_donnees: value(p?.privacy_contact || p?.emails, "contact données personnelles"),
    hebergeur: value(p?.host, "nom, adresse et pays de l'hébergeur"),
  };

  return source
    .split("\n")
    .flatMap((line) => {
      if (line.trim() === "{{bureaux}}")
        return (p?.offices ?? []).map((office) => `- bureau : ${office} ;`);
      if (line.trim() === "{{anciens_sieges}}") {
        const history = p?.head_office_history ?? [];
        if (!history.length) return [];
        const items = history.map((h) => `${h.address} (jusqu'au ${dateFr(h.until)})`);
        return [`Anciens sièges sociaux : ${items.join(" ; ")}.`];
      }
      return [line];
    })
    .join("\n")
    .replace(/\{\{(\w+)\}\}/g, (token, key: string) => values[key] ?? token);
}
