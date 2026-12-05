import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { type FormEvent, useEffect, useState } from "react";
import { useTranslation } from "react-i18next";

import { Icon } from "@/components/icons";
import { Button, Card, ErrorText, Field, PageHeader, Select } from "@/components/ui";
import { mailApi, type MailSettings, type MailSettingsInput, type MailTest } from "@/lib/api";
import { cn } from "@/lib/utils";

import { useCurrentOrg } from "./useCurrentOrg";

const SECURITY = ["auto", "starttls", "ssl", "none"] as const;
const PROVIDERS = ["microsoft", "google"] as const;
type Provider = (typeof PROVIDERS)[number];
type Method = "password" | Provider;
const OAUTH_RESULTS = ["ok", "cancelled", "disabled", "unverified", "failed"] as const;
const PROVIDER_NAMES: Record<Provider, string> = {
  microsoft: "Microsoft",
  google: "Google",
};

function isProvider(value: string): value is Provider {
  return (PROVIDERS as readonly string[]).includes(value);
}

/** Résultat du retour de Microsoft ou Google (?oauth=…). */
function readOAuthResult(): (typeof OAUTH_RESULTS)[number] | null {
  const value = new URLSearchParams(window.location.search).get("oauth");
  if (value === null) return null;
  return (OAUTH_RESULTS as readonly string[]).includes(value)
    ? (value as (typeof OAUTH_RESULTS)[number])
    : "failed";
}

/** Retire ?oauth=… de l'adresse, pour qu'un rechargement ne réaffiche pas le message. */
function clearOAuthResult() {
  const params = new URLSearchParams(window.location.search);
  if (!params.has("oauth")) return;
  params.delete("oauth");
  const rest = params.toString();
  window.history.replaceState(
    window.history.state,
    "",
    `${window.location.pathname}${rest ? `?${rest}` : ""}`,
  );
}

