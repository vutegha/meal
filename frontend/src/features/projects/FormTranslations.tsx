import { useMutation } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { Button, ErrorText } from "@/components/ui";
import type { CollectionForm, FieldTranslation, FormField, FormLanguage } from "@/lib/api";
import { FORM_LANGUAGES, formLanguages } from "@/lib/forms";
import { formsApi } from "@/lib/formsApi";

import { useInvalidateProject } from "./useInvalidateProject";

type Drafts = Record<string, FieldTranslation>;

const EMPTY: FieldTranslation = { label: "", hint: "", options: [] };

/** Questions à plat (celles des groupes répétés comprises), avec leur chemin « groupe.clé ». */
function flatten(fields: FormField[], prefix = ""): [string, FormField, number][] {
  return fields.flatMap((f) => [
    [prefix + f.key, f, prefix ? 1 : 0] as [string, FormField, number],
    ...flatten(f.fields ?? [], `${prefix}${f.key}.`),
  ]);
}

function draftsFor(fields: FormField[], lang: FormLanguage): Drafts {
  return Object.fromEntries(
    flatten(fields).map(([path, f]) => {
      const tr = f.translations?.[lang] ?? EMPTY;
      return [
        path,
        { ...tr, options: f.options.map((_, i) => tr.options[i] ?? "") } as FieldTranslation,
      ];
    }),
  );
}

function applyDrafts(
  fields: FormField[],
  lang: FormLanguage,
  drafts: Drafts,
  prefix = "",
): FormField[] {
  return fields.map((f) => {
    const path = prefix + f.key;
    const tr = drafts[path] ?? EMPTY;
    const others = { ...f.translations };
    delete others[lang];
    const filled = tr.label.trim() || tr.hint.trim() || tr.options.some((o) => o.trim());
    return {
      ...f,
      fields: f.fields?.length ? applyDrafts(f.fields, lang, drafts, `${path}.`) : f.fields,
      translations: filled ? { ...others, [lang]: tr } : others,
    };
  });
}

/**
 * Traduire un questionnaire (swahili, lingala, portugais, anglais…) : l'enquêteur choisit la
 * langue au moment de la saisie. Les réponses gardent les choix d'origine, la synthèse et les
 * exports ne changent donc pas.
 */
export function FormTranslations({
  orgId,
  projectId,
  form,
  onDone,
}: {
  orgId: string;
  projectId: string;
  form: CollectionForm;
  onDone: () => void;
}) {
  const { t } = useTranslation();
  const invalidate = useInvalidateProject(orgId, projectId);
  const existing = formLanguages(form.fields);
  const [lang, setLang] = useState<FormLanguage>(existing[0] ?? "sw");
  const [drafts, setDrafts] = useState<Drafts>(() => draftsFor(form.fields, lang));
  const save = useMutation({
    mutationFn: () =>
      formsApi.update(orgId, projectId, form.id, {
        fields: applyDrafts(form.fields, lang, drafts),
      }),
    onSuccess: async () => {
      await invalidate();
      onDone();
    },
  });
  const set = (path: string, patch: Partial<FieldTranslation>) =>
    setDrafts({ ...drafts, [path]: { ...drafts[path], ...patch } });
  const input = "w-full rounded-md border border-slate-300 px-2 py-1 text-sm font-normal";

  return (
    <div className="space-y-4">
      <p className="text-sm text-slate-600">{t("forms.translations.intro")}</p>
      <label className="flex flex-wrap items-center gap-2 text-sm font-medium text-slate-700">
        {t("forms.translations.language")}
        <select
          className="rounded-md border border-slate-300 px-2 py-1 text-sm"
          value={lang}
          onChange={(e) => {
            const next = e.target.value as FormLanguage;
            setLang(next);
            setDrafts(draftsFor(form.fields, next));
          }}
        >
          {FORM_LANGUAGES.map((l) => (
            <option key={l.code} value={l.code}>
              {l.name}
              {existing.includes(l.code) ? " ✓" : ""}
            </option>
          ))}
        </select>
      </label>
      <ol className="space-y-3">
        {flatten(form.fields).map(([path, field, depth]) => {
          const tr = drafts[path] ?? EMPTY;
          return (
            <li
              key={path}
              className={depth ? "ml-6 border-l-2 border-slate-200 pl-3" : ""}
              aria-label={field.label}
            >
              <p className="text-xs text-slate-500">{field.label}</p>
              <input
                className={input}
                lang={lang}
                value={tr.label}
                placeholder={field.label}
                aria-label={t("forms.translations.label", { label: field.label })}
                onChange={(e) => set(path, { label: e.target.value })}
              />
              {field.hint && (
                <input
                  className={`${input} mt-1 text-xs`}
                  lang={lang}
                  value={tr.hint}
                  placeholder={field.hint}
                  aria-label={t("forms.translations.hint", { label: field.label })}
                  onChange={(e) => set(path, { hint: e.target.value })}
                />
              )}
              {field.options.length > 0 && (
                <div className="mt-1 grid gap-1 sm:grid-cols-2">
                  {field.options.map((option, index) => (
                    <input
                      key={option}
                      className={`${input} text-xs`}
                      lang={lang}
                      value={tr.options[index] ?? ""}
                      placeholder={option}
                      aria-label={t("forms.translations.option", { option })}
                      onChange={(e) =>
                        set(path, {
                          options: tr.options.map((o, i) => (i === index ? e.target.value : o)),
                        })
                      }
                    />
                  ))}
                </div>
              )}
            </li>
          );
        })}
      </ol>
      <ErrorText error={save.error} />
      <div className="flex gap-2">
        <Button onClick={() => save.mutate()} disabled={save.isPending}>
          {t("common.save")}
        </Button>
        <Button variant="ghost" onClick={onDone}>
          {t("common.cancel")}
        </Button>
      </div>
    </div>
  );
}
