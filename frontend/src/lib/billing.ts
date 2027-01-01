import type { Organization } from "./api";
import { client, unwrap } from "./client";
import type { components } from "./schema.gen";

/** Formules, abonnement et paiements, par le client généré depuis l'OpenAPI. */

type S = components["schemas"];
export type Catalog = S["Catalog"];
export type Plan = S["PlanOut"];
export type Subscription = S["SubscriptionOut"];
export type Payment = S["PaymentOut"];
export type Addon = S["AddonOut"];
export type AdminAddon = S["AdminAddonOut"];
export type AddonPricesInput = S["AddonPricesIO-Input"];
export type SubscriptionAddon = S["SubscriptionAddonOut"];
export type AddonCycle = S["AddonCheckoutIn"]["cycle"];
export const ADDON_CYCLES: AddonCycle[] = ["monthly", "annual"];
export type Cycle = S["CheckoutIn"]["cycle"];
export type CheckoutMethod = S["CheckoutIn"]["method"];
export type CheckoutInput = S["CheckoutIn"];
export type MobileOperator = NonNullable<S["CheckoutIn"]["operator"]>;
export type PaymentStatus = S["PaymentOut"]["status"];
export type PaymentMethod = S["PaymentOut"]["method"];
export const CHECKOUT_METHODS: CheckoutMethod[] = ["online", "mobile_money", "bank_transfer"];
export const PAYMENT_STATUS_TONE = {
  pending: "warning",
  paid: "success",
  canceled: "neutral",
  failed: "danger",
  refunded: "info",
} as const;

export const CYCLES: Cycle[] = ["monthly", "annual", "usage"];

/** Fonctions des formules, dans l'ordre d'affichage : celles de toutes les formules, puis celles
 * qu'ajoute Équipe, puis celles qu'ajoute Organisation (le serveur fait foi, `PLANS`). */
export const FEATURES = [
  "projects",
  "ai_extraction",
  "tor",
  "offline_collection",
  "reports",
  "dashboard",
  "accountability",
  "exports",
  "forms",
  "periodic_reports",
  "team",
  "templates",
  "org_lessons",
  "audit",
  "messaging",
  "own_smtp",
  "data_api",
  "sso",
] as const;
export type Feature = (typeof FEATURES)[number];

export const hasFeature = (org: Organization | undefined, feature: Feature) =>
  !!org && org.features.includes(feature);

/** La formule la moins chère qui ouvre la fonction (le catalogue est classé par prix). */
export const lowestPlanWith = (catalog: Catalog | undefined, feature: Feature) =>
  catalog?.plans.find((plan) => plan.features.includes(feature));

export function formatPrice(value: string | number, currency: string, language = "fr"): string {
  const amount = Number(value);
  return new Intl.NumberFormat(language, {
    style: "currency",
    currency,
    minimumFractionDigits: Number.isInteger(amount) ? 0 : 2,
    maximumFractionDigits: 2,
  }).format(amount);
}

const ORG = "/api/v1/orgs/{org_id}/billing";

export const billingApi = {
  catalog: () => unwrap(client.GET("/api/v1/billing/plans")),
  get: (orgId: string) => unwrap(client.GET(ORG, { params: { path: { org_id: orgId } } })),
  payments: (orgId: string) =>
    unwrap(client.GET(`${ORG}/payments`, { params: { path: { org_id: orgId } } })),
  checkout: (orgId: string, body: S["CheckoutIn"]) =>
    unwrap(client.POST(`${ORG}/checkout`, { params: { path: { org_id: orgId } }, body })),
  cancel: (orgId: string) =>
    unwrap(client.POST(`${ORG}/cancel`, { params: { path: { org_id: orgId } } })),
  /** Mobile money en ligne : état redemandé au prestataire (confirmation sur le téléphone). */
  refreshPayment: (orgId: string, paymentId: string) =>
    unwrap(
      client.POST(`${ORG}/payments/{payment_id}/refresh`, {
        params: { path: { org_id: orgId, payment_id: paymentId } },
      }),
    ),
  /** Achat ou renouvellement d'une option, vendue à part de la formule. */
  addonCheckout: (orgId: string, addonId: string, body: S["AddonCheckoutIn"]) =>
    unwrap(
      client.POST(`${ORG}/addons/{addon_id}/checkout`, {
        params: { path: { org_id: orgId, addon_id: addonId } },
        body,
      }),
    ),
  addonCancel: (orgId: string, addonId: string) =>
    unwrap(
      client.POST(`${ORG}/addons/{addon_id}/cancel`, {
        params: { path: { org_id: orgId, addon_id: addonId } },
      }),
    ),
  cancelPayment: (orgId: string, paymentId: string) =>
    unwrap(
      client.POST(`${ORG}/payments/{payment_id}/cancel`, {
        params: { path: { org_id: orgId, payment_id: paymentId } },
      }),
    ),
  /** Chemin du reçu PDF, pour `download` (relatif à /api/v1). */
  receiptPath: (orgId: string, paymentId: string) =>
    `/orgs/${orgId}/billing/payments/${paymentId}/receipt.pdf`,
};

