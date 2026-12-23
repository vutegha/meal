import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useNavigate, useSearch } from "@tanstack/react-router";
import { type FormEvent, type ReactNode, useEffect, useMemo, useState } from "react";
import { useTranslation } from "react-i18next";

import { ActivityPicker } from "@/components/ActivityPicker";
import { Badge, Button, Card, ErrorText, Field, Select } from "@/components/ui";
import { useCurrentOrg } from "@/features/orgs/useCurrentOrg";
import {
  type AnswerValue,
  type CollectionForm,
  type Condition,
  type ConditionOp,
  download,
  FIELD_TYPES,
  type FieldSummary,
  type FieldType,
  type FormField,
  type FormInput,
  type FormLanguage,
  type FormStatus,
  type GeoPoint,
  koboApi,
  type KoboPull,
  type ReviewStatus,
  type Submission,
} from "@/lib/api";
import { flattenTree, formatDateTime } from "@/lib/format";
import {
  blankField,
  collectPhotos,
  type Draft,
  emptyEntry,
  FORM_LANGUAGES,
  formatAnswer,
  formLanguages,
  isPhotoDraft,
  isRepeatDraft,
  isVisible,
  missingRequired,
  type PhotoDraft,
  shownText,
  toAnswers,
  toDrafts,
  withKeys,
  withOptions,
} from "@/lib/forms";
import { preparePhoto } from "@/lib/media";
import {
  discard,
  newId,
  type PendingSubmission,
  queueSubmission,
  syncOutbox,
  usePending,
} from "@/lib/outbox";
import { permissions } from "@/lib/permissions";
import {
  formQuery,
  formsQuery,
  formSummaryQuery,
  logframeQuery,
  submissionsQuery,
} from "@/lib/queries";
import { move } from "@/lib/templates";
import { useOnline } from "@/lib/useOnline";

import { FormPhotoThumb } from "./FormPhotoThumb";
import { FormTranslations } from "./FormTranslations";
import { useInvalidateProject } from "./useInvalidateProject";
import { formsApi } from "@/lib/formsApi";

const statusTones = { draft: "neutral", published: "success", closed: "warning" } as const;

function FormStatusBadge({ status }: { status: FormStatus }) {
  const { t } = useTranslation();
  return <Badge tone={statusTones[status]}>{t(`forms.status.${status}`)}</Badge>;
}

function useActivities(orgId: string, projectId: string) {
  const logframe = useQuery(logframeQuery(orgId, projectId));
  return flattenTree(logframe.data ?? []).filter(
    (n) => n.level === "activity" || n.level === "sub_activity",
  );
}

// --- Conception ---------------------------------------------------------------------------

const NUMERIC = new Set<FieldType>(["number", "integer"]);

function ConditionEditor({
  field,
  earlier,
  onChange,
}: {
  field: FormField;
  earlier: FormField[];
  onChange: (patch: Partial<FormField>) => void;
}) {
  const { t } = useTranslation();
  const candidates = earlier.filter((f) => f.type !== "note");
  const condition = field.show_if?.[0];
  const target = candidates.find((f) => f.key === condition?.key);
  if (!candidates.length) return null;
  const set = (patch: Partial<Condition>) =>
    onChange({
      show_if: [{ key: "", op: "equals", value: null, ...condition, ...patch } as Condition],
    });
  const choices =
    target?.type === "yesno"
      ? [
          [t("forms.yes"), true],
          [t("forms.no"), false],
        ]
      : (target?.options ?? []).map((o) => [o, o]);
  return (
    <div className="grid gap-2 rounded bg-slate-50 p-2 sm:grid-cols-3">
      <Select
        label={t("forms.showIf")}
        value={condition?.key ?? ""}
        onChange={(e) =>
          e.target.value
            ? set({ key: e.target.value, value: null, op: "equals" })
            : onChange({ show_if: [] })
        }
      >
        <option value="">{t("forms.always")}</option>
        {candidates.map((f) => (
          <option key={f.key} value={f.key}>
            {f.label || f.key}
          </option>
        ))}
      </Select>
      {condition && target && (
        <>
          <Select
            label={t("forms.operator")}
            value={condition.op}
            onChange={(e) => set({ op: e.target.value as ConditionOp })}
          >
            {(
              [
                "equals",
                "not_equals",
                ...(target.type === "multiselect" ? ["includes"] : []),
                ...(NUMERIC.has(target.type) ? ["gt", "lt"] : []),
                "answered",
              ] as ConditionOp[]
            ).map((op) => (
              <option key={op} value={op}>
                {t(`forms.ops.${op}`)}
              </option>
            ))}
          </Select>
          {condition.op !== "answered" &&
            (choices.length ? (
              <Select
                label={t("forms.conditionValue")}
                value={String(condition.value ?? "")}
                onChange={(e) => {
                  const picked = choices.find(([, v]) => String(v) === e.target.value);
                  set({ value: picked ? (picked[1] as string | boolean) : null });
                }}
              >
                <option value="">–</option>
                {choices.map(([label, value]) => (
                  <option key={String(value)} value={String(value)}>
                    {label}
                  </option>
                ))}
              </Select>
            ) : (
              <Field
                label={t("forms.conditionValue")}
                type={NUMERIC.has(target.type) ? "number" : "text"}
                value={String(condition.value ?? "")}
                onChange={(e) =>
                  set({
                    value: NUMERIC.has(target.type) ? Number(e.target.value) : e.target.value,
                  })
                }
              />
            ))}
        </>
      )}
    </div>
  );
}

