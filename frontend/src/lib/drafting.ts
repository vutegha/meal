import { queryOptions } from "@tanstack/react-query";

import { ApiError } from "./api";
import { client, unwrap } from "./client";
import { can } from "./permissions";
import type { components } from "./schema.gen";

/** Module Rédaction de projets (option) : brouillons par sections, rédigés avec l'IA. */

type S = components["schemas"];
export type Draft = S["DraftOut"];
export type DraftSummary = S["DraftSummary"];
export type DraftIn = S["DraftIn"];
export type DraftUpdate = S["DraftUpdate"];
export type DraftKind = S["DraftIn"]["kind"];
export type DraftSection = S["DraftSectionOut"];
export type SectionState = S["DraftSectionOut"]["state"];
export type SectionVersion = S["SectionVersionOut"];

export const DRAFTING = "project_drafting";
/** 402 : l'option n'est pas active (et l'espace n'a aucun brouillon à consulter). */
export const isLocked = (error: unknown) => error instanceof ApiError && error.status === 402;
export const DRAFT_KINDS: DraftKind[] = ["proposal", "concept_note"];
export const SECTION_TONE = {
  to_write: "neutral",
  proposed: "warning",
  validated: "success",
} as const;

/** Droits du module (ticket #21) : le chargé MEAL rédige, les responsables valident. */
export const draftingRights = {
  read: can("admin", "project_manager", "meal_officer", "finance", "viewer"),
  write: can("admin", "project_manager", "meal_officer"),
  validate: can("admin", "project_manager"),
};

const BASE = "/api/v1/orgs/{org_id}/drafting/drafts";
const DRAFT = `${BASE}/{draft_id}` as const;
const SECTION = `${DRAFT}/sections/{key}` as const;
const draftPath = (orgId: string, draftId: string) => ({
  path: { org_id: orgId, draft_id: draftId },
});
const sectionPath = (orgId: string, draftId: string, key: string) => ({
  path: { org_id: orgId, draft_id: draftId, key },
});

export const draftingApi = {
  list: (orgId: string) => unwrap(client.GET(BASE, { params: { path: { org_id: orgId } } })),
  create: (orgId: string, body: DraftIn) =>
    unwrap(client.POST(BASE, { params: { path: { org_id: orgId } }, body })),
  get: (orgId: string, draftId: string) =>
    unwrap(client.GET(DRAFT, { params: draftPath(orgId, draftId) })),
  update: (orgId: string, draftId: string, body: DraftUpdate) =>
    unwrap(client.PATCH(DRAFT, { params: draftPath(orgId, draftId), body })),
  remove: (orgId: string, draftId: string) =>
    unwrap(client.DELETE(DRAFT, { params: draftPath(orgId, draftId) })),
  write: (orgId: string, draftId: string, key: string, instructions: string) =>
    unwrap(
      client.POST(`${SECTION}/write`, {
        params: sectionPath(orgId, draftId, key),
        body: { instructions },
      }),
    ),
  accept: (orgId: string, draftId: string, key: string, content?: string) =>
    unwrap(
      client.POST(`${SECTION}/accept`, {
        params: sectionPath(orgId, draftId, key),
        body: { content: content ?? null },
      }),
    ),
  reject: (orgId: string, draftId: string, key: string) =>
    unwrap(client.POST(`${SECTION}/reject`, { params: sectionPath(orgId, draftId, key) })),
  save: (orgId: string, draftId: string, key: string, content: string) =>
    unwrap(client.PUT(SECTION, { params: sectionPath(orgId, draftId, key), body: { content } })),
  versions: (orgId: string, draftId: string, key: string) =>
    unwrap(client.GET(`${SECTION}/versions`, { params: sectionPath(orgId, draftId, key) })),
};

export const draftsQuery = (orgId: string) =>
  queryOptions({
    queryKey: ["orgs", orgId, "drafts"],
    queryFn: () => draftingApi.list(orgId),
    retry: false,
  });

export const draftQuery = (orgId: string, draftId: string) =>
  queryOptions({
    queryKey: ["orgs", orgId, "drafts", draftId],
    queryFn: () => draftingApi.get(orgId, draftId),
    retry: false,
  });

export const sectionVersionsQuery = (orgId: string, draftId: string, key: string) =>
  queryOptions({
    queryKey: ["orgs", orgId, "drafts", draftId, "versions", key],
    queryFn: () => draftingApi.versions(orgId, draftId, key),
  });
