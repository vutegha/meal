/**
 * Découpage d'un texte juridique écrit dans un Markdown réduit : titres `#` à `###`, paragraphes,
 * listes `- ` et `1. `, tableaux simples, `**gras**`, liens `[texte](/chemin)` et passages
 * `[à compléter]`, surlignés tant qu'ils restent dans le texte. Les textes viennent du dépôt,
 * jamais d'un utilisateur : pas d'HTML brut, donc rien à assainir.
 */

export type Block =
  | { kind: "heading"; level: 1 | 2 | 3; text: string }
  | { kind: "paragraph"; text: string }
  | { kind: "list"; ordered: boolean; items: string[] }
  | { kind: "table"; head: string[]; rows: string[][] };

const cells = (line: string) =>
  line
    .trim()
    .replace(/^\||\|$/g, "")
    .split("|")
    .map((c) => c.trim());

export function parseBlocks(source: string): Block[] {
  const blocks: Block[] = [];
  const lines = source.replace(/\r\n/g, "\n").split("\n");
  let i = 0;
  while (i < lines.length) {
    const line = lines[i];
    const trimmed = line.trim();
    if (!trimmed || trimmed === "---") {
      i++;
      continue;
    }
    const heading = /^(#{1,3})\s+(.*)$/.exec(trimmed);
    if (heading) {
      blocks.push({
        kind: "heading",
        level: heading[1].length as 1 | 2 | 3,
        text: heading[2],
      });
      i++;
      continue;
    }
    if (trimmed.startsWith("|")) {
      const rows: string[][] = [];
      while (i < lines.length && lines[i].trim().startsWith("|")) {
        if (!/^\|[\s:|-]+\|$/.test(lines[i].trim())) rows.push(cells(lines[i]));
        i++;
      }
      blocks.push({ kind: "table", head: rows[0] ?? [], rows: rows.slice(1) });
      continue;
    }
    const item = /^(-|\d+\.)\s+/;
    if (item.test(trimmed)) {
      const ordered = !trimmed.startsWith("-");
      const items: string[] = [];
      while (i < lines.length && lines[i].trim()) {
        const current = lines[i].trim();
        if (item.test(current)) items.push(current.replace(item, ""));
        else items[items.length - 1] += ` ${current}`;
        i++;
      }
      blocks.push({ kind: "list", ordered, items });
      continue;
    }
    const text: string[] = [];
    while (
      i < lines.length &&
      lines[i].trim() &&
      !/^(#{1,3}\s|\||-\s|\d+\.\s)/.test(lines[i].trim())
    ) {
      text.push(lines[i].trim());
      i++;
    }
    blocks.push({ kind: "paragraph", text: text.join(" ") });
  }
  return blocks;
}