function FieldEditor({
  field,
  index,
  count,
  locked,
  earlier,
  nested = false,
  onChange,
  onMove,
  onRemove,
}: {
  field: FormField;
  earlier: FormField[];
  index: number;
  count: number;
  locked: boolean;
  /** Question d'un groupe répété : pas de groupe dans le groupe. */
  nested?: boolean;
  onChange: (patch: Partial<FormField>) => void;
  onMove: (delta: -1 | 1) => void;
  onRemove: () => void;
}) {
  const { t } = useTranslation();
  const [options, setOptions] = useState(field.options.join("\n"));
  return (
    <fieldset className="space-y-3 rounded-md border border-slate-200 p-3">
      <legend className="px-1 text-xs font-medium text-slate-500">
        {t("forms.question", { n: index + 1 })}
      </legend>
      <div className="grid gap-3 sm:grid-cols-[1fr_12rem]">
        <Field
          label={t("forms.label")}
          required
          value={field.label}
          onChange={(e) => onChange({ label: e.target.value })}
        />
        <Select
          label={t("forms.type")}
          value={field.type}
          disabled={locked}
          onChange={(e) => {
            const type = e.target.value as FieldType;
            onChange(
              type === "repeat" && !field.fields?.length
                ? { type, fields: [blankField([])] }
                : { type },
            );
          }}
        >
          {FIELD_TYPES.filter((type) => !nested || type !== "repeat").map((type) => (
            <option key={type} value={type}>
              {t(`forms.types.${type}`)}
            </option>
          ))}
        </Select>
      </div>
      {withOptions(field.type) && (
        <label className="block text-sm font-medium text-slate-700">
          {t("forms.options")}
          <textarea
            className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm font-normal"
            rows={3}
            required
            value={options}
            onChange={(e) => {
              setOptions(e.target.value);
              onChange({ options: e.target.value.split("\n").map((o) => o.trim()) });
            }}
          />
        </label>
      )}
      <Field
        label={t(field.type === "note" ? "forms.noteText" : "forms.hint")}
        value={field.hint}
        onChange={(e) => onChange({ hint: e.target.value })}
      />
      {(NUMERIC.has(field.type) || field.type === "text" || field.type === "repeat") && (
        <div className="grid grid-cols-2 gap-2 sm:w-80">
          {(["min", "max"] as const).map((bound) => (
            <Field
              key={bound}
              label={t(
                field.type === "text"
                  ? `forms.${bound}Length`
                  : field.type === "repeat"
                    ? `forms.${bound}Entries`
                    : `forms.${bound}Value`,
              )}
              type="number"
              step="any"
              value={field[bound] ?? ""}
              onChange={(e) =>
                onChange({ [bound]: e.target.value === "" ? null : Number(e.target.value) })
              }
            />
          ))}
        </div>
      )}
      {field.type === "repeat" && (
        <SubFieldsEditor
          fields={field.fields ?? []}
          locked={locked}
          onChange={(fields) => onChange({ fields })}
        />
      )}
      <ConditionEditor field={field} earlier={earlier} onChange={onChange} />
      <div className="flex flex-wrap items-center gap-2 text-sm">
        <label className="flex items-center gap-2">
          <input
            type="checkbox"
            checked={field.required}
            onChange={(e) => onChange({ required: e.target.checked })}
          />
          {t("forms.required")}
        </label>
        <label className="flex items-center gap-2" title={t("forms.personalHint")}>
          <input
            type="checkbox"
            checked={field.personal}
            onChange={(e) => onChange({ personal: e.target.checked })}
          />
          {t("forms.personal")}
        </label>
        <span className="flex-1" />
        <Button
          type="button"
          variant="ghost"
          aria-label={t("templates.up")}
          disabled={index === 0}
          onClick={() => onMove(-1)}
        >
          ↑
        </Button>
        <Button
          type="button"
          variant="ghost"
          aria-label={t("templates.down")}
          disabled={index === count - 1}
          onClick={() => onMove(1)}
        >
          ↓
        </Button>
        <Button type="button" variant="danger" disabled={count === 1} onClick={onRemove}>
          {t("common.remove")}
        </Button>
      </div>
    </fieldset>
  );
}

/** Questions d'un groupe répété, posées pour chaque entrée (membre du ménage, parcelle…). */
function SubFieldsEditor({
  fields,
  locked,
  onChange,
}: {
  fields: FormField[];
  locked: boolean;
  onChange: (fields: FormField[]) => void;
}) {
  const { t } = useTranslation();
  const [ids, setIds] = useState<string[]>(() => fields.map(() => newId()));
  const kept = new Set(locked ? fields.map((f) => f.key) : []);
  const set = (next: FormField[], nextIds: string[]) => {
    setIds(nextIds);
    onChange(next);
  };
  return (
    <div className="space-y-2 rounded-md border-l-4 border-brand-200 bg-brand-50/40 p-2">
      <p className="text-xs font-medium text-brand-800">{t("forms.groupQuestions")}</p>
      {fields.map((sub, index) => (
        <FieldEditor
          key={ids[index] ?? index}
          nested
          field={sub}
          index={index}
          count={fields.length}
          earlier={fields.slice(0, index)}
          locked={kept.has(sub.key)}
          onChange={(patch) =>
            set(
              fields.map((f, i) => (i === index ? { ...f, ...patch } : f)),
              ids,
            )
          }
          onMove={(delta) => set(move(fields, index, delta), move(ids, index, delta))}
          onRemove={() =>
            set(
              fields.filter((_, i) => i !== index),
              ids.filter((_, i) => i !== index),
            )
          }
        />
      ))}
      <Button
        type="button"
        variant="ghost"
        onClick={() => set([...fields, blankField(fields.map((f) => f.key))], [...ids, newId()])}
      >
        + {t("forms.addGroupQuestion")}
      </Button>
    </div>
  );
}

function FormBuilder({
  orgId,
  projectId,
  form,
  initial,
  warnings,
  onDone,
}: {
  orgId: string;
  projectId: string;
  form?: CollectionForm;
  /** Proposition de Trasséo ou formulaire importé, à relire avant enregistrement. */
  initial?: FormInput;
  /** Formulaire importé : ce qui n'a pas pu être repris. */
  warnings?: string[];
  onDone: (id: string | null) => void;
}) {
  const { t } = useTranslation();
  const invalidate = useInvalidateProject(orgId, projectId);
  const activities = useActivities(orgId, projectId);
  // Une fois des réponses reçues, les questions existantes gardent leur clé et leur type ; le
  // reste crée une nouvelle version du formulaire.
  const locked = !!form?.submissions;
  const kept = new Set(locked && form ? form.fields.map((f) => f.key) : []);
  const [draft, setDraft] = useState<FormInput>(() =>
    form
      ? {
          title: form.title,
          description: form.description,
          activity_id: form.activity_id,
          fields: form.fields,
        }
      : (initial ?? { title: "", description: "", activity_id: null, fields: [blankField([])] }),
  );
  // Identifiants d'affichage stables pendant la conception (les clés changent avec les libellés).
  const [ids, setIds] = useState<string[]>(() => draft.fields.map(() => newId()));
  const save = useMutation({
    mutationFn: () => {
      const body = { ...draft, fields: withKeys(draft.fields, kept) };
      return form
        ? formsApi.update(orgId, projectId, form.id, body)
        : formsApi.create(orgId, projectId, body);
    },
    onSuccess: async (saved) => {
      await invalidate();
      onDone(saved.id);
    },
  });
  const setFields = (fields: FormField[], nextIds: string[]) => {
    setDraft({ ...draft, fields });
    setIds(nextIds);
  };
  const submit = (event: FormEvent) => {
    event.preventDefault();
    save.mutate();
  };

  return (
    <form onSubmit={submit} className="space-y-4">
      {initial && !warnings && (
        <p className="rounded-md bg-brand-50 px-3 py-2 text-sm text-brand-800">
          ✨ {t("forms.ai.review")}
        </p>
      )}
      {initial && warnings && (
        <div className="rounded-md bg-brand-50 px-3 py-2 text-sm text-brand-800">
          <p>{t("forms.import.review")}</p>
          {warnings.length > 0 && (
            <details className="mt-1">
              <summary className="cursor-pointer text-amber-800">
                {t("forms.import.warnings", { count: warnings.length })}
              </summary>
              <ul className="mt-1 list-disc space-y-0.5 pl-5 text-xs text-slate-700">
                {warnings.map((w) => (
                  <li key={w}>{w}</li>
                ))}
              </ul>
            </details>
          )}
        </div>
      )}
      <div className="grid gap-3 sm:grid-cols-2">
        <Field
          label={t("forms.title")}
          required
          minLength={3}
          value={draft.title}
          onChange={(e) => setDraft({ ...draft, title: e.target.value })}
        />
        <ActivityPicker
          label={t("execution.activity")}
          activities={activities}
          emptyLabel="–"
          value={draft.activity_id ?? ""}
          onChange={(id) => setDraft({ ...draft, activity_id: id || null })}
        />
      </div>
      <label className="block text-sm font-medium text-slate-700">
        {t("forms.description")}
        <textarea
          className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm font-normal"
          rows={2}
          value={draft.description}
          onChange={(e) => setDraft({ ...draft, description: e.target.value })}
        />
      </label>
      {locked && (
        <p className="rounded-md bg-amber-50 p-2 text-sm text-amber-800">
          {t("forms.locked", { version: (form?.version ?? 1) + 1 })}
        </p>
      )}
      {draft.fields.map((field, index) => (
        <FieldEditor
          key={ids[index]}
          field={field}
          index={index}
          count={draft.fields.length}
          earlier={draft.fields.slice(0, index)}
          locked={kept.has(field.key)}
          onChange={(patch) =>
            setFields(
              draft.fields.map((f, i) => (i === index ? { ...f, ...patch } : f)),
              ids,
            )
          }
          onMove={(delta) => setFields(move(draft.fields, index, delta), move(ids, index, delta))}
          onRemove={() =>
            setFields(
              draft.fields.filter((_, i) => i !== index),
              ids.filter((_, i) => i !== index),
            )
          }
        />
      ))}
      <Button
        type="button"
        variant="ghost"
        onClick={() =>
          setFields(
            [...draft.fields, blankField(draft.fields.map((f) => f.key))],
            [...ids, newId()],
          )
        }
      >
        + {t("forms.addQuestion")}
      </Button>
      <ErrorText error={save.error} />
      <div className="flex gap-2">
        <Button type="submit" disabled={save.isPending}>
          {t("common.save")}
        </Button>
        <Button type="button" variant="ghost" onClick={() => onDone(null)}>
          {t("common.cancel")}
        </Button>
      </div>
    </form>
  );
}

