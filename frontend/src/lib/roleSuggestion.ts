import type { Role } from "./api";

/** Mots de la fonction (sans accents, en minuscules) qui orientent vers un rôle. L'ordre compte :
 * « Coordinateur MEAL » relève du suivi-évaluation avant la coordination, « Directeur financier »
 * des finances avant la direction. */
const RULES: { role: Role; words: RegExp }[] = [
  {
    role: "meal_officer",
    words:
      /\b(meal|m&e|s&e|suivi|evaluation|monitoring|redevabilite|accountability|apprentissage|learning|gestion de l'information|information management)\b/,
  },
  {
    role: "finance",
    words: /\b(financ\w*|compta\w*|comptable|tresor\w*|budget\w*|accountant|caissier|caissiere)\b/,
  },
  {
    role: "project_manager",
    words:
      /\b(chef de projet|chef de programme|chef de mission|gestionnaire de projet|responsable de projet|responsable de programme|coordinat\w*|coordonnat\w*|project manager|program\w* manager|team lead\w*)\b/,
  },
  {
    role: "admin",
    words:
      /\b(directeur|directrice|director|representant\w*|administrat\w*|secretaire executi\w*|executive)\b/,
  },
  {
    role: "field_agent",
    words:
      /\b(agent|animat\w*|enqueteu\w*|enumerat\w*|superviseu\w*|terrain|field|mobilisat\w*|facilitat\w*|relais|volontaire|technicien\w*)\b/,
  },
  {
    role: "viewer",
    words:
      /\b(bailleur|donateur|donor|partenaire|partner|consultant\w*|stagiaire|observat\w*|auditeur|auditrice)\b/,
  },
];

const normalize = (text: string) =>
  text.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase().replace(/[-_/]/g, " ");

/** Rôle que Trasséo propose d'après la fonction d'un membre, ou null si rien ne l'indique. */
export function suggestRole(jobTitle: string | null | undefined): Role | null {
  if (!jobTitle?.trim()) return null;
  const title = normalize(jobTitle);
  return RULES.find((rule) => rule.words.test(title))?.role ?? null;
}
