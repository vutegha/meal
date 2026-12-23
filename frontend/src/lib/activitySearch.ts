/** Recherche d'une activité par son titre, son code ou son numéro de référence. */

export interface Searchable {
  code: string;
  title: string;
}

/** Minuscules, sans accents ni ponctuation superflue : « Évaluer » trouve « evaluer ». */
export function normalize(text: string): string {
  return text
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase()
    .replace(/[’']/g, " ")
    .trim();
}

/** Code sans lettres ni séparateurs : « A1.1.2 », « 1.1.2 » et « A 1-1-2 » se valent. */
function digits(code: string): string {
  return code.replace(/[^0-9]+/g, ".").replace(/^\.|\.$/g, "");
}

/** Vrai si chaque mot cherché figure dans le code ou le titre de l'activité. */
export function matchesActivity(item: Searchable, query: string): boolean {
  const words = normalize(query).split(/\s+/).filter(Boolean);
  if (!words.length) return true;
  const haystack = normalize(`${item.code} ${item.title}`);
  const ref = digits(item.code);
  return words.every((word) => {
    if (haystack.includes(word)) return true;
    const number = digits(word);
    return number !== "" && /\d/.test(word) && ref.startsWith(number);
  });
}

/** Filtre en gardant l'ordre ; les activités dont le code commence par la recherche d'abord. */
export function searchActivities<T extends Searchable>(items: T[], query: string): T[] {
  const found = items.filter((item) => matchesActivity(item, query));
  const number = digits(query.trim());
  if (!number || !/\d/.test(query)) return found;
  const first = found.filter((item) => digits(item.code).startsWith(number));
  return [...first, ...found.filter((item) => !first.includes(item))];
}

interface TreeNode extends Searchable {
  children: TreeNode[];
}

/** Arbre réduit aux éléments trouvés : un élément trouvé garde tout ce qu'il contient, ses
 * parents restent affichés pour le situer. */
export function searchTree<T extends TreeNode>(nodes: T[], query: string): T[] {
  if (!query.trim()) return nodes;
  return nodes.flatMap((node) => {
    if (matchesActivity(node, query)) return [node];
    const children = searchTree(node.children as T[], query);
    return children.length ? [{ ...node, children }] : [];
  });
}