// --- Saisie -------------------------------------------------------------------------------

function AnswerInput({
  field,
  value,
  onChange,
  scope = "",
  lang = null,
}: {
  field: FormField;
  value: Draft;
  onChange: (value: Draft) => void;
  // Préfixe des boutons radio : chaque entrée d'un groupe répété a les siens.
  scope?: string;
  // Langue du questionnaire choisie par l'enquêteur (null = langue d'origine).
  lang?: FormLanguage | null;
}) {
  const { t } = useTranslation();
  const shown = shownText(field, lang);
  const legend = (
    <>
      {shown.label}
      {field.required && <span className="text-red-700"> *</span>}
    </>
  );
  const hint = shown.hint && <p className="text-xs font-normal text-slate-500">{shown.hint}</p>;
  if (field.type === "note")
    return (
      <div className="rounded-md border-l-4 border-brand-300 bg-brand-50 px-3 py-2 text-sm">
        <p className="font-medium">{shown.label}</p>
        {shown.hint && <p className="whitespace-pre-line text-slate-600">{shown.hint}</p>}
      </div>
    );
  if (field.type === "photo")
    return (
      <PhotoInput
        field={field}
        value={isPhotoDraft(value) ? value : null}
        onChange={onChange}
        legend={legend}
        hint={hint}
      />
    );
  if (field.type === "repeat") {
    const entries = isRepeatDraft(value) ? value.entries : [];
    const max = field.max ?? Infinity;
    const setEntries = (next: Record<string, Draft>[]) => onChange({ entries: next });
    return (
      <fieldset className="space-y-2">
        <legend className="text-sm font-medium text-slate-700">{legend}</legend>
        {hint}
        {entries.map((entry, index) => {
          const sub = field.fields ?? [];
          const so_far = toAnswers(sub, entry);
          return (
            <div
              key={index}
              className="space-y-3 rounded-md border border-slate-200 bg-slate-50/60 p-3"
            >
              <div className="flex items-center justify-between">
                <p className="text-xs font-semibold text-slate-600">
                  {shown.label} · {t("forms.entry", { n: index + 1 })}
                </p>
                <button
                  type="button"
                  className="text-xs text-slate-500 hover:text-red-700"
                  onClick={() => setEntries(entries.filter((_, i) => i !== index))}
                >
                  {t("common.remove")}
                </button>
              </div>
              {sub
                .filter((f) => isVisible(f, so_far))
                .map((f) => (
                  <AnswerInput
                    key={f.key}
                    field={f}
                    lang={lang}
                    scope={`${field.key}.${index}.`}
                    value={entry[f.key]}
                    onChange={(v) =>
                      setEntries(entries.map((e, i) => (i === index ? { ...e, [f.key]: v } : e)))
                    }
                  />
                ))}
            </div>
          );
        })}
        {entries.length < max && (
          <Button
            type="button"
            variant="outline"
            onClick={() => setEntries([...entries, emptyEntry(field)])}
          >
            + {t("forms.addEntry", { label: shown.label })}
          </Button>
        )}
      </fieldset>
    );
  }
  if (field.type === "geopoint") {
    const point = value as GeoPoint | null;
    return (
      <fieldset className="space-y-1">
        <legend className="text-sm font-medium text-slate-700">{legend}</legend>
        {hint}
        <div className="flex flex-wrap items-center gap-2">
          <Button
            type="button"
            variant="outline"
            onClick={() =>
              navigator.geolocation.getCurrentPosition(
                ({ coords }) =>
                  onChange({
                    latitude: Number(coords.latitude.toFixed(6)),
                    longitude: Number(coords.longitude.toFixed(6)),
                  }),
                () => onChange(null),
                { enableHighAccuracy: true, timeout: 15_000 },
              )
            }
          >
            📍 {point ? `${point.latitude}, ${point.longitude}` : t("forms.capturePosition")}
          </Button>
          {point && (
            <button
              type="button"
              className="text-xs text-slate-500 hover:underline"
              onClick={() => onChange(null)}
            >
              {t("common.remove")}
            </button>
          )}
        </div>
      </fieldset>
    );
  }
  if (field.type === "yesno" || field.type === "select" || field.type === "multiselect") {
    const choices: [string, Draft][] =
      field.type === "yesno"
        ? [
            [t("forms.yes"), true],
            [t("forms.no"), false],
          ]
        : field.options.map((o, index) => [shown.option(index), o]);
    const multiple = field.type === "multiselect";
    const selected = (choice: Draft) =>
      multiple ? (value as string[]).includes(choice as string) : value === choice;
    return (
      <fieldset className="space-y-1">
        <legend className="text-sm font-medium text-slate-700">{legend}</legend>
        {hint}
        <div className="flex flex-wrap gap-x-4 gap-y-1">
          {choices.map(([label, choice]) => (
            <label key={label} className="flex items-center gap-2 text-sm">
              <input
                type={multiple ? "checkbox" : "radio"}
                name={scope + field.key}
                required={field.required && !multiple}
                checked={selected(choice)}
                onChange={(e) => {
                  if (!multiple) return onChange(choice);
                  const current = value as string[];
                  onChange(
                    e.target.checked
                      ? [...current, choice as string]
                      : current.filter((v) => v !== choice),
                  );
                }}
              />
              {label}
            </label>
          ))}
        </div>
      </fieldset>
    );
  }
  const bounds = { min: field.min ?? undefined, max: field.max ?? undefined };
  const input = {
    text: { type: "text", minLength: bounds.min, maxLength: bounds.max },
    number: { type: "number", step: "any", ...bounds },
    integer: { type: "number", step: 1, ...bounds },
    date: { type: "date" },
    time: { type: "time" },
  }[field.type as "text" | "number" | "integer" | "date" | "time"];
  return (
    <label className="block space-y-1 text-sm font-medium text-slate-700">
      <span>{legend}</span>
      {hint}
      <input
        {...input}
        className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm font-normal"
        required={field.required}
        value={value as string}
        onChange={(e) => onChange(e.target.value)}
      />
    </label>
  );
}

