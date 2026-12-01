import { request } from "./api";
import { client, unwrap } from "./client";
import type { components } from "./schema.gen";

/** Paramètres des factures : valeurs de la plateforme, puis celles propres à chaque client. */

type S = components["schemas"];
// Le taux de T.V.A. (Decimal) est lu en texte et envoyé en texte ou en nombre.
export type InvoiceIssuer = S["InvoiceIssuer-Input"];
export type InvoiceCustomer = S["InvoiceCustomer"];
export type PlatformInvoicing = S["PlatformInvoicingOut"];
export type OrgInvoicing = S["OrgInvoicingOut"];

/** Champs de l'éditeur, par groupe, dans l'ordre de la facture. */
export const ISSUER_GROUPS = [
  { key: "identity", fields: ["company_name", "document_title", "rccm", "id_nat", "tax_number"] },
  { key: "contact", fields: ["head_office", "office_address", "phones", "emails", "website"] },
  { key: "bank", fields: ["bank_name", "bank_account_name", "bank_account_number", "bank_swift"] },
  {
    key: "mentions",
    fields: [
      "vat_rate",
      "thanks_note",
      "footer_note",
      "signatory_title",
      "signatory_name",
      "color",
    ],
  },
  {
    // Mentions légales, CGU et licence du site public : valeurs de la plateforme seulement.
    key: "legal",
    platformOnly: true,
    fields: [
      "legal_form",
      "share_capital",
      "legal_representative",
      "privacy_contact",
      "host",
      "platform_url",
    ],
  },
] as const satisfies readonly {
  key: string;
  platformOnly?: boolean;
  fields: readonly (keyof InvoiceIssuer)[];
}[];

/** Champs saisis sur plusieurs lignes. */
export const MULTILINE_FIELDS: readonly string[] = ["office_address", "host"];

export const CUSTOMER_FIELDS = [
  "name",
  "contact",
  "address",
  "phone",
  "email",
  "rccm",
  "id_nat",
  "tax_number",
] as const satisfies readonly (keyof InvoiceCustomer)[];

export type IssuerField = (typeof ISSUER_GROUPS)[number]["fields"][number];
export type CustomerField = (typeof CUSTOMER_FIELDS)[number];
export type Values = Record<string, string>;

/** Valeurs du formulaire (texte), vides là où rien n'est enregistré. */
export function toValues(data: object | undefined): Values {
  const values: Values = {};
  for (const [key, value] of Object.entries(data ?? {}))
    values[key] = value === null || value === undefined ? "" : String(value);
  return values;
}

/** Corps envoyé à l'API : un champ vide devient null (il reprend la valeur au-dessus). */
export function fromValues<T>(values: Values): T {
  const body: Record<string, string | null> = {};
  for (const [key, value] of Object.entries(values)) body[key] = value.trim() || null;
  return body as T;
}

const ADMIN = "/api/v1/admin/invoicing";

function upload<T>(path: string, file: File): Promise<T> {
  const body = new FormData();
  body.append("file", file);
  return request<T>(path, { method: "PUT", body });
}

export const invoicingApi = {
  platform: () => unwrap(client.GET(ADMIN)),
  updatePlatform: (body: InvoiceIssuer) => unwrap(client.PUT(ADMIN, { body })),
  uploadPlatformLogo: (file: File) => upload<PlatformInvoicing>("/admin/invoicing/logo", file),
  deletePlatformLogo: () => unwrap(client.DELETE(`${ADMIN}/logo`)),
  org: (orgId: string) =>
    unwrap(client.GET(`${ADMIN}/orgs/{org_id}`, { params: { path: { org_id: orgId } } })),
  updateOrg: (orgId: string, body: S["OrgInvoicingIn"]) =>
    unwrap(client.PUT(`${ADMIN}/orgs/{org_id}`, { params: { path: { org_id: orgId } }, body })),
  uploadOrgLogo: (orgId: string, file: File) =>
    upload<OrgInvoicing>(`/admin/invoicing/orgs/${orgId}/logo`, file),
  deleteOrgLogo: (orgId: string) =>
    unwrap(client.DELETE(`${ADMIN}/orgs/{org_id}/logo`, { params: { path: { org_id: orgId } } })),
  /** Chemins pour `fetchBlob` / `download` (relatifs à /api/v1). */
  platformLogoPath: "/admin/invoicing/logo",
  orgLogoPath: (orgId: string) => `/admin/invoicing/orgs/${orgId}/logo`,
  previewPath: (orgId?: string) =>
    `/admin/invoicing/preview.pdf${orgId ? `?organization_id=${orgId}` : ""}`,
  /** Coordonnées de l'organisation, réglées par l'administrateur de l'espace. */
  details: (orgId: string) =>
    unwrap(
      client.GET("/api/v1/orgs/{org_id}/billing/invoice-details", {
        params: { path: { org_id: orgId } },
      }),
    ),
  updateDetails: (orgId: string, body: InvoiceCustomer) =>
    unwrap(
      client.PUT("/api/v1/orgs/{org_id}/billing/invoice-details", {
        params: { path: { org_id: orgId } },
        body,
      }),
    ),
};
