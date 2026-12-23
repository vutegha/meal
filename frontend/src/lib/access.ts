import type { ProjectTab } from "@/features/projects/tabs";

import type { Role } from "./api";

/** Ce qu'un rôle fait d'un élément du menu ou d'un onglet de projet.
 * - `edit` : consulter et modifier ;
 * - `read` : consulter seulement ;
 * - `entry` : ajouter des données (valeurs, dépenses, formulaires, plaintes) sans toucher à la
 *   planification ;
 * - absent : l'élément n'est pas montré.
 *
 * C'est de la navigation, pas de la sécurité : l'API applique ses propres contrôles de rôle et
 * reste le garde-fou. Cette table aligne ce que l'on montre sur ce que l'API autorise. */
export type Access = "edit" | "read" | "entry";

type Matrix = Partial<Record<Role, Access>>;

const ALL: Matrix = {
  admin: "read",
  project_manager: "read",
  meal_officer: "read",
  finance: "read",
  field_agent: "read",
  viewer: "read",
};

/** Pages de l'espace d'une organisation. */
export const ORG_PAGES = {
  myDay: {
    admin: "edit",
    project_manager: "edit",
    meal_officer: "edit",
    finance: "edit",
    field_agent: "edit",
    viewer: "edit",
  },
  fieldHome: { field_agent: "edit" },
  // Discussion de groupe : tout le monde lit et écrit, sauf le lecteur qui lit.
  chat: {
    admin: "edit",
    project_manager: "edit",
    meal_officer: "edit",
    finance: "edit",
    field_agent: "edit",
    viewer: "read",
  },
  commitments: {
    admin: "read",
    project_manager: "read",
    meal_officer: "read",
    finance: "read",
    field_agent: "read",
    viewer: "read",
  },
  // Timesheet mensuel : chacun le sien, l'équipe pour l'administrateur et le chef de projet.
  timesheet: ALL,
  projects: {
    admin: "edit",
    project_manager: "edit",
    meal_officer: "read",
    finance: "read",
    field_agent: "read",
    viewer: "read",
  },
  dashboard: {
    admin: "read",
    project_manager: "read",
    meal_officer: "read",
    finance: "read",
    viewer: "read",
  },
  lessons: { admin: "edit", project_manager: "edit", meal_officer: "edit", viewer: "read" },
  drafting: {
    admin: "edit",
    project_manager: "edit",
    meal_officer: "edit",
    finance: "read",
    viewer: "read",
  },
  templates: { admin: "edit", project_manager: "edit", meal_officer: "edit" },
  orgProfile: {
    admin: "edit",
    project_manager: "read",
    meal_officer: "read",
    finance: "read",
    field_agent: "read",
    viewer: "read",
  },
  members: { admin: "edit", project_manager: "read" },
  mail: { admin: "edit" },
  settings: { admin: "edit" },
  billing: { admin: "edit" },
  privacy: { admin: "edit" },
  dataApi: { admin: "edit" },
  sso: { admin: "edit" },
  audit: { admin: "read" },
} satisfies Record<string, Matrix>;

export type OrgPage = keyof typeof ORG_PAGES;

/** Groupes du menu latéral, dans l'ordre d'affichage. */
export const NAV_GROUPS: { key: string; pages: OrgPage[] }[] = [
  { key: "work", pages: ["myDay", "fieldHome", "chat", "commitments", "timesheet"] },
  { key: "steering", pages: ["projects", "dashboard"] },
  { key: "learning", pages: ["lessons"] },
  { key: "tools", pages: ["drafting"] },
  // Une seule entrée : profil, équipe, modèles, messagerie, réglages, abonnement, données et
  // journal y sont des onglets (ORG_SECTION).
  { key: "organization", pages: ["orgProfile"] },
];

/** Onglets de l'espace « Organisation », dans l'ordre d'affichage. */
export const ORG_SECTION: OrgPage[] = [
  "orgProfile",
  "members",
  "templates",
  "mail",
  "settings",
  "billing",
  "privacy",
  "dataApi",
  "sso",
  "audit",
];

/** Onglets d'un projet. */
export const PROJECT_TAB_ACCESS: Record<ProjectTab, Matrix> = {
  dashboard: ALL,
  // Liste des tâches de l'équipe : tout le monde écrit et confie des tâches, sauf le lecteur.
  tasks: {
    admin: "edit",
    project_manager: "edit",
    meal_officer: "edit",
    field_agent: "edit",
    finance: "edit",
    viewer: "read",
  },
  logframe: {
    admin: "edit",
    project_manager: "edit",
    meal_officer: "edit",
    finance: "read",
    viewer: "read",
  },
  schedule: {
    admin: "edit",
    project_manager: "edit",
    meal_officer: "edit",
    finance: "read",
    field_agent: "read",
    viewer: "read",
  },
  // Plan de suivi-évaluation : mêmes lecteurs que le cadre logique (API : app/api/meal_plan.py).
  mealPlan: {
    admin: "edit",
    project_manager: "edit",
    meal_officer: "edit",
    finance: "read",
    viewer: "read",
  },
  budget: { admin: "edit", project_manager: "edit", finance: "edit", viewer: "read" },
  indicators: {
    admin: "edit",
    project_manager: "edit",
    meal_officer: "edit",
    field_agent: "entry",
    viewer: "read",
  },
  tor: { admin: "edit", project_manager: "edit", meal_officer: "edit", finance: "read" },
  execution: {
    admin: "edit",
    project_manager: "edit",
    meal_officer: "edit",
    finance: "entry",
    field_agent: "entry",
    viewer: "read",
  },
  forms: { admin: "edit", project_manager: "edit", meal_officer: "edit", field_agent: "entry" },
  maps: { admin: "edit", project_manager: "edit", meal_officer: "edit" },
  reports: {
    admin: "edit",
    project_manager: "edit",
    meal_officer: "edit",
    finance: "read",
    viewer: "read",
  },
  feedback: {
    admin: "edit",
    project_manager: "edit",
    meal_officer: "edit",
    field_agent: "entry",
  },
  lessons: { admin: "edit", project_manager: "edit", meal_officer: "edit", viewer: "read" },
  timesheet: ALL,
  documents: { admin: "edit", project_manager: "edit", meal_officer: "edit" },
};

export const pageAccess = (page: OrgPage, role: Role | undefined): Access | undefined =>
  role ? (ORG_PAGES[page] as Matrix)[role] : undefined;

export const tabAccess = (tab: ProjectTab, role: Role | undefined): Access | undefined =>
  role ? PROJECT_TAB_ACCESS[tab][role] : undefined;

/** Page d'arrivée dans une organisation : l'agent de terrain commence par ses saisies. */
export const homePage = (role: Role | undefined): OrgPage =>
  role === "field_agent" ? "fieldHome" : "projects";
