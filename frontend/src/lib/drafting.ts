import type { Organization, Role } from "./api";
import { client, unwrap } from "./client";
import type { components } from "./schema.gen";

/** Rédaction de projets (option) : brouillons, sections et propositions, par le client généré
 * depuis l'OpenAPI. */

type S = components["schemas"];
export type Draft = S["DraftOut"];
export type DraftSummary = S["DraftSummary"];
export type DraftInput = S["DraftIn"];
export type DraftSection = S["DraftSectionOut"];
export type DraftVersion = S["DraftVersionOut"];
export type DraftLanguage = DraftInput["language"];
export const DRAFT_LANGUAGES: DraftLanguage[] = ["fr", "en"];

/** Fonction ouverte par l'option « Rédaction de projets » (le serveur fait foi, `ADDONS`). */
export const DRAFTING = "project_drafting";

/** L'espace a l'option : sans elle, les brouillons existants restent lisibles, rien ne s'écrit. */
export const hasDrafting = (org: Organization | undefined) =>
  !!org && org.features.includes(DRAFTING);

const can =
  (...roles: Role[]) =>
  (role: Role | undefined) =>
    !!role && roles.includes(role);

/** Droits du module (le serveur fait foi) : les agents de terrain n'y ont pas accès. */
export const draftingRights = {
  read: can("admin", "project_manager", "meal_officer", "finance", "viewer"),
  write: can("admin", "project_manager", "meal_officer"),
  validate: can("admin", "project_manager"),
};

const DRAFTS = "/api/v1/orgs/{org_id}/drafting/drafts";
const DRAFT = `${DRAFTS}/{draft_id}` as const;
const SECTION = `${DRAFT}/sections/{section_id}` as const;

const atDraft = (orgId: string, draftId: string) => ({ org_id: orgId, draft_id: draftId });
const atSection = (orgId: string, draftId: string, sectionId: string) => ({
  ...atDraft(orgId, draftId),
  section_id: sectionId,
});

export const draftingApi = {
  list: (orgId: string) => unwrap(client.GET(DRAFTS, { params: { path: { org_id: orgId } } })),
  create: (orgId: string, body: DraftInput) =>
    unwrap(client.POST(DRAFTS, { params: { path: { org_id: orgId } }, body })),
  get: (orgId: string, draftId: string) =>
    unwrap(client.GET(DRAFT, { params: { path: atDraft(orgId, draftId) } })),
  update: (orgId: string, draftId: string, body: DraftInput) =>
    unwrap(client.PUT(DRAFT, { params: { path: atDraft(orgId, draftId) }, body })),
  remove: (orgId: string, draftId: string) =>
    unwrap(client.DELETE(DRAFT, { params: { path: atDraft(orgId, draftId) } })).then(
      () => undefined,
    ),
  /** Lance la rédaction de la section par l'IA : renvoie la tâche à suivre. */
  generate: (orgId: string, draftId: string, sectionId: string, instructions: string) =>
    unwrap(
      client.POST(`${SECTION}/generate`, {
        params: { path: atSection(orgId, draftId, sectionId) },
        body: { instructions },
      }),
    ),
  /** Texte écrit ou corrigé à la main : il devient la proposition à valider. */
  propose: (orgId: string, draftId: string, sectionId: string, content: string) =>
    unwrap(
      client.PUT(`${SECTION}/proposal`, {
        params: { path: atSection(orgId, draftId, sectionId) },
        body: { content },
      }),
    ),
  accept: (orgId: string, draftId: string, sectionId: string) =>
    unwrap(
      client.POST(`${SECTION}/accept`, { params: { path: atSection(orgId, draftId, sectionId) } }),
    ),
  reject: (orgId: string, draftId: string, sectionId: string) =>
    unwrap(
      client.POST(`${SECTION}/reject`, { params: { path: atSection(orgId, draftId, sectionId) } }),
    ),
  versions: (orgId: string, draftId: string, sectionId: string) =>
    unwrap(
      client.GET(`${SECTION}/versions`, {
        params: { path: atSection(orgId, draftId, sectionId) },
      }),
    ),
};
