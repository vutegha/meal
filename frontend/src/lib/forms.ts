import type { AnswerValue, Condition, FieldType, FormField, GeoPoint } from "./api";
import { sectionKey } from "./templates";

/** Saisie en cours d'une question : texte libre, cases cochées, oui/non ou position. */
export type Draft = string | string[] | boolean | GeoPoint | null;

export const withOptions = (type: FieldType) => type === "select" || type === "multiselect";

export function blankField(taken: string[], label = ""): FormField {
  return {
    key: sectionKey(label || "question", taken),
    label,
    type: "text",
    required: false,
    options: [],
    hint: "",
    personal: false,
  };
}

/** Clés stables pour les questions : dérivées du libellé, sans doublon. */
/**
 * Clés des questions dérivées des libellés. `keep` : clés des questions qui ont déjà des
 * réponses (formulaire versionné) ; elles ne changent plus, les nouvelles questions en reçoivent
 * une libre.
 */
export function withKeys(fields: FormField[], keep: Set<string> = new Set()): FormField[] {
  const taken: string[] = fields.filter((f) => keep.has(f.key)).map((f) => f.key);
  const renamed = new Map<string, string>();
  const keyed = fields.map((field) => {
    if (keep.has(field.key)) {
      return { ...field, options: withOptions(field.type) ? field.options : [] };
    }
    const key = sectionKey(field.label || "question", taken);
    taken.push(key);
    renamed.set(field.key, key);
    return { ...field, key, options: withOptions(field.type) ? field.options : [] };
  });
  // Les conditions suivent la question visée quand sa clé change avec son libellé.
  return keyed.map((field) =>
    field.show_if?.length
      ? {
          ...field,
          show_if: field.show_if.map((c) => ({ ...c, key: renamed.get(c.key) ?? c.key })),
        }
      : field,
  );
}

export function emptyDraft(field: FormField): Draft {
  if (field.type === "multiselect") return [];
  if (field.type === "yesno" || field.type === "geopoint") return null;
  return "";
}

/** Réponses à envoyer : les questions laissées vides sont omises. */
export function toAnswers(
  fields: FormField[],
  drafts: Record<string, Draft>,
): Record<string, AnswerValue> {
  const answers: Record<string, AnswerValue> = {};
  for (const field of fields) {
    const draft = drafts[field.key];
    if (draft === null || draft === undefined || field.type === "note") continue;
    // Question masquée par sa condition : rien n'est envoyé.
    if (!isVisible(field, answers)) continue;
    if (typeof draft === "object" && !Array.isArray(draft)) {
      answers[field.key] = draft;
    } else if (Array.isArray(draft)) {
      if (draft.length) answers[field.key] = field.options.filter((o) => draft.includes(o));
    } else if (typeof draft === "boolean") {
      answers[field.key] = draft;
    } else if (draft.trim()) {
      const text = draft.trim();
      const number = Number(text.replace(",", "."));
      answers[field.key] =
        (field.type === "number" || field.type === "integer") && !Number.isNaN(number)
          ? number
          : text;
    }
  }
  return answers;
}

export function formatAnswer(
  value: AnswerValue | undefined,
  yesNo: { yes: string; no: string },
  locale: string,
): string {
  if (value === undefined) return "";
  if (typeof value === "boolean") return value ? yesNo.yes : yesNo.no;
  if (typeof value === "object" && !Array.isArray(value))
    return `${value.latitude}, ${value.longitude}`;
  if (Array.isArray(value)) return value.join(", ");
  if (typeof value === "number") return new Intl.NumberFormat(locale).format(value);
  return value;
}

/** Même règle que le serveur (services/forms.py::_holds) pour une condition d'affichage. */
function holds(condition: Condition, answer: AnswerValue | undefined): boolean {
  if (condition.op === "answered") return answer !== undefined;
  if (answer === undefined) return condition.op === "not_equals";
  if (condition.op === "includes")
    return Array.isArray(answer) && answer.includes(String(condition.value));
  if (condition.op === "gt" || condition.op === "lt") {
    const left = Number(answer);
    const right = Number(condition.value);
    if (Number.isNaN(left) || Number.isNaN(right)) return false;
    return condition.op === "gt" ? left > right : left < right;
  }
  const same =
    answer === condition.value ||
    (Array.isArray(answer) && answer.length === 1 && answer[0] === condition.value);
  return condition.op === "equals" ? same : !same;
}

/** La question s'affiche-t-elle, vu les réponses déjà données ? */
export function isVisible(field: FormField, answers: Record<string, AnswerValue>): boolean {
  return (field.show_if ?? []).every((c) => holds(c, answers[c.key]));
}