/** Photo d'une question « photo » : prise ou choisie, réduite, gardée sur l'appareil jusqu'à
 * l'envoi (hors ligne compris), avec le consentement de la personne photographiée. */
function PhotoInput({
  field,
  value,
  onChange,
  legend,
  hint,
}: {
  field: FormField;
  value: PhotoDraft | null;
  onChange: (value: Draft) => void;
  legend: ReactNode;
  hint: ReactNode;
}) {
  const { t } = useTranslation();
  const preview = useMemo(
    () => (value ? URL.createObjectURL(new Blob([value.data], { type: value.type })) : null),
    [value],
  );
  useEffect(() => () => (preview ? URL.revokeObjectURL(preview) : undefined), [preview]);
  const pick = async (file: File | undefined) => {
    if (!file) return;
    const prepared = await preparePhoto(file);
    onChange({
      client_uuid: newId(),
      data: await prepared.blob.arrayBuffer(),
      type: prepared.blob.type || file.type,
      filename: prepared.filename,
      consent: value?.consent ?? false,
    });
  };
  return (
    <fieldset className="space-y-1">
      <legend className="text-sm font-medium text-slate-700">{legend}</legend>
      {hint}
      <div className="flex flex-wrap items-center gap-3">
        {preview && (
          <img src={preview} alt={field.label} className="h-20 w-20 rounded-md object-cover" />
        )}
        <label className="inline-flex cursor-pointer items-center rounded-md border border-slate-300 bg-white px-3 py-2 text-sm hover:bg-slate-50">
          📷 {value ? t("forms.photoReplace") : t("forms.photoTake")}
          <input
            type="file"
            accept="image/*"
            capture="environment"
            className="sr-only"
            onChange={(e) => void pick(e.target.files?.[0])}
          />
        </label>
        {value && (
          <button
            type="button"
            className="text-xs text-slate-500 hover:underline"
            onClick={() => onChange(null)}
          >
            {t("common.remove")}
          </button>
        )}
      </div>
      {value && (
        <label className="flex items-center gap-2 text-xs text-slate-700">
          <input
            type="checkbox"
            checked={value.consent}
            onChange={(e) => onChange({ ...value, consent: e.target.checked })}
          />
          {t("forms.photoConsent")}
        </label>
      )}
    </fieldset>
  );
}

export function FillForm({
  orgId,
  projectId,
  form,
  draft,
  onDone,
}: {
  orgId: string;
  projectId: string;
  form: CollectionForm;
  /** Réponse refusée par le serveur, reprise pour être corrigée. */
  draft?: PendingSubmission;
  onDone: (result: "sent" | "queued" | null) => void;
}) {
  const { t, i18n } = useTranslation();
  const queryClient = useQueryClient();
  const initial = () => toDrafts(form.fields, draft?.body.answers ?? {}, draft?.photos ?? []);
  const [drafts, setDrafts] = useState<Record<string, Draft>>(initial);
  const [location, setLocation] = useState(draft?.body.location ?? "");
  const [position, setPosition] = useState<{ latitude: number; longitude: number } | null>(
    draft?.body.latitude != null && draft.body.longitude != null
      ? { latitude: draft.body.latitude, longitude: draft.body.longitude }
      : null,
  );
  const [locating, setLocating] = useState(false);
  const [error, setError] = useState("");
  // Questionnaire multilingue : la langue de l'interface si le formulaire y est traduit.
  const languages = formLanguages(form.fields);
  const [lang, setLang] = useState<FormLanguage | null>(() => {
    const ui = i18n.language as FormLanguage;
    return languages.includes(ui) ? ui : null;
  });
  const locate = () => {
    setLocating(true);
    navigator.geolocation.getCurrentPosition(
      ({ coords }) => {
        setPosition({
          latitude: Number(coords.latitude.toFixed(6)),
          longitude: Number(coords.longitude.toFixed(6)),
        });
        setLocating(false);
      },
      () => {
        setError(t("execution.noPosition"));
        setLocating(false);
      },
      { enableHighAccuracy: true, timeout: 15_000 },
    );
  };
  const save = useMutation({
    // La réponse va d'abord dans la file locale : elle doit fonctionner sans réseau.
    networkMode: "always",
    mutationFn: async () => {
      await queueSubmission(
        orgId,
        projectId,
        form.id,
        {
          answers: toAnswers(form.fields, drafts),
          location,
          latitude: position?.latitude ?? null,
          longitude: position?.longitude ?? null,
          collected_at: draft?.body.collected_at ?? new Date().toISOString(),
          client_uuid: draft?.client_uuid ?? newId(),
          form_version: form.version,
        },
        collectPhotos(form.fields, drafts),
      );
      return navigator.onLine ? syncOutbox() : { offline: true, sent: 0, rejected: 0 };
    },
    onSuccess: (result) => {
      void queryClient.invalidateQueries({ queryKey: ["orgs", orgId, "projects", projectId] });
      onDone(result.offline ? "queued" : "sent");
    },
  });
  // Réponses déjà données : elles décident des questions affichées (conditions).
  const answersSoFar = toAnswers(form.fields, drafts);
  const submit = (event: FormEvent) => {
    event.preventDefault();
    const missing = missingRequired(form.fields, drafts);
    if (missing) return setError(t("forms.requiredMissing", { label: missing }));
    setError("");
    save.mutate();
  };

  return (
    <form onSubmit={submit} className="space-y-4" aria-label={form.title}>
      {languages.length > 0 && (
        <label className="flex flex-wrap items-center gap-2 text-sm text-slate-700">
          {t("forms.translations.fillIn")}
          <select
            className="rounded-md border border-slate-300 px-2 py-1 text-sm"
            value={lang ?? ""}
            onChange={(e) => setLang((e.target.value || null) as FormLanguage | null)}
          >
            <option value="">{t("forms.translations.original")}</option>
            {FORM_LANGUAGES.filter((l) => languages.includes(l.code)).map((l) => (
              <option key={l.code} value={l.code}>
                {l.name}
              </option>
            ))}
          </select>
        </label>
      )}
      {form.description && (
        <p className="text-sm whitespace-pre-line text-slate-600">{form.description}</p>
      )}
      {form.fields
        .filter((field) => isVisible(field, answersSoFar))
        .map((field) => (
          <AnswerInput
            key={field.key}
            field={field}
            lang={lang}
            value={drafts[field.key]}
            onChange={(value) => setDrafts({ ...drafts, [field.key]: value })}
          />
        ))}
      <div className="flex flex-wrap items-end gap-3">
        <div className="min-w-0 flex-1">
          <Field
            label={t("execution.location")}
            value={location}
            onChange={(e) => setLocation(e.target.value)}
          />
        </div>
        <Button type="button" variant="ghost" onClick={locate} disabled={locating}>
          📍{" "}
          {locating
            ? t("execution.locating")
            : position
              ? `${position.latitude}, ${position.longitude}`
              : t("execution.usePosition")}
        </Button>
      </div>
      <ErrorText error={error || save.error} />
      <div className="flex gap-2">
        <Button type="submit" disabled={save.isPending}>
          {t("forms.send")}
        </Button>
        <Button type="button" variant="ghost" onClick={() => onDone(null)}>
          {t("common.cancel")}
        </Button>
      </div>
    </form>
  );
}

