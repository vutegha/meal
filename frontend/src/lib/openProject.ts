import { useSyncExternalStore } from "react";

/** Projet ouvert dans l'espace : tant qu'il l'est, les pages de l'espace (Ma journée, Mes
 * saisies, Leçons apprises, Timesheet) ne montrent que ce projet. Le tableau de bord garde tous
 * les projets, avec son propre filtre. Gardé dans l'onglet du navigateur (sessionStorage). */
export interface OpenProject {
  id: string;
  code: string;
  title: string;
}

const key = (orgId: string) => `trasseo.openProject.${orgId}`;
const listeners = new Set<() => void>();
const emit = () => listeners.forEach((listener) => listener());

function read(orgId: string): string | null {
  try {
    return sessionStorage.getItem(key(orgId));
  } catch {
    return null;
  }
}

export function setOpenProject(orgId: string, project: OpenProject | null): void {
  const value = project
    ? JSON.stringify({ id: project.id, code: project.code, title: project.title })
    : null;
  if (read(orgId) === value) return;
  try {
    if (value) sessionStorage.setItem(key(orgId), value);
    else sessionStorage.removeItem(key(orgId));
  } catch {
    // Stockage indisponible (navigation privée stricte) : pas de projet ouvert retenu.
  }
  emit();
}

const subscribe = (listener: () => void) => {
  listeners.add(listener);
  return () => listeners.delete(listener);
};

export function useOpenProject(orgId: string): OpenProject | null {
  const raw = useSyncExternalStore(
    subscribe,
    () => read(orgId),
    () => null,
  );
  if (!raw) return null;
  try {
    return JSON.parse(raw) as OpenProject;
  } catch {
    return null;
  }
}
