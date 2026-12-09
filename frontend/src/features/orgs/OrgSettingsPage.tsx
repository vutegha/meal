import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";
import { useTranslation } from "react-i18next";

import { Button, Card, ErrorText, Field, PageHeader, Select } from "@/components/ui";
import { KOBO_SERVERS, koboApi, type OrgSettings, orgSettingsApi } from "@/lib/api";

import { useCurrentOrg } from "./useCurrentOrg";

const DAYS = [
  { key: "reminder_upcoming_days", max: 30 },
  { key: "reminder_escalation_days", max: 60 },
  { key: "auto_assign_days", max: 60 },
] as const;

/** Connexion KoboToolbox : serveur et jeton personnel (stocké chiffré, jamais réaffiché). */
function KoboCard({ orgId }: { orgId: string }) {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const key = ["orgs", orgId, "kobo"];
  const current = useQuery({ queryKey: key, queryFn: () => koboApi.settings(orgId) });
  const [server, setServer] = useState<string>(KOBO_SERVERS[0]);
  const [custom, setCustom] = useState("");
  const [token, setToken] = useState("");
  const connect = useMutation({
    mutationFn: () =>
      koboApi.connect(orgId, { server: server === "other" ? custom : server, token }),
    onSuccess: (data) => {
      queryClient.setQueryData(key, data);
      setToken("");
    },
  });
  const disconnect = useMutation({
    mutationFn: () => koboApi.disconnect(orgId),
    onSuccess: () => queryClient.setQueryData(key, { server: "", token_set: false }),
  });
  const connected = current.data?.token_set;
  return (
    <Card title={t("orgSettings.kobo.title")}>
      <p className="text-sm text-slate-600">{t("orgSettings.kobo.intro")}</p>
      {connected && (
        <div className="mt-3 flex flex-wrap items-center gap-2 text-sm">
          <p className="flex-1 font-medium text-brand-800">
            ✓ {t("orgSettings.kobo.connected", { server: current.data?.server })}
          </p>
          <Button
            type="button"
            variant="ghost"
            onClick={() => disconnect.mutate()}
            disabled={disconnect.isPending}
          >
            {t("orgSettings.kobo.disconnect")}
          </Button>
        </div>
      )}
      <div className="mt-3 grid gap-3 sm:grid-cols-2">
        <Select
          label={t("orgSettings.kobo.server")}
          value={server}
          onChange={(e) => setServer(e.target.value)}
        >
          {KOBO_SERVERS.map((s) => (
            <option key={s} value={s}>
              {s.replace("https://", "")}
            </option>
          ))}
          <option value="other">{t("orgSettings.kobo.other")}</option>
        </Select>
        {server === "other" && (
          <Field
            label={t("orgSettings.kobo.customServer")}
            placeholder="https://kobo.example.org"
            value={custom}
            onChange={(e) => setCustom(e.target.value)}
          />
        )}
        <Field
          label={t("orgSettings.kobo.token")}
          type="password"
          autoComplete="off"
          value={token}
          onChange={(e) => setToken(e.target.value)}
        />
      </div>
      <p className="mt-1 text-xs text-slate-500">{t("orgSettings.kobo.tokenHint")}</p>
      <ErrorText error={connect.error ?? disconnect.error} />
      <Button
        type="button"
        className="mt-3"
        onClick={() => connect.mutate()}
        disabled={connect.isPending || token.trim().length < 10}
      >
        {connected ? t("orgSettings.kobo.replace") : t("orgSettings.kobo.connect")}
      </Button>
    </Card>
  );
}

/** Réglages de l'espace : langue par défaut, délais des rappels, accès par équipe. */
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
        <Card title={t("orgSettings.access")}>
          <label className="flex items-start gap-3 text-sm text-slate-700">
            <input
              type="checkbox"
              className="mt-1 h-4 w-4 rounded border-slate-300"
              checked={value.project_scoping}
              onChange={(e) => set({ project_scoping: e.target.checked })}
            />
            <span>
              <span className="font-medium text-slate-900">{t("orgSettings.projectScoping")}</span>
              <span className="mt-1 block text-xs text-slate-500">
                {t("orgSettings.projectScopingHint")}
              </span>
            </span>
          </label>
          <label className="mt-4 flex items-start gap-3 text-sm text-slate-700">
            <input
              type="checkbox"
              className="mt-1 h-4 w-4 rounded border-slate-300"
              checked={value.report_review_required}
              onChange={(e) => set({ report_review_required: e.target.checked })}
            />
            <span>
              <span className="font-medium text-slate-900">{t("orgSettings.reportReview")}</span>
              <span className="mt-1 block text-xs text-slate-500">
                {t("orgSettings.reportReviewHint")}
              </span>
            </span>
          </label>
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
      <KoboCard orgId={orgId} />
    </div>
  );
}
