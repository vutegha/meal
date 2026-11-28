import { type FormEvent, useId, useState } from "react";
import { useTranslation } from "react-i18next";

import { Button, ErrorText, Field, Select } from "@/components/ui";
import { Textarea } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { DRAFT_LANGUAGES, type DraftInput, type DraftLanguage } from "@/lib/drafting";

/** Cadrage d'un brouillon : titre, bailleur visé, langue du document et note de cadrage. */
export function DraftForm({
  initial,
  submitLabel,
  pending,
  error,
  onSubmit,
  onCancel,
}: {
  initial: DraftInput;
  submitLabel: string;
  pending: boolean;
  error: unknown;
  onSubmit: (values: DraftInput) => void;
  onCancel: () => void;
}) {
  const { t } = useTranslation();
  const briefId = useId();
  const [form, setForm] = useState(initial);
  const submit = (event: FormEvent) => {
    event.preventDefault();
    onSubmit(form);
  };

  return (
    <form onSubmit={submit} className="space-y-3">
      <Field
        label={t("drafting.fields.title")}
        required
        minLength={2}
        maxLength={300}
        value={form.title}
        onChange={(e) => setForm({ ...form, title: e.target.value })}
      />
      <div className="grid gap-3 sm:grid-cols-[1fr_12rem]">
        <Field
          label={t("drafting.fields.donor")}
          hint={t("drafting.fields.donorHint")}
          maxLength={200}
          value={form.donor}
          onChange={(e) => setForm({ ...form, donor: e.target.value })}
        />
        <Select
          label={t("drafting.fields.language")}
          value={form.language}
          onChange={(e) => setForm({ ...form, language: e.target.value as DraftLanguage })}
        >
          {DRAFT_LANGUAGES.map((language) => (
            <option key={language} value={language}>
              {t(`drafting.languages.${language}`)}
            </option>
          ))}
        </Select>
      </div>
      <div className="space-y-1">
        <Label htmlFor={briefId}>{t("drafting.fields.brief")}</Label>
        <Textarea
          id={briefId}
          rows={7}
          maxLength={20000}
          value={form.brief}
          onChange={(e) => setForm({ ...form, brief: e.target.value })}
        />
        <p className="text-xs text-slate-500">{t("drafting.fields.briefHint")}</p>
      </div>
      <ErrorText error={error} />
      <div className="flex flex-wrap gap-2">
        <Button type="submit" disabled={pending}>
          {submitLabel}
        </Button>
        <Button type="button" variant="ghost" onClick={onCancel}>
          {t("common.cancel")}
        </Button>
      </div>
    </form>
  );
}
