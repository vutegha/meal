import type { InfiniteData } from "@tanstack/react-query";

import type { ChatMessage, ChatPage } from "./api";

/** Messages d'affilée d'une même personne, sous un seul nom. */
export interface ChatGroup {
  authorId: string | null;
  authorName: string | null;
  messages: ChatMessage[];
}

export interface ChatDay {
  /** Jour local (AAAA-MM-JJ). */
  day: string;
  groups: ChatGroup[];
}

const GROUP_MS = 5 * 60_000;

const localDay = (iso: string) => {
  const d = new Date(iso);
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
};

/** Pages reçues de la plus récente à la plus ancienne, remises dans l'ordre et sans doublon (un
 * message posté pendant la lecture décale les pages). */
export function flatten(data: InfiniteData<ChatPage> | undefined): ChatMessage[] {
  const seen = new Set<string>();
  return [...(data?.pages ?? [])]
    .reverse()
    .flatMap((page) => page.items)
    .filter((m) => !seen.has(m.id) && !!seen.add(m.id));
}

/** Par jour, puis par personne tant que ses messages se suivent à moins de cinq minutes. Le
 * repère « Nouveaux messages » (`firstNewId`) ouvre toujours un nouveau groupe. */
export function byDay(messages: ChatMessage[], firstNewId?: string | null): ChatDay[] {
  const days: ChatDay[] = [];
  for (const message of messages) {
    const day = localDay(message.created_at);
    let current = days.at(-1);
    if (current?.day !== day) {
      current = { day, groups: [] };
      days.push(current);
    }
    const group = current.groups.at(-1);
    const last = group?.messages.at(-1);
    if (
      group &&
      last &&
      message.id !== firstNewId &&
      group.authorId === message.author_id &&
      Date.parse(message.created_at) - Date.parse(last.created_at) < GROUP_MS
    )
      group.messages.push(message);
    else
      current.groups.push({
        authorId: message.author_id,
        authorName: message.author_name,
        messages: [message],
      });
  }
  return days;
}

/** Premier message des autres après la dernière lecture (`from`) et jusqu'à l'ouverture (`to`).
 * Dates du serveur, toutes au même format : elles se comparent telles quelles, à la microseconde. */
export const firstNew = (
  messages: ChatMessage[],
  from: string,
  to: string,
  me: string,
): string | null =>
  messages.find((m) => m.author_id !== me && m.created_at > from && m.created_at <= to)?.id ?? null;

/** Texte découpé en adresses web (http, https) et le reste ; la ponctuation finale reste hors du
 * lien. */
export function splitLinks(text: string): { text: string; href?: string }[] {
  const parts: { text: string; href?: string }[] = [];
  let at = 0;
  for (const match of text.matchAll(/https?:\/\/[^\s<>"]+/gi)) {
    const url = match[0].replace(/[.,;:!?)\]»'’]+$/u, "");
    if (!URL.canParse(url)) continue;
    if (match.index > at) parts.push({ text: text.slice(at, match.index) });
    parts.push({ text: url, href: url });
    at = match.index + url.length;
  }
  if (at < text.length) parts.push({ text: text.slice(at) });
  return parts;
}
