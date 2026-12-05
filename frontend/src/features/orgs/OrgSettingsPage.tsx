import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";
import { useTranslation } from "react-i18next";

import { Button, Card, ErrorText, Field, PageHeader, Select } from "@/components/ui";
import { type OrgSettings, orgSettingsApi } from "@/lib/api";

import { useCurrentOrg } from "./useCurrentOrg";

const DAYS = [
  { key: "reminder_upcoming_days", max: 30 },
  { key: "reminder_escalation_days", max: 60 },
  { key: "auto_assign_days", max: 60 },
] as const;

/** Réglages de l'espace : langue par défaut et délais des rappels. */
export function OrgSettingsPage() {
  const { t } = useTranslation();
  const { orgId } = useCurrentOrg();
  const queryClient = useQueryClient();
  const key = ["orgs", orgId, "settings"];
  const settings = useQuery({ queryKey: key, queryFn: () => orgSettingsApi.get(orgId) });
  const [draft, setDraft] = useState<Partial<OrgSettings>>({});
  const [saved, setSaved] = useState(false);
  const save = useMutation({
    mutationFn: () => orgSettingsApi.update(orgId, draft),
    onSuccess: (data) => {
      queryClient.setQueryData(key, data);
      setDraft({});
      setSaved(true);
    },
  });
  if (settings.isPending) return <p className="text-sm text-slate-500">{t("common.loading")}</p>;
  if (!settings.data) return <ErrorText error={settings.error} />;
  const value = { ...settings.data, ...draft };
  const set = (patch: Partial<OrgSettings>) => {
    setSaved(false);
    setDraft({ ...draft, ...patch });
  };
  const submit = (event: FormEvent) => {
    event.preventDefault();
    save.mutate();
  };

  return (
    <div className="space-y-6">
      <PageHeader title={t("orgSettings.title")} description={t("orgSettings.intro")} />
      <form onSubmit={submit} className="space-y-6">
        <Card title={t("orgSettings.language")}>
          <div className="max-w-xs">
            <Select
              label={t("orgSettings.defaultLanguage")}
              value={value.default_language}
              onChange={(e) => set({ default_language: e.target.value as "fr" | "en" })}
            >
              <option value="fr">Français</option>
              <option value="en">English</option>
            </Select>
          </div>
          <p className="mt-2 text-xs text-slate-500">{t("orgSettings.languageHint")}</p>
        </Card>
        <Card title={t("orgSettings.reminders")}>
          <div className="grid gap-4 sm:grid-cols-3">
            {DAYS.map(({ key: field, max }) => (
              <div key={field}>
                <Field
                  label={t(`orgSettings.days.${field}`)}
                  type="number"
                  min={1}
                  max={max}
                  required
                  value={String(value[field])}
                  onChange={(e) => set({ [field]: Number(e.target.value) })}
                />
                <p className="mt-1 text-xs text-slate-500">{t(`orgSettings.hints.${field}`)}</p>
              </div>
            ))}
          </div>
        </Card>
        <ErrorText error={save.error} />
        {saved && (
          <p role="status" className="text-sm font-medium text-brand-800">
            {t("orgSettings.saved")}
          </p>
        )}
        <Button type="submit" disabled={save.isPending || Object.keys(draft).length === 0}>
          {t("common.save")}
        </Button>
      </form>
    </div>
  );
}
