import { client, unwrap } from "./client";
import type { components } from "./schema.gen";

/** Services de conseil de l'éditeur, dans l'ordre où le site les présente. */
export const SERVICES = [
  "meal_system",
  "proposal_writing",
  "evaluation",
  "impact_study",
  "change_management",
  "training",
  "consulting",
] as const;

export type Service = components["schemas"]["ServiceRequestIn"]["service"];
export type ServiceRequestIn = components["schemas"]["ServiceRequestIn"];
export type ServiceRequest = components["schemas"]["ServiceRequestOut"];
export type RequestStatus = ServiceRequest["status"];
export const REQUEST_STATUSES: RequestStatus[] = ["new", "in_progress", "closed"];

/** Adresse de l'équipe, pour qui préfère écrire directement. */
export const SERVICES_EMAIL = "info@ledinitiatives.com";

export function isService(value: unknown): value is Service {
  return typeof value === "string" && [...SERVICES, "other"].includes(value);
}

const ADMIN = "/api/v1/admin/service-requests/{request_id}";

export const servicesApi = {
  request: (body: ServiceRequestIn) =>
    unwrap(client.POST("/api/v1/public/service-requests", { body })),
  list: (status?: RequestStatus) =>
    unwrap(client.GET("/api/v1/admin/service-requests", { params: { query: { status } } })),
  update: (id: string, body: { status?: RequestStatus; note?: string }) =>
    unwrap(client.PATCH(ADMIN, { params: { path: { request_id: id } }, body })),
  remove: (id: string) => unwrap(client.DELETE(ADMIN, { params: { path: { request_id: id } } })),
};
