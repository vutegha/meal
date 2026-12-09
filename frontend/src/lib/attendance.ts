import type { AttendanceItem, ParticipantCategory } from "./api";

const WORDS: Record<string, ParticipantCategory> = {
  f: "women",
  femme: "women",
  femmes: "women",
  woman: "women",
  women: "women",
  w: "women",
  h: "men",
  homme: "men",
  hommes: "men",
  m: "men",
  man: "men",
  men: "men",
  fille: "girls",
  filles: "girls",
  girl: "girls",
  girls: "girls",
  g: "boys",
  garcon: "boys",
  garçon: "boys",
  garcons: "boys",
  garçons: "boys",
  boy: "boys",
  boys: "boys",
};

const YES = new Set(["oui", "o", "yes", "y", "1", "x", "handicap", "h", "pvh"]);

/**
 * Liste collée depuis un tableur : « code ; catégorie ; handicap » par ligne (tabulation,
 * point-virgule ou virgule). Renvoie les lignes lues et les numéros des lignes illisibles.
 */
export function parseAttendance(text: string): { items: AttendanceItem[]; errors: number[] } {
  const items: AttendanceItem[] = [];
  const errors: number[] = [];
  text.split(/\r?\n/).forEach((line, index) => {
    if (!line.trim()) return;
    const [code = "", category = "", disability = ""] = line.split(/[\t;,]/).map((c) => c.trim());
    const kind = WORDS[category.toLowerCase()];
    if (!/^[A-Za-z0-9][A-Za-z0-9._/-]{0,39}$/.test(code) || !kind) {
      errors.push(index + 1);
      return;
    }
    items.push({
      code: code.toUpperCase(),
      category: kind,
      with_disability: YES.has(disability.toLowerCase()),
    });
  });
  return { items, errors };
}
