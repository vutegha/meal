import { client, unwrap } from "./client";
import type { components } from "./schema.gen";

/** Back-office : messagerie de la plateforme (WhatsApp par défaut, SMS, e-mail). */
export type MessagingOverview = components["schemas"]["MessagingOverview"];
export type MessagingSettings = components["schemas"]["MessagingSettingsIO"];
export type MessagingCheck = components["schemas"]["MessagingCheck"];
export type MessagingTestIn = components["schemas"]["MessagingTestIn"];

export const messagingApi = {
  overview: () => unwrap(client.GET("/api/v1/admin/messaging")),
  save: (body: MessagingSettings) =>
    unwrap(client.PUT("/api/v1/admin/messaging/settings", { body })),
  check: () => unwrap(client.POST("/api/v1/admin/messaging/check")),
  test: (body: MessagingTestIn) => unwrap(client.POST("/api/v1/admin/messaging/test", { body })),
};