/** Messagerie de l'organisation : expéditeur, adresse de réponse et serveur SMTP propre. */
export function MailSettingsPage() {
  const { t } = useTranslation();
  const { orgId } = useCurrentOrg();
  const queryClient = useQueryClient();
  const key = ["orgs", orgId, "mail-settings"];
  const settings = useQuery({ queryKey: key, queryFn: () => mailApi.get(orgId) });
  const [draft, setDraft] = useState<MailSettingsInput>({});
  const [saved, setSaved] = useState(false);
  const [test, setTest] = useState<MailTest | null>(null);
  const [method, setMethod] = useState<Method | null>(null);
  const [oauthResult] = useState(readOAuthResult);
  useEffect(clearOAuthResult, []);
  const save = useMutation({
    mutationFn: () => mailApi.update(orgId, draft),
    onSuccess: (data) => {
      queryClient.setQueryData(key, data);
      setDraft({});
      setSaved(true);
    },
  });
  const sendTest = useMutation({
    mutationFn: () => mailApi.test(orgId),
    onSuccess: setTest,
  });
  if (settings.isPending) return <p className="text-sm text-slate-500">{t("common.loading")}</p>;
  if (!settings.data) return <ErrorText error={settings.error} />;
  const value = { ...settings.data, ...draft } as MailSettings & MailSettingsInput;
  const set = (patch: MailSettingsInput) => {
    setSaved(false);
    setDraft({ ...draft, ...patch });
  };
  const submit = (event: FormEvent) => {
    event.preventDefault();
    save.mutate();
  };
  const own = settings.data.own_smtp_available;
  const current: Method =
    method ??
    (settings.data.smtp_auth === "oauth" && isProvider(settings.data.oauth_provider)
      ? settings.data.oauth_provider
      : "password");

  return (
    <div className="space-y-6">
      <PageHeader title={t("mail.title")} description={t("mail.intro")} />
      <RouteBanner data={settings.data} />
      {oauthResult && (
        <p
          role="status"
          className={cn(
            "rounded-lg px-3 py-2 text-sm",
            oauthResult === "ok" ? "bg-brand-50 text-brand-900" : "bg-red-50 text-red-800",
          )}
        >
          {t(`mail.oauthResult.${oauthResult}`)}
        </p>
      )}

      <form onSubmit={submit} className="space-y-6">
        <Card title={t("mail.identity")}>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field
              label={t("mail.senderName")}
              placeholder={t("mail.senderNamePlaceholder")}
              maxLength={120}
              value={value.sender_name ?? ""}
              onChange={(e) => set({ sender_name: e.target.value })}
            />
            <Field
              label={t("mail.replyTo")}
              type="email"
              placeholder="contact@organisation.org"
              value={value.reply_to ?? ""}
              onChange={(e) => set({ reply_to: e.target.value })}
            />
          </div>
          <p className="mt-2 text-xs text-slate-500">{t("mail.identityHint")}</p>
        </Card>

        <Card>
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <h2 className="text-base font-semibold tracking-tight text-slate-900">
                {t("mail.server")}
              </h2>
              <p className="mt-1 max-w-2xl text-sm text-slate-600">{t("mail.serverIntro")}</p>
            </div>
            {!own && (
              <span className="rounded-full bg-mango-50 px-2.5 py-1 text-xs font-semibold text-mango-700 ring-1 ring-mango-100">
                {t("mail.institutionOnly")}
              </span>
            )}
          </div>
          {own ? (
            <div className="mt-4 space-y-4">
              <label className="flex items-start gap-2 text-sm">
                <input
                  type="checkbox"
                  className="mt-1"
                  checked={!!value.smtp_enabled}
                  onChange={(e) => set({ smtp_enabled: e.target.checked })}
                />
                <span>
                  {t("mail.useOwn")}
                  <span className="block text-xs text-slate-500">{t("mail.useOwnHint")}</span>
                </span>
              </label>
              <MethodChoice
                value={current}
                onChange={(next) => {
                  setMethod(next);
                  set({ smtp_auth: next === "password" ? "password" : "oauth" });
                }}
              />
              {current === "password" ? (
                <>
                  <div className="grid gap-4 sm:grid-cols-[1fr_8rem_10rem]">
                    <Field
                      label={t("mail.host")}
                      placeholder="smtp.organisation.org"
                      value={value.smtp_host ?? ""}
                      onChange={(e) => set({ smtp_host: e.target.value })}
                    />
                    <Select
                      label={t("mail.port")}
                      value={String(value.smtp_port ?? 587)}
                      onChange={(e) => set({ smtp_port: Number(e.target.value) })}
                    >
                      {[587, 465, 25, 2525].map((port) => (
                        <option key={port} value={port}>
                          {port}
                        </option>
                      ))}
                    </Select>
                    <Select
                      label={t("mail.security")}
                      value={value.smtp_security ?? "auto"}
                      onChange={(e) =>
                        set({ smtp_security: e.target.value as (typeof SECURITY)[number] })
                      }
                    >
                      {SECURITY.map((mode) => (
                        <option key={mode} value={mode}>
                          {t(`mail.securityModes.${mode}`)}
                        </option>
                      ))}
                    </Select>
                  </div>
                  <div className="grid gap-4 sm:grid-cols-3">
                    <Field
                      label={t("mail.user")}
                      autoComplete="off"
                      value={value.smtp_user ?? ""}
                      onChange={(e) => set({ smtp_user: e.target.value })}
                    />
                    <Field
                      label={t("mail.password")}
                      type="password"
                      autoComplete="new-password"
                      placeholder={
                        settings.data.smtp_password_set
                          ? t("mail.passwordKept")
                          : t("mail.passwordNew")
                      }
                      value={draft.smtp_password ?? ""}
                      onChange={(e) => set({ smtp_password: e.target.value })}
                    />
                    <Field
                      label={t("mail.from")}
                      type="email"
                      placeholder="alertes@organisation.org"
                      value={value.smtp_from ?? ""}
                      onChange={(e) => set({ smtp_from: e.target.value })}
                    />
                  </div>
                  <p className="text-xs text-slate-500">{t("mail.serverHint")}</p>
                </>
              ) : (
                <OAuthAccount
                  data={settings.data}
                  provider={current}
                  from={value.smtp_from ?? ""}
                  onFrom={(smtp_from) => set({ smtp_from })}
                />
              )}
            </div>
          ) : (
            <p className="mt-3 text-sm text-slate-600">
              {t("mail.upgrade")}{" "}
              <Link
                to="/orgs/$orgId/billing"
                params={{ orgId }}
                className="font-medium text-brand-700 hover:underline"
              >
                {t("mail.seePlans")}
              </Link>
            </p>
          )}
        </Card>

        <ErrorText error={save.error} />
        {saved && (
          <p role="status" className="text-sm font-medium text-brand-800">
            {t("mail.saved")}
          </p>
        )}
        <div className="flex flex-wrap gap-2">
          <Button type="submit" disabled={save.isPending || Object.keys(draft).length === 0}>
            {t("common.save")}
          </Button>
          <Button
            type="button"
            variant="ghost"
            className="border border-slate-200"
            disabled={sendTest.isPending || Object.keys(draft).length > 0}
            onClick={() => sendTest.mutate()}
          >
            <Icon name="inbox" />
            {t("mail.test")}
          </Button>
        </div>
        <ErrorText error={sendTest.error} />
        {test && (
          <p
            role="status"
            className={cn(
              "rounded-lg px-3 py-2 text-sm",
              test.ok ? "bg-brand-50 text-brand-900" : "bg-red-50 text-red-800",
            )}
          >
            {test.ok
              ? t("mail.testOk", { to: test.to })
              : t("mail.testFailed", { detail: test.detail })}
          </p>
        )}
      </form>
    </div>
  );
}

