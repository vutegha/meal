import type { AnswerValue, Condition, FieldType, FormField, FormLanguage, GeoPoint } from "./api";
import { sectionKey } from "./templates";

/** Photo prise pour une question « photo », gardée sur l'appareil jusqu'à l'envoi. */
export interface PhotoDraft {
  client_uuid: string;
  data: ArrayBuffer;
  type: string;
  filename: string;
  consent: boolean;
}

/** Entrées d'un groupe répété : une saisie par question du groupe. */
export interface RepeatDraft {
  entries: Record<string, Draft>[];
}

/** Saisie en cours d'une question : texte libre, cases cochées, oui/non, position, photo ou
 * entrées d'un groupe répété. */
export type Draft = string | string[] | boolean | GeoPoint | PhotoDraft | RepeatDraft | null;

export const isPhotoDraft = (draft: Draft | undefined): draft is PhotoDraft =>
  !!draft && typeof draft === "object" && !Array.isArray(draft) && "client_uuid" in draft;
export const isRepeatDraft = (draft: Draft | undefined): draft is RepeatDraft =>
  !!draft && typeof draft === "object" && !Array.isArray(draft) && "entries" in draft;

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
  // Questions d'un groupe répété : clés gardées si le groupe a déjà des réponses.
  const inner = (field: FormField, kept: boolean) =>
    field.type === "repeat"
      ? {
          fields: withKeys(
            field.fields ?? [],
            kept ? new Set((field.fields ?? []).map((f) => f.key)) : new Set(),
          ),
        }
      : { fields: [] };
  const keyed = fields.map((field) => {
    if (keep.has(field.key)) {
      return {
        ...field,
        options: withOptions(field.type) ? field.options : [],
        ...inner(field, true),
      };
    }
    const key = sectionKey(field.label || "question", taken);
    taken.push(key);
    renamed.set(field.key, key);
    return {
      ...field,
      key,
      options: withOptions(field.type) ? field.options : [],
      ...inner(field, false),
    };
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
  if (field.type === "repeat") return { entries: [] };
  if (field.type === "yesno" || field.type === "geopoint" || field.type === "photo") return null;
  return "";
}

/** Reprend des réponses enregistrées pour les corriger : l'inverse de `toAnswers`. */
export function toDrafts(
  fields: FormField[],
  answers: Record<string, AnswerValue>,
  photos: PhotoDraft[] = [],
): Record<string, Draft> {
  return Object.fromEntries(
    fields.map((field): [string, Draft] => {
      const value = answers[field.key];
      if (value === undefined || value === null) return [field.key, emptyDraft(field)];
      if (field.type === "photo") {
        const id = (value as { photo_client_uuid?: string }).photo_client_uuid;
        return [field.key, photos.find((p) => p.client_uuid === id) ?? null];
      }
      if (field.type === "repeat")
        return [
          field.key,
          {
            entries: (value as Record<string, AnswerValue>[]).map((entry) =>
              toDrafts(field.fields ?? [], entry, photos),
            ),
          },
        ];
      return [field.key, typeof value === "number" ? String(value) : (value as Draft)];
    }),
  );
}

export const emptyEntry = (field: FormField): Record<string, Draft> =>
  Object.fromEntries((field.fields ?? []).map((f) => [f.key, emptyDraft(f)]));

/** Photos à déposer avant la réponse (questions visibles seulement, groupes compris). */
export function collectPhotos(fields: FormField[], drafts: Record<string, Draft>): PhotoDraft[] {
  const answers = toAnswers(fields, drafts);
  const photos: PhotoDraft[] = [];
  for (const field of fields) {
    const draft = drafts[field.key];
    if (!isVisible(field, answers)) continue;
    if (isPhotoDraft(draft)) photos.push(draft);
    if (isRepeatDraft(draft))
      for (const entry of draft.entries) photos.push(...collectPhotos(field.fields ?? [], entry));
  }
  return photos;
}

/** Première question obligatoire laissée vide (choix multiples, position, photo, groupe). */
export function missingRequired(fields: FormField[], drafts: Record<string, Draft>): string | null {
  const answers = toAnswers(fields, drafts);
  for (const field of fields) {
    if (!isVisible(field, answers)) continue;
    const draft = drafts[field.key];
    if (field.type === "repeat" && isRepeatDraft(draft)) {
      if (field.required && draft.entries.length === 0) return field.label;
      if (field.min != null && draft.entries.length < field.min) return field.label;
      for (const entry of draft.entries) {
        const inner = missingRequired(field.fields ?? [], entry);
        if (inner) return `${field.label} : ${inner}`;
      }
      continue;
    }
    if (!field.required) continue;
    if (
      (field.type === "multiselect" && !(draft as string[]).length) ||
      ((field.type === "geopoint" || field.type === "photo") && !draft)
    )
      return field.label;
  }
  return null;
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
    if (isPhotoDraft(draft)) {
      answers[field.key] = { photo_client_uuid: draft.client_uuid };
    } else if (isRepeatDraft(draft)) {
      if (draft.entries.length)
        answers[field.key] = draft.entries.map((entry) => toAnswers(field.fields ?? [], entry));
    } else if (typeof draft === "object" && !Array.isArray(draft)) {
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
  if (typeof value === "object" && !Array.isArray(value) && "latitude" in value)
    return `${value.latitude}, ${value.longitude}`;
  if (typeof value === "object" && !Array.isArray(value)) return "📷";
  if (Array.isArray(value) && value.length && typeof value[0] === "object")
    return `${value.length} ×`;
  if (Array.isArray(value)) return value.join(", ");
  if (typeof value === "number") return new Intl.NumberFormat(locale).format(value);
  return value;
}

/** Même règle que le serveur (services/forms.py::_holds) pour une condition d'affichage. */
function holds(condition: Condition, answer: AnswerValue | undefined): boolean {
  if (condition.op === "answered") return answer !== undefined;
  if (answer === undefined) return condition.op === "not_equals";
  if (condition.op === "includes")
    return Array.isArray(answer) && (answer as unknown[]).includes(String(condition.value));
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

/** Langues proposées pour traduire un questionnaire, avec leur nom dans leur langue. */
export const FORM_LANGUAGES: { code: FormLanguage; name: string }[] = [
  { code: "fr", name: "Français" },
  { code: "en", name: "English" },
  { code: "sw", name: "Kiswahili" },
  { code: "ln", name: "Lingála" },
  { code: "pt", name: "Português" },
];

/** Langues dans lesquelles au moins une question du formulaire est traduite. */
export function formLanguages(fields: FormField[]): FormLanguage[] {
  const found = new Set<FormLanguage>();
  const visit = (list: FormField[]) =>
    list.forEach((f) => {
      Object.keys(f.translations ?? {}).forEach((l) => found.add(l as FormLanguage));
      visit(f.fields ?? []);
    });
  visit(fields);
  return FORM_LANGUAGES.map((l) => l.code).filter((code) => found.has(code));
}

/** Ce qui est affiché à l'enquêteur dans la langue choisie, avec repli sur l'original. Les
 * valeurs enregistrées restent les choix d'origine. */
export function shownText(field: FormField, lang: FormLanguage | null) {
  const tr = lang ? field.translations?.[lang] : undefined;
  return {
    label: tr?.label || field.label,
    hint: tr?.hint || field.hint,
    option: (index: number) => tr?.options?.[index] || field.options[index],
  };
}