export type AdminSubscriptions = S["AdminSubscriptions"];
export type AdminRow = S["AdminSubscriptionRow"];
export type AdminUpdate = S["AdminSubscriptionUpdate"];
export type AdminFilters = { q?: string; status?: string; plan?: string };
export type AdminPayments = S["AdminPayments"];
export type AdminPayment = S["AdminPaymentRow"];
export type AdminPaymentRecord = S["AdminPaymentRecord"];
export type AdminPaymentFilters = { q?: string; status?: string; limit?: number; offset?: number };

/** Chemin d'un export CSV du back-office (relatif à /api/v1), avec les filtres affichés. */
export function adminExportPath(
  kind: "subscriptions" | "payments",
  filters: Record<string, unknown>,
) {
  const query = new URLSearchParams();
  for (const [key, value] of Object.entries(filters)) {
    if (value && key !== "limit" && key !== "offset") query.set(key, String(value));
  }
  const suffix = query.toString();
  return `/admin/${kind}.csv${suffix ? `?${suffix}` : ""}`;
}

export type AdminOrganization = S["AdminOrganization"];
export type AdminUser = S["AdminUser"];
export type AdminUsers = S["AdminUsers"];
export type AdminAuditEntry = S["AdminAuditEntry"];
export type AdminUserFilters = {
  q?: string;
  kind?: "platform" | "inactive" | "no_mfa";
  limit?: number;
  offset?: number;
};
export type AdminAuditFilters = {
  action?: string;
  organization_id?: string;
  limit?: number;
  offset?: number;
};
export type UserAction = "deactivate" | "reactivate" | "sessions/revoke" | "mfa/reset";

export type LaunchSettings = S["LaunchSettings"];

export const adminApi = {
  /** Lancement gratuit : prix et paiements masqués partout, toutes les fonctions ouvertes. */
  launch: () => unwrap(client.GET("/api/v1/admin/launch")),
  updateLaunch: (free: boolean) => unwrap(client.PUT("/api/v1/admin/launch", { body: { free } })),
  /** Prix et crédits des options, fixés dans le back-office. */
  addons: () => unwrap(client.GET("/api/v1/admin/addons")),
  updateAddon: (addonId: string, body: AddonPricesInput) =>
    unwrap(
      client.PUT("/api/v1/admin/addons/{addon_id}", {
        params: { path: { addon_id: addonId } },
        body,
      }),
    ),
  organization: (orgId: string) =>
    unwrap(
      client.GET("/api/v1/admin/organizations/{org_id}", { params: { path: { org_id: orgId } } }),
    ),
  suspend: (orgId: string, reason: string) =>
    unwrap(
      client.POST("/api/v1/admin/organizations/{org_id}/suspend", {
        params: { path: { org_id: orgId } },
        body: { reason },
      }),
    ),
  reactivate: (orgId: string) =>
    unwrap(
      client.POST("/api/v1/admin/organizations/{org_id}/reactivate", {
        params: { path: { org_id: orgId } },
        body: { reason: "" },
      }),
    ),
  securityEvents: (userId: string) =>
    unwrap(
      client.GET("/api/v1/admin/users/{user_id}/security-events", {
        params: { path: { user_id: userId } },
      }),
    ),
  users: (filters: AdminUserFilters) =>
    unwrap(client.GET("/api/v1/admin/users", { params: { query: filters } })),
  userAction: (userId: string, action: UserAction, body: { reason: string; code?: string }) => {
    const path = { params: { path: { user_id: userId } }, body };
    switch (action) {
      case "deactivate":
        return unwrap(client.POST("/api/v1/admin/users/{user_id}/deactivate", path));
      case "reactivate":
        return unwrap(client.POST("/api/v1/admin/users/{user_id}/reactivate", path));
      case "sessions/revoke":
        return unwrap(client.POST("/api/v1/admin/users/{user_id}/sessions/revoke", path));
      case "mfa/reset":
        return unwrap(client.POST("/api/v1/admin/users/{user_id}/mfa/reset", path));
    }
  },
  audit: (filters: AdminAuditFilters) =>
    unwrap(client.GET("/api/v1/admin/audit", { params: { query: filters } })),
  subscriptions: (filters: AdminFilters) =>
    unwrap(client.GET("/api/v1/admin/subscriptions", { params: { query: filters } })),
  update: (orgId: string, body: AdminUpdate) =>
    unwrap(
      client.PATCH("/api/v1/admin/subscriptions/{org_id}", {
        params: { path: { org_id: orgId } },
        body,
      }),
    ),
  payments: (filters: AdminPaymentFilters) =>
    unwrap(client.GET("/api/v1/admin/payments", { params: { query: filters } })),
  confirm: (paymentId: string, note: string) =>
    unwrap(
      client.POST("/api/v1/admin/payments/{payment_id}/confirm", {
        params: { path: { payment_id: paymentId } },
        body: { note },
      }),
    ),
  refund: (paymentId: string, note: string, code?: string) =>
    unwrap(
      client.POST("/api/v1/admin/payments/{payment_id}/refund", {
        params: { path: { payment_id: paymentId } },
        body: { note, ...(code ? { code } : {}) },
      }),
    ),
  record: (orgId: string, body: AdminPaymentRecord) =>
    unwrap(
      client.POST("/api/v1/admin/subscriptions/{org_id}/payments", {
        params: { path: { org_id: orgId } },
        body,
      }),
    ),
  receiptPath: (paymentId: string) => `/admin/payments/${paymentId}/receipt.pdf`,
};