// --- Consultation -------------------------------------------------------------------------

function SummaryItem({ field, total }: { field: FieldSummary; total: number }) {
  const { t, i18n } = useTranslation();
  const number = new Intl.NumberFormat(i18n.language, { maximumFractionDigits: 2 });
  const counts = Object.entries(field.counts).map(([label, count]) => [
    field.type === "yesno" ? t(`forms.${label}`) : label,
    count,
  ]) as [string, number][];
  return (
    <li className="py-3">
      <p className="text-sm font-medium">
        {field.label}{" "}
        <span className="font-normal text-slate-500">
          · {t("forms.answered", { count: field.answered, total })}
        </span>
      </p>
      {field.personal && (
        <p className="mt-1 text-xs text-slate-500">{t("forms.personalSummary")}</p>
      )}
      {field.entries != null && (
        <p className="mt-1 text-xs text-slate-600">
          {t("forms.entriesTotal", { count: field.entries })}
        </p>
      )}
      {counts.length > 0 && (
        <ul className="mt-1 space-y-1">
          {counts.map(([label, count]) => (
            <li key={label} className="grid grid-cols-[8rem_1fr_3rem] items-center gap-2 text-xs">
              <span className="truncate">{label}</span>
              <span className="h-2 rounded-full bg-slate-100">
                <span
                  className="block h-2 rounded-full bg-brand-600"
                  style={{ width: `${field.answered ? (count / field.answered) * 100 : 0}%` }}
                />
              </span>
              <span className="text-right tabular-nums">{count}</span>
            </li>
          ))}
        </ul>
      )}
      {field.mean !== null && (
        <p className="mt-1 text-xs text-slate-600">
          {t("forms.stats", {
            total: number.format(field.total ?? 0),
            mean: number.format(field.mean),
            min: number.format(field.min ?? 0),
            max: number.format(field.max ?? 0),
          })}
        </p>
      )}
      {field.samples.length > 0 && (
        <ul className="mt-1 list-disc pl-5 text-xs text-slate-600">
          {field.samples.map((sample, index) => (
            <li key={index}>{sample}</li>
          ))}
        </ul>
      )}
    </li>
  );
}

/** Réponse affichée dans la liste : vignette d'une photo, entrées d'un groupe répété. */
function AnswerCell({
  orgId,
  projectId,
  formId,
  field,
  value,
}: {
  orgId: string;
  projectId: string;
  formId: string;
  field: FormField;
  value: AnswerValue | undefined;
}) {
  const { t, i18n } = useTranslation();
  const yesNo = { yes: t("forms.yes"), no: t("forms.no") };
  if (value && typeof value === "object" && !Array.isArray(value) && "photo_id" in value)
    return (
      <FormPhotoThumb
        path={formsApi.photoPath(orgId, projectId, formId, value.photo_id)}
        label={field.label}
      />
    );
  if (field.type === "repeat" && Array.isArray(value)) {
    const sub = (field.fields ?? []).filter((f) => f.type !== "note");
    return (
      <ol className="min-w-48 list-decimal space-y-0.5 pl-4">
        {(value as Record<string, AnswerValue>[]).map((entry, index) => {
          const shown = sub.filter((f) => entry[f.key] !== undefined);
          // Valeurs seules pour rester lisible ; libellés complets au survol. Les oui/non
          // gardent leur libellé, sinon « Non » seul ne dit rien.
          const full = (f: FormField) =>
            `${f.label} : ${f.type === "photo" ? "📷" : formatAnswer(entry[f.key], yesNo, i18n.language)}`;
          return (
            <li key={index} title={shown.map(full).join("\n")}>
              {shown
                .map((f) =>
                  f.type === "yesno" || f.type === "photo"
                    ? full(f)
                    : formatAnswer(entry[f.key], yesNo, i18n.language),
                )
                .join(" · ")}
            </li>
          );
        })}
      </ol>
    );
  }
  return <>{formatAnswer(value, yesNo, i18n.language)}</>;
}

const REVIEW_TONES = { pending: "neutral", validated: "success", rejected: "danger" } as const;

function ReviewCell({
  orgId,
  projectId,
  form,
  submission,
}: {
  orgId: string;
  projectId: string;
  form: CollectionForm;
  submission: Submission;
}) {
  const { t } = useTranslation();
  const invalidate = useInvalidateProject(orgId, projectId);
  const [rejecting, setRejecting] = useState(false);
  const [comment, setComment] = useState("");
  const review = useMutation({
    mutationFn: (body: { status: ReviewStatus; comment: string }) =>
      formsApi.review(orgId, projectId, form.id, submission.id, body),
    onSuccess: async () => {
      setRejecting(false);
      await invalidate();
    },
  });
  return (
    <div className="min-w-40 space-y-1">
      <div className="flex flex-wrap items-center gap-1">
        <Badge tone={REVIEW_TONES[submission.review_status]}>
          {t(`forms.review.${submission.review_status}`)}
        </Badge>
        {submission.possible_duplicate && (
          <Badge tone="warning" title={t("forms.duplicateHint")}>
            {t("forms.duplicate")}
          </Badge>
        )}
      </div>
      {submission.review_comment && (
        <p className="text-slate-500 italic">{submission.review_comment}</p>
      )}
      {rejecting ? (
        <form
          className="flex gap-1"
          onSubmit={(e) => {
            e.preventDefault();
            review.mutate({ status: "rejected", comment });
          }}
        >
          <input
            aria-label={t("forms.rejectReason")}
            placeholder={t("forms.rejectReason")}
            required
            className="w-32 rounded border border-slate-300 px-1 py-0.5"
            value={comment}
            onChange={(e) => setComment(e.target.value)}
          />
          <button className="text-red-700 hover:underline" disabled={review.isPending}>
            {t("forms.reject")}
          </button>
        </form>
      ) : (
        <div className="flex gap-2">
          {submission.review_status !== "validated" && (
            <button
              className="text-emerald-700 hover:underline"
              disabled={review.isPending}
              onClick={() => review.mutate({ status: "validated", comment: "" })}
            >
              {t("forms.validate")}
            </button>
          )}
          {submission.review_status !== "rejected" && (
            <button className="text-red-700 hover:underline" onClick={() => setRejecting(true)}>
              {t("forms.reject")}
            </button>
          )}
        </div>
      )}
      <ErrorText error={review.error} />
    </div>
  );
}

