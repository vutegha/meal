import type { Role } from "./api";

/**
 * Application mobile des agents de terrain (`vite build --mode agent`). Elle réutilise les
 * écrans du site ; ce module porte ce qui la distingue.
 */
export const AGENT_APP = import.meta.env.MODE === "agent";

/** Adresse du serveur. Vide sur le site : l'API est à la même adresse que la page. */
export const API_ORIGIN: string = AGENT_APP ? (import.meta.env.VITE_API_ORIGIN ?? "") : "";

/** Adresse du site web, pour ouvrir ce que l'application ne fait pas. */
export const SITE_ORIGIN: string = AGENT_APP
  ? (import.meta.env.VITE_SITE_ORIGIN ?? API_ORIGIN)
  : "";

/**
 * Rôle appliqué aux écrans de l'application : un administrateur, un chef de projet ou un
 * responsable MEAL y retrouve les écrans de l'agent de terrain, sans la conception ni la
 * gestion, qui restent sur le web. L'API garde les droits réels de la personne.
 */
export function agentRole(role: Role | undefined): Role | undefined {
  return role === "admin" || role === "project_manager" || role === "meal_officer"
    ? "field_agent"
    : role;
}
