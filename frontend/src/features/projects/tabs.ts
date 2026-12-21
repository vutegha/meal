import type { Feature } from "@/lib/billing";

export const PROJECT_TABS = [
  "dashboard",
  "tasks",
  "logframe",
  "schedule",
  "mealPlan",
  "budget",
  "indicators",
  "tor",
  "execution",
  "forms",
  "maps",
  "reports",
  "feedback",
  "lessons",
  "timesheet",
  "documents",
] as const;
export type ProjectTab = (typeof PROJECT_TABS)[number];

/** Regroupement des onglets dans le menu vertical du projet. */
export const TAB_GROUPS: { key: string; tabs: ProjectTab[] }[] = [
  { key: "overview", tabs: ["dashboard", "tasks"] },
  { key: "plan", tabs: ["logframe", "schedule", "mealPlan", "budget", "tor"] },
  { key: "follow", tabs: ["execution", "indicators", "forms", "maps"] },
  { key: "account", tabs: ["reports", "timesheet", "feedback", "lessons"] },
  { key: "sources", tabs: ["documents"] },
];

/** Onglets ouverts par une formule supérieure : visibles, avec un cadenas, et une invitation à
 * changer de formule à la place du contenu. */
export const TAB_FEATURES: Partial<Record<ProjectTab, Feature>> = {
  forms: "forms",
  maps: "forms",
  reports: "periodic_reports",
};
