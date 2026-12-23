import type { IconName } from "@/components/icons";
import type { ProjectTab } from "@/features/projects/tabs";

/** Ce que l'application montre d'un projet, dans l'ordre d'usage sur le terrain. Le reste
 * (cadre logique, budget, TdR, rapports…) se fait sur le web. */
export const AGENT_TABS = [
  "execution",
  "forms",
  "indicators",
  "feedback",
  "schedule",
  "tasks",
] as const satisfies readonly ProjectTab[];
export type AgentTab = (typeof AGENT_TABS)[number];

export const isAgentTab = (tab: string): tab is AgentTab =>
  (AGENT_TABS as readonly string[]).includes(tab);

/** Onglets où l'on saisit : raccourcis de l'écran « Saisir ». */
export const CAPTURE_TABS: readonly AgentTab[] = ["execution", "forms", "indicators", "feedback"];

export const TAB_ICONS: Record<AgentTab, IconName> = {
  execution: "play",
  forms: "clipboard",
  indicators: "chart",
  feedback: "comment",
  schedule: "calendar",
  tasks: "check",
};
