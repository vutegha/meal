import { request } from "./api";
import type { components } from "./schema.gen";

/** Cartes multicouches d'un projet et limites administratives de l'organisation. */

type S = components["schemas"];
export type MapConfig = S["MapConfig"];
export type ZoneLayer = S["ZoneLayer"];
export type PointLayer = S["PointLayer"];
export type ProjectMap = S["MapOut"];
export type MapRender = S["MapRender"];
export type MapFilters = S["RenderFilters"];
export type Boundary = S["BoundaryOut"];
export type BoundaryUpload = S["BoundaryUpload"];
export type Measure = ZoneLayer["measure"];

const json = (method: string, body: unknown): RequestInit => ({
  method,
  body: JSON.stringify(body),
});

const maps = (orgId: string, projectId: string) => `/orgs/${orgId}/projects/${projectId}/maps`;

export const mapsApi = {
  list: (orgId: string, projectId: string) => request<ProjectMap[]>(maps(orgId, projectId)),
  create: (orgId: string, projectId: string, body: Omit<ProjectMap, "id" | "created_at">) =>
    request<ProjectMap>(maps(orgId, projectId), json("POST", body)),
  update: (
    orgId: string,
    projectId: string,
    id: string,
    body: Omit<ProjectMap, "id" | "created_at">,
  ) => request<ProjectMap>(`${maps(orgId, projectId)}/${id}`, json("PUT", body)),
  remove: (orgId: string, projectId: string, id: string) =>
    request<void>(`${maps(orgId, projectId)}/${id}`, { method: "DELETE" }),
  render: (orgId: string, projectId: string, config: MapConfig, filters: MapFilters) =>
    request<MapRender>(`${maps(orgId, projectId)}/render`, json("POST", { config, filters })),
  boundaries: (orgId: string) => request<Boundary[]>(`/orgs/${orgId}/map-boundaries`),
  uploadBoundaries: (orgId: string, file: File, name: string, source = "") => {
    const body = new FormData();
    body.append("file", file);
    body.append("name", name);
    body.append("source", source);
    return request<BoundaryUpload>(`/orgs/${orgId}/map-boundaries`, { method: "POST", body });
  },
  removeBoundaries: (orgId: string, id: string) =>
    request<void>(`/orgs/${orgId}/map-boundaries/${id}`, { method: "DELETE" }),
};
