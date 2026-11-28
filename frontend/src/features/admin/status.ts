/** États d'un abonnement et leur couleur dans le back-office. */
export const STATUSES = ["trialing", "active", "canceled", "expired"] as const;
export const STATUS_TONE = {
  trialing: "info",
  active: "success",
  canceled: "warning",
  expired: "danger",
} as const;
