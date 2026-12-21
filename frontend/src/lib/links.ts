import type { ExecutionLinkInput } from "./api";

/** Adresse saisie sans protocole (« drive.google.com/… ») : https ajouté. Renvoie null si ce
 * n'est pas une adresse web (javascript:, mailto:, texte libre…). */
export function webAddress(value: string): string | null {
  let text = value.trim();
  if (!text) return null;
  if (!/^[a-z][a-z0-9+.-]*:(?!\d)/i.test(text)) text = `https://${text.replace(/^\/\//, "")}`;
  try {
    const url = new URL(text);
    if (!["http:", "https:"].includes(url.protocol) || !url.hostname.includes(".")) return null;
    if (/\s/.test(text)) return null;
    return text;
  } catch {
    return null;
  }
}

/** Lignes d'un champ « un lien par ligne » ; numéro de la première ligne invalide sinon. */
export function parseLinks(text: string): { links: ExecutionLinkInput[]; invalidLine?: number } {
  const links: ExecutionLinkInput[] = [];
  const lines = text.split("\n");
  for (let index = 0; index < lines.length; index++) {
    if (!lines[index].trim()) continue;
    const url = webAddress(lines[index]);
    if (!url) return { links, invalidLine: index + 1 };
    if (!links.some((l) => l.url === url)) links.push({ url });
  }
  return { links };
}