function Submissions({
  orgId,
  projectId,
  form,
}: {
  orgId: string;
  projectId: string;
  form: CollectionForm;
}) {
  const { t, i18n } = useTranslation();
  const { role } = useCurrentOrg();
  const invalidate = useInvalidateProject(orgId, projectId);
  const [filter, setFilter] = useState<"" | ReviewStatus | "duplicates">("");
  const [limit, setLimit] = useState(100);
  // Réponses personnelles masquées par défaut ; les afficher est inscrit au journal.
  const [personal, setPersonal] = useState(false);
  const submissions = useQuery(
    submissionsQuery(orgId, projectId, form.id, {
      review: filter === "duplicates" ? "" : filter,
      duplicates: filter === "duplicates",
      limit,
      personal,
    }),
  );
  const remove = useMutation({
    mutationFn: (id: string) => formsApi.removeSubmission(orgId, projectId, form.id, id),
    onSuccess: invalidate,
  });
  const dates = new Intl.DateTimeFormat(i18n.language, {
    dateStyle: "short",
    timeStyle: "short",
  });
  const fields = form.fields.filter((f) => f.type !== "note");
  const items = submissions.data?.items ?? [];
  const total = submissions.data?.total ?? 0;
  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-end gap-3">
        <Select
          label={t("forms.reviewFilter")}
          value={filter}
          onChange={(e) => setFilter(e.target.value as typeof filter)}
        >
          <option value="">{t("forms.allResponses")}</option>
          <option value="pending">{t("forms.review.pending")}</option>
          <option value="validated">{t("forms.review.validated")}</option>
          <option value="rejected">{t("forms.review.rejected")}</option>
          <option value="duplicates">{t("forms.duplicates")}</option>
        </Select>
        <p className="text-xs text-slate-500">{t("forms.shown", { shown: items.length, total })}</p>
        {submissions.data?.personalFields && (
          <Button variant="ghost" onClick={() => setPersonal((v) => !v)}>
            {personal ? t("forms.hidePersonal") : t("forms.showPersonal")}
          </Button>
        )}
      </div>
      {submissions.data?.personalFields && !personal && (
        <p className="text-xs text-slate-500">{t("forms.personalHidden")}</p>
      )}
      <ErrorText error={submissions.error} />
      {items.length > 0 && (
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="text-slate-500">
              <tr>
                <th className="py-1 pr-3">{t("forms.collectedAt")}</th>
                <th className="py-1 pr-3">{t("forms.collectedBy")}</th>
                <th className="py-1 pr-3">{t("forms.reviewColumn")}</th>
                <th className="py-1 pr-3">{t("execution.location")}</th>
                {fields.map((field) => (
                  <th key={field.key} className="py-1 pr-3">
                    {field.label}
                  </th>
                ))}
                <th />
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {items.map((submission) => (
                <tr
                  key={submission.id}
                  className={`align-top ${submission.review_status === "rejected" ? "text-slate-400" : ""}`}
                >
                  <td className="py-1 pr-3 whitespace-nowrap">
                    {dates.format(new Date(submission.collected_at))}
                  </td>
                  <td className="py-1 pr-3">{submission.submitter_name}</td>
                  <td className="py-1 pr-3">
                    <ReviewCell
                      orgId={orgId}
                      projectId={projectId}
                      form={form}
                      submission={submission}
                    />
                  </td>
                  <td className="py-1 pr-3">{submission.location}</td>
                  {fields.map((field) => (
                    <td key={field.key} className="py-1 pr-3">
                      <AnswerCell
                        orgId={orgId}
                        projectId={projectId}
                        formId={form.id}
                        field={field}
                        value={submission.answers[field.key]}
                      />
                    </td>
                  ))}
                  <td className="py-1">
                    {permissions.manageProjects(role) && (
                      <button
                        className="text-red-700 hover:underline"
                        onClick={() => {
                          if (window.confirm(t("forms.confirmDeleteSubmission")))
                            remove.mutate(submission.id);
                        }}
                      >
                        {t("logframe.delete")}
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {items.length < total && (
        <Button variant="ghost" onClick={() => setLimit(Math.min(limit + 100, 500))}>
          {t("forms.showMore")}
        </Button>
      )}
    </div>
  );
}

function FormView({
  orgId,
  projectId,
  formId,
  onBack,
}: {
  orgId: string;
  projectId: string;
  formId: string;
  onBack: () => void;
}) {
  const { t, i18n } = useTranslation();
  const { role } = useCurrentOrg();
  const canPlan = permissions.plan(role);
  const canCollect = permissions.recordValues(role);
  const invalidate = useInvalidateProject(orgId, projectId);
  const form = useQuery(formQuery(orgId, projectId, formId));
  const summary = useQuery({ ...formSummaryQuery(orgId, projectId, formId), enabled: canPlan });
  const [mode, setMode] = useState<"view" | "edit" | "fill" | "translate">("view");
  const [saved, setSaved] = useState<"sent" | "queued" | null>(null);
  const setStatus = useMutation({
    mutationFn: (status: FormStatus) => formsApi.update(orgId, projectId, formId, { status }),
    onSuccess: invalidate,
  });
  const remove = useMutation({
    mutationFn: () => formsApi.remove(orgId, projectId, formId),
    onSuccess: async () => {
      await invalidate();
      onBack();
    },
  });
  const [pulled, setPulled] = useState<KoboPull | null>(null);
  const pull = useMutation({
    mutationFn: () => koboApi.pull(orgId, projectId, formId),
    onSuccess: async (result) => {
      setPulled(result);
      await invalidate();
    },
  });
  const exportFile = useMutation({
    mutationFn: (personal: boolean) =>
      download(
        formsApi.exportPath(orgId, projectId, formId, personal),
        `formulaire-${formId}.xlsx`,
      ),
  });

  if (form.isPending) return <p className="text-sm text-slate-500">{t("common.loading")}</p>;
  if (!form.data) return <ErrorText error={form.error} />;
  const f = form.data;
  const canDelete = f.submissions ? permissions.manageProjects(role) : canPlan;

  return (
    <>
      <button className="text-sm text-brand-700 hover:underline" onClick={onBack}>
        ← {t("forms.back")}
      </button>
      <Card>
        <div className="flex flex-wrap items-start gap-2">
          <h2 className="min-w-0 flex-1 text-base font-semibold">{f.title}</h2>
          <FormStatusBadge status={f.status} />
        </div>
        <p className="mt-1 text-sm text-slate-600">
          {t("forms.questions", { count: f.fields.length })} ·{" "}
          {t("forms.submissions", { count: f.submissions })}
        </p>
        {saved && (
          <p role="status" className="mt-2 text-sm text-emerald-700">
            {saved === "sent" ? t("forms.sent") : t("execution.queued")}
          </p>
        )}
        {f.kobo_asset_uid && (
          <div className="mt-3 rounded-md border border-slate-200 px-3 py-2 text-sm">
            <div className="flex flex-wrap items-center gap-2">
              <p className="flex-1 text-slate-600">
                {t("forms.kobo.linked", { uid: f.kobo_asset_uid })}{" "}
                {f.kobo_pulled_at
                  ? t("forms.kobo.lastPull", {
                      date: formatDateTime(f.kobo_pulled_at, i18n.language),
                    })
                  : t("forms.kobo.neverPulled")}
              </p>
              {canPlan && (
                <Button variant="ghost" onClick={() => pull.mutate()} disabled={pull.isPending}>
                  ⟳ {pull.isPending ? t("forms.kobo.pulling") : t("forms.kobo.pull")}
                </Button>
              )}
            </div>
            <ErrorText error={pull.error} />
            {pulled && (
              <div role="status" className="mt-1 text-sm">
                <p className="text-emerald-700">
                  {t("forms.kobo.result", {
                    added: pulled.added,
                    already: pulled.already,
                    rejected: pulled.rejected,
                  })}
                </p>
                {pulled.errors.length > 0 && (
                  <ul className="mt-1 list-disc pl-5 text-xs text-red-700">
                    {pulled.errors.map((e) => (
                      <li key={e}>{e}</li>
                    ))}
                  </ul>
                )}
              </div>
            )}
          </div>
        )}
        {mode === "view" && (
          <div className="mt-3 flex flex-wrap gap-2">
            {canCollect && f.status === "published" && (
              <Button
                onClick={() => {
                  setSaved(null);
                  setMode("fill");
                }}
              >
                {t("forms.fill")}
              </Button>
            )}
            {canPlan && f.status === "draft" && (
              <Button onClick={() => setStatus.mutate("published")}>{t("forms.publish")}</Button>
            )}
            {canPlan && f.status === "published" && (
              <Button variant="ghost" onClick={() => setStatus.mutate("closed")}>
                {t("forms.close")}
              </Button>
            )}
            {canPlan && f.status === "closed" && (
              <Button variant="ghost" onClick={() => setStatus.mutate("published")}>
                {t("forms.reopen")}
              </Button>
            )}
            {canPlan && (
              <Button variant="ghost" onClick={() => setMode("edit")}>
                {t("report.edit")}
              </Button>
            )}
            {canPlan && (
              <Button variant="ghost" onClick={() => setMode("translate")}>
                🌐 {t("forms.translations.button")}
              </Button>
            )}
            {canPlan && f.submissions > 0 && (
              <Button
                variant="ghost"
                onClick={() => exportFile.mutate(false)}
                disabled={exportFile.isPending}
              >
                ⬇ {t("projects.export")}
              </Button>
            )}
            {canPlan && f.submissions > 0 && f.fields.some((field) => field.personal) && (
              <Button
                variant="ghost"
                onClick={() => {
                  if (window.confirm(t("forms.exportPersonalConfirm"))) exportFile.mutate(true);
                }}
                disabled={exportFile.isPending}
              >
                ⬇ {t("forms.exportPersonal")}
              </Button>
            )}
            {canDelete && (
              <Button
                variant="danger"
                onClick={() => {
                  if (window.confirm(t("forms.confirmDelete"))) remove.mutate();
                }}
              >
                {t("logframe.delete")}
              </Button>
            )}
          </div>
        )}
        <ErrorText error={setStatus.error || remove.error || exportFile.error} />
      </Card>

      {mode === "edit" && (
        <Card title={t("forms.editTitle")}>
          <FormBuilder
            orgId={orgId}
            projectId={projectId}
            form={f}
            onDone={() => setMode("view")}
          />
        </Card>
      )}
      {mode === "translate" && (
        <Card title={t("forms.translations.title")}>
          <FormTranslations
            orgId={orgId}
            projectId={projectId}
            form={f}
            onDone={() => setMode("view")}
          />
        </Card>
      )}
      {mode === "fill" && (
        <Card title={t("forms.fill")}>
          <FillForm
            orgId={orgId}
            projectId={projectId}
            form={f}
            onDone={(result) => {
              setSaved(result);
              setMode("view");
            }}
          />
        </Card>
      )}
      {mode === "view" && canPlan && summary.data && summary.data.submissions > 0 && (
        <>
          <Card title={t("forms.summary")}>
            <ul className="divide-y divide-slate-100">
              {summary.data.fields.map((field) => (
                <SummaryItem key={field.key} field={field} total={summary.data.submissions} />
              ))}
            </ul>
          </Card>
          <Card title={t("forms.responses")}>
            <Submissions orgId={orgId} projectId={projectId} form={f} />
          </Card>
        </>
      )}
      {mode === "view" && f.status === "draft" && (
        <Card title={t("forms.preview")}>
          <ol className="list-decimal space-y-1 pl-5 text-sm">
            {f.fields.map((field) => (
              <li key={field.key}>
                {field.label}{" "}
                <span className="text-xs text-slate-500">
                  ({t(`forms.types.${field.type}`)}
                  {field.required && `, ${t("forms.required").toLowerCase()}`}
                  {field.personal && `, ${t("forms.personal").toLowerCase()}`})
                </span>
              </li>
            ))}
          </ol>
        </Card>
      )}
    </>
  );
}

// --- Liste --------------------------------------------------------------------------------

/** Demande en langage courant → formulaire proposé par l'IA, ouvert ensuite dans l'éditeur. */
function FormAssistant({
  orgId,
  projectId,
  onProposal,
  onCancel,
}: {
  orgId: string;
  projectId: string;
  onProposal: (form: FormInput) => void;
  onCancel: () => void;
}) {
  const { t } = useTranslation();
  const activities = useActivities(orgId, projectId);
  const [request, setRequest] = useState("");
  const [activityId, setActivityId] = useState("");
  const generate = useMutation({
    mutationFn: () =>
      formsApi.generate(orgId, projectId, {
        request: request.trim(),
        activity_id: activityId || null,
      }),
    onSuccess: onProposal,
  });
  return (
    <form
      className="space-y-3"
      onSubmit={(event) => {
        event.preventDefault();
        generate.mutate();
      }}
    >
      <label className="block text-sm font-medium text-slate-700">
        {t("forms.ai.request")}
        <textarea
          className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm font-normal"
          rows={3}
          required
          minLength={10}
          maxLength={2000}
          placeholder={t("forms.ai.placeholder")}
          value={request}
          onChange={(e) => setRequest(e.target.value)}
        />
      </label>
      <ActivityPicker
        label={t("forms.ai.activity")}
        activities={activities}
        emptyLabel="–"
        value={activityId}
        onChange={setActivityId}
      />
      <p className="text-xs text-slate-500">{t("forms.ai.hint")}</p>
      {generate.isPending && (
        <p role="status" className="text-sm text-slate-600">
          {t("forms.ai.running")}
        </p>
      )}
      <ErrorText error={generate.error} />
      <div className="flex gap-2">
        <Button type="submit" disabled={generate.isPending || request.trim().length < 10}>
          ✨ {t("forms.ai.run")}
        </Button>
        <Button type="button" variant="ghost" onClick={onCancel}>
          {t("common.cancel")}
        </Button>
      </div>
    </form>
  );
}

function FormImporter({
  orgId,
  projectId,
  onImported,
  onCancel,
}: {
  orgId: string;
  projectId: string;
  onImported: (form: FormInput, warnings: string[]) => void;
  onCancel: () => void;
}) {
  const { t } = useTranslation();
  const xls = useMutation({
    mutationFn: (file: File) => koboApi.importXlsForm(orgId, projectId, file),
    onSuccess: (result) => onImported(result.form, result.warnings),
  });
  const assets = useQuery({
    queryKey: ["orgs", orgId, "projects", projectId, "kobo-assets"],
    queryFn: () => koboApi.assets(orgId, projectId),
    retry: false,
  });
  const [uid, setUid] = useState("");
  const kobo = useMutation({
    mutationFn: () => koboApi.importForm(orgId, projectId, uid),
    onSuccess: (result) => onImported(result.form, result.warnings),
  });
  return (
    <div className="space-y-4">
      <div>
        <h3 className="text-sm font-semibold text-slate-900">{t("forms.import.xlsTitle")}</h3>
        <p className="mt-1 text-xs text-slate-500">{t("forms.import.xlsHint")}</p>
        <label className="mt-2 inline-flex cursor-pointer items-center rounded-md border border-slate-300 px-3 py-1.5 text-sm font-medium text-slate-700 hover:bg-slate-50">
          {xls.isPending ? t("common.loading") : t("forms.import.chooseFile")}
          <input
            type="file"
            accept=".xlsx,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            className="sr-only"
            onChange={(e) => {
              const file = e.target.files?.[0];
              if (file) xls.mutate(file);
              e.target.value = "";
            }}
          />
        </label>
        <ErrorText error={xls.error} />
      </div>
      <div className="border-t border-slate-100 pt-4">
        <h3 className="text-sm font-semibold text-slate-900">{t("forms.import.koboTitle")}</h3>
        {assets.isPending && <p className="text-sm text-slate-500">{t("common.loading")}</p>}
        {assets.isError && (
          <p className="mt-1 text-sm text-slate-600">{t("forms.import.koboNotConnected")}</p>
        )}
        {assets.data && (
          <form
            className="mt-2 flex flex-wrap items-end gap-2"
            onSubmit={(event) => {
              event.preventDefault();
              kobo.mutate();
            }}
          >
            <div className="min-w-64 flex-1">
              <Select
                label={t("forms.import.koboForm")}
                value={uid}
                required
                onChange={(e) => setUid(e.target.value)}
              >
                <option value="">–</option>
                {assets.data.map((a) => (
                  <option key={a.uid} value={a.uid}>
                    {a.name} · {t("forms.submissions", { count: a.submissions })}
                    {a.deployed ? "" : ` (${t("forms.import.notDeployed")})`}
                  </option>
                ))}
              </Select>
            </div>
            <Button type="submit" disabled={!uid || kobo.isPending}>
              {t("forms.import.koboRun")}
            </Button>
          </form>
        )}
        <ErrorText error={kobo.error} />
      </div>
      <Button type="button" variant="ghost" onClick={onCancel}>
        {t("common.cancel")}
      </Button>
    </div>
  );
}

export function FormsTab({ orgId, projectId }: { orgId: string; projectId: string }) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const { form: formId } = useSearch({ from: "/orgs/$orgId/projects/$projectId" });
  const { role } = useCurrentOrg();
  const canPlan = permissions.plan(role);
  const forms = useQuery(formsQuery(orgId, projectId));
  const pending = usePending(projectId).submissions;
  const online = useOnline();
  const queryClient = useQueryClient();
  const [creating, setCreating] = useState(false);
  const [assisting, setAssisting] = useState(false);
  const [importing, setImporting] = useState(false);
  const [proposal, setProposal] = useState<FormInput | undefined>();
  const [warnings, setWarnings] = useState<string[] | undefined>();
  const [syncing, setSyncing] = useState(false);
  const open = (id?: string) =>
    navigate({ to: ".", search: (prev) => ({ ...prev, tab: "forms" as const, form: id }) });
  const syncNow = async () => {
    setSyncing(true);
    try {
      await syncOutbox();
      await queryClient.invalidateQueries({ queryKey: ["orgs", orgId, "projects", projectId] });
    } finally {
      setSyncing(false);
    }
  };
  const titles = new Map((forms.data ?? []).map((f) => [f.id, f.title]));

  const pendingList = pending.length > 0 && (
    <Card>
      <div className="flex flex-wrap items-center gap-2">
        <p className="flex-1 text-sm">
          {t("forms.waiting", { count: pending.length })}{" "}
          {!online && <span className="text-slate-500">{t("execution.waitingOffline")}</span>}
        </p>
        {online && (
          <Button variant="ghost" onClick={syncNow} disabled={syncing}>
            {t("execution.syncNow")}
          </Button>
        )}
      </div>
      <ul className="mt-2 divide-y divide-slate-100 text-sm">
        {pending.map((item) => (
          <li key={item.client_uuid} className="flex flex-wrap items-center gap-2 py-1.5">
            <span className="min-w-0 flex-1">
              {titles.get(item.formId) ?? "–"}{" "}
              <span className="text-xs text-slate-500">· {t("execution.pending")}</span>
            </span>
            {item.error && <span className="text-xs text-red-700">{item.error}</span>}
            <button
              className="text-xs text-red-700 hover:underline"
              onClick={() => void discard("submissions", item.client_uuid)}
            >
              {t("execution.discard")}
            </button>
          </li>
        ))}
      </ul>
    </Card>
  );

  if (formId)
    return (
      <>
        {pendingList}
        <FormView orgId={orgId} projectId={projectId} formId={formId} onBack={() => open()} />
      </>
    );

  const visible = (forms.data ?? []).filter((f) => canPlan || f.status === "published");
  return (
    <>
      {pendingList}
      <Card title={t("forms.title_plural")}>
        <div className="mb-3 flex flex-wrap items-center gap-2">
          <p className="flex-1 text-sm text-slate-600">{t("forms.intro")}</p>
          {canPlan && !creating && !assisting && !importing && (
            <>
              <Button onClick={() => setCreating(true)}>+ {t("forms.new")}</Button>
              <Button variant="ghost" onClick={() => setAssisting(true)} disabled={!online}>
                ✨ {t("forms.ai.open")}
              </Button>
              <Button variant="ghost" onClick={() => setImporting(true)} disabled={!online}>
                ⬆ {t("forms.import.open")}
              </Button>
            </>
          )}
        </div>
        {assisting && (
          <div className="mb-4 rounded-md border border-slate-200 p-4">
            <FormAssistant
              orgId={orgId}
              projectId={projectId}
              onCancel={() => setAssisting(false)}
              onProposal={(form) => {
                setProposal(form);
                setAssisting(false);
                setCreating(true);
              }}
            />
          </div>
        )}
        {importing && (
          <div className="mb-4 rounded-md border border-slate-200 p-4">
            <FormImporter
              orgId={orgId}
              projectId={projectId}
              onCancel={() => setImporting(false)}
              onImported={(form, notes) => {
                setProposal(form);
                setWarnings(notes);
                setImporting(false);
                setCreating(true);
              }}
            />
          </div>
        )}
        {creating && (
          <div className="mb-4 rounded-md border border-slate-200 p-4">
            <FormBuilder
              orgId={orgId}
              projectId={projectId}
              initial={proposal}
              warnings={warnings}
              onDone={(id) => {
                setCreating(false);
                setProposal(undefined);
                setWarnings(undefined);
                if (id) void open(id);
              }}
            />
          </div>
        )}
        <ErrorText error={forms.error} />
        {visible.length ? (
          <ul className="divide-y divide-slate-100">
            {visible.map((form) => (
              <li key={form.id}>
                <button
                  className="flex w-full flex-wrap items-center gap-2 py-3 text-left hover:bg-slate-50"
                  onClick={() => void open(form.id)}
                >
                  <span className="min-w-0 flex-1 text-sm font-medium">{form.title}</span>
                  <span className="text-xs text-slate-500">
                    {t("forms.submissions", { count: form.submissions })}
                  </span>
                  <FormStatusBadge status={form.status} />
                </button>
              </li>
            ))}
          </ul>
        ) : (
          !forms.isPending && <p className="text-sm text-slate-500">{t("forms.empty")}</p>
        )}
      </Card>
    </>
  );
}
