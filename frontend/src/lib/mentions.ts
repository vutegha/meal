import type { AppNotification, CommentTarget, ProjectPerson } from "./api";

/** Écrire des commentaires et des tâches : tous les rôles sauf le lecteur. */
export const canWriteTasks = (role: string | undefined) => !!role && role !== "viewer";

/** Texte après un « @ » en cours de saisie, juste avant le curseur (« @Ma », « @Marie K »). */
export const TRIGGER = /(?:^|\s)@([\p{L}\p{N}'’.-]*(?: [\p{L}\p{N}'’.-]*)?)$/u;

const fold = (value: string) =>
  value
    .normalize("NFD")
    .replace(/\p{Diacritic}/gu, "")
    .toLowerCase();

/** Personnes proposées pour ce que l'on a tapé après « @ » : début du nom ou d'un mot du nom. */
export function suggest(people: ProjectPerson[], query: string): ProjectPerson[] {
  const q = fold(query.trim());
  return people
    .filter((p) => {
      const name = fold(p.full_name);
      return !q || name.startsWith(q) || name.split(/\s+/).some((w) => w.startsWith(q));
    })
    .slice(0, 8);
}

/** Personnes citées dans le texte (« @Prénom Nom »), dans l'ordre où elles apparaissent. */
export function mentionedIds(text: string, people: ProjectPerson[]): string[] {
  // Les noms les plus longs d'abord : « @Marie Kabila » ne compte pas aussi pour « @Marie ».
  const byLength = [...people].sort((a, b) => b.full_name.length - a.full_name.length);
  const found: { id: string; at: number }[] = [];
  let rest = text;
  for (const person of byLength) {
    const token = `@${person.full_name}`;
    const at = rest.indexOf(token);
    if (at >= 0) {
      found.push({ id: person.user_id, at });
      rest = rest.replaceAll(token, " ".repeat(token.length));
    }
  }
  return found.sort((a, b) => a.at - b.at).map((f) => f.id);
}

/** Activité ou tâche dont parle la notification : on peut la commenter d'ici. */
export function commentTarget(item: AppNotification): CommentTarget | null {
  if (!item.project_id || !item.entity_id) return null;
  if (
    item.kind.startsWith("activity_") ||
    (item.kind === "comment_added" && item.tab === "schedule")
  )
    return { activity_id: item.entity_id };
  if (
    item.kind === "task_assigned" ||
    item.kind === "task_done" ||
    (item.kind === "comment_added" && item.tab === "tasks")
  )
    return { task_id: item.entity_id };
  return null;
}