function RouteBanner({ data }: { data: MailSettings }) {
  const { t } = useTranslation();
  const tone =
    data.route === "none"
      ? "border-mango-100 bg-mango-50 text-mango-700"
      : "border-brand-100 bg-brand-50 text-brand-900";
  return (
    <p className={cn("flex items-start gap-2 rounded-xl border px-4 py-3 text-sm", tone)}>
      <Icon name={data.route === "none" ? "alert" : "check"} className="mt-0.5 size-4 shrink-0" />
      <span>{t(`mail.route.${data.route}`)}</span>
    </p>
  );
}

function MethodChoice({ value, onChange }: { value: Method; onChange: (next: Method) => void }) {
  const { t } = useTranslation();
  const methods: Method[] = ["password", ...PROVIDERS];
  return (
    <fieldset>
      <legend className="text-sm font-medium text-slate-700">{t("mail.method")}</legend>
      <div className="mt-2 flex flex-wrap gap-2">
        {methods.map((m) => (
          <label
            key={m}
            className={cn(
              "flex cursor-pointer items-center gap-2 rounded-lg border px-3 py-2 text-sm",
              value === m
                ? "border-brand-300 bg-brand-50 text-brand-900"
                : "border-slate-200 text-slate-700 hover:bg-slate-50",
            )}
          >
            <input
              type="radio"
              name="smtp-method"
              className="sr-only"
              checked={value === m}
              onChange={() => onChange(m)}
            />
            {t(`mail.methods.${m}`)}
          </label>
        ))}
      </div>
      <p className="mt-2 text-xs text-slate-500">{t("mail.methodHint")}</p>
    </fieldset>
  );
}

/** Compte Microsoft 365 ou Google Workspace qui envoie les e-mails (connexion OAuth). */
function OAuthAccount({
  data,
  provider,
  from,
  onFrom,
}: {
  data: MailSettings;
  provider: Provider;
  from: string;
  onFrom: (value: string) => void;
}) {
  const { t, i18n } = useTranslation();
  const { orgId } = useCurrentOrg();
  const queryClient = useQueryClient();
  const name = PROVIDER_NAMES[provider];
  const start = useMutation({
    mutationFn: () => mailApi.oauthStart(orgId, provider, data.oauth_email),
    onSuccess: ({ url }) => window.location.assign(url),
  });
  const disconnect = useMutation({
    mutationFn: () => mailApi.oauthDisconnect(orgId),
    onSuccess: (next) => queryClient.setQueryData(["orgs", orgId, "mail-settings"], next),
  });
  if (!data.oauth_providers.includes(provider)) {
    return (
      <p className="rounded-lg bg-mango-50 px-3 py-2 text-sm text-mango-700">
        {t("mail.oauthUnavailable", { provider: name })}
      </p>
    );
  }
  const connected = data.oauth_provider === provider && data.oauth_email !== "";
  return (
    <div className="space-y-4">
      <p className="text-sm text-slate-600">{t("mail.oauthIntro", { provider: name })}</p>
      {connected && (
        <p className="flex flex-wrap items-center gap-2 rounded-lg bg-brand-50 px-3 py-2 text-sm text-brand-900">
          <Icon name="check" className="size-4 shrink-0" />
          <span className="font-medium">
            {t("mail.oauthConnected", { email: data.oauth_email })}
          </span>
          {data.oauth_connected_at && (
            <span className="text-brand-800/80">
              {t("mail.oauthConnectedSince", {
                date: new Date(data.oauth_connected_at).toLocaleDateString(i18n.language),
              })}
            </span>
          )}
        </p>
      )}
      <div className="flex flex-wrap gap-2">
        <Button type="button" disabled={start.isPending} onClick={() => start.mutate()}>
          {connected ? t("mail.oauthReconnect") : t("mail.oauthConnect", { provider: name })}
        </Button>
        {connected && (
          <Button
            type="button"
            variant="ghost"
            className="border border-slate-200"
            disabled={disconnect.isPending}
            onClick={() => disconnect.mutate()}
          >
            {t("mail.oauthDisconnect")}
          </Button>
        )}
      </div>
      <ErrorText error={start.error ?? disconnect.error} />
      <div className="max-w-sm">
        <Field
          label={t("mail.from")}
          type="email"
          placeholder={data.oauth_email || "alertes@organisation.org"}
          value={from}
          onChange={(e) => onFrom(e.target.value)}
        />
        <p className="mt-1 text-xs text-slate-500">{t("mail.oauthFromHint", { provider: name })}</p>
      </div>
    </div>
  );
}
