/** Couleurs et formes des cartes (palette vérifiée : daltonisme, contraste). */

// Rampe séquentielle (bleu, du clair au foncé) : une teinte, la plus claire proche de zéro.
export const SEQUENTIAL = [
  "#cce3fd",
  "#9dc8f7",
  "#6aabf1",
  "#338ced",
  "#2370cd",
  "#1757ac",
  "#0e3d7e",
];
// Catégories des points : trois teintes validées entre elles (daltonisme compris), chacune avec
// sa forme ; « Autres » en gris. Jamais de couleur réutilisée.
export const CATEGORY_COLORS = ["#f47230", "#00b894", "#6a4ce2"];
export const OTHER_COLOR = "#8a8f98";
export const SHAPES = ["circle", "square", "triangle", "diamond"] as const;
export const NO_DATA = "#eef0f2";

export function classColors(count: number): string[] {
  if (count <= 1) return [SEQUENTIAL[3]];
  // Étapes réparties sur la rampe, du clair au foncé.
  return Array.from(
    { length: count },
    (_, i) => SEQUENTIAL[Math.round((i * (SEQUENTIAL.length - 1)) / (count - 1))],
  );
}

export function categoryStyle(index: number, label: string, other: string) {
  const isOther = label === other;
  return {
    color: isOther ? OTHER_COLOR : (CATEGORY_COLORS[index] ?? OTHER_COLOR),
    shape: SHAPES[isOther ? 3 : Math.min(index, 2)],
  };
}
