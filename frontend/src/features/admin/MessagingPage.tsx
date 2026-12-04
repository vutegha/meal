import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";
import { useTranslation } from "react-i18next";

import { Button, Card, ErrorText, Field, Select } from "@/components/ui";
import {
  type MessagingOverview,
  type MessagingSettings,
  type MessagingTestIn,
  messagingApi,
} from "@/lib/messaging";

import { BackOfficeTitle } from "./BackOfficeLayout";

const KEY = ["admin", "messaging"];

/** Messagerie : WhatsApp (Meta) par défaut, repli SMS puis e-mail ; état, réglages, essais. */
export function MessagingPage() {
  const { t } = useTranslation();
  const overview = useQuery({ queryKey: KEY, queryFn: messagingApi.overview });
  return (
    <>
      <BackOfficeTitle
        title={t("backoffice.nav.messaging")}
        subtitle={t("backoffice.messaging.intro")}
      />
      <ErrorText error={overview.error} />
      {overview.data && (
        <div className="space-y-6">
          <WhatsAppCard data={overview.data} />
          <SettingsCard key={JSON.stringify(overview.data.settings)} data={overview.data} />
          <OtherChannelsCard data={overview.data} />
          <TestCard />
        </div>
      )}
    </>
  );
}

function Flag({ ok, label }: { ok: boolean; label: string }) {
  return (
    <li className="flex items-center gap-2 text-sm">
      <span
        aria-hidden
        className={`inline-block size-2.5 rounded-full ${ok ? "bg-emerald-500" : "bg-slate-300"}`}
      />
      <span className={ok ? "text-slate-800" : "text-slate-500"}>{label}</span>
      <span className="sr-only">{ok ? "✓" : "✗"}</span>
    </li>
  );
}

function WhatsAppCard({ data }: { data: MessagingOverview }) {
  const { t } = useTranslation();
  const w = data.whatsapp;
  const check = useMutation({ mutationFn: messagingApi.check });
  const flags = [
    ["WHATSAPP_TOKEN", w.token_set],
    ["WHATSAPP_PHONE_NUMBER_ID", w.phone_number_id_set],
    ["WHATSAPP_APP_SECRET", w.app_secret_set],
    ["WHATSAPP_VERIFY_TOKEN", w.verify_token_set],
    ["WHATSAPP_BUSINESS_ACCOUNT_ID", w.business_account_id_set],
  ] as const;
  const sent = data.last_30_days.filter((row) => row.channel === "whatsapp");
  return (
    <Card title={t("backoffice.messaging.whatsappTitle")}>
      <div className="space-y-4">
        <p className="text-sm">
          <span className="font-medium">{t("backoffice.messaging.provider")} : </span>
          {t(`backoffice.messaging.providers.${w.provider}`, { defaultValue: w.provider })}
          {" · "}
          <span className="text-slate-500">API {w.api_version}</span>
        </p>
        {w.error && <p className="text-sm text-red-700">{w.error}</p>}
        <ul className="grid gap-1 sm:grid-cols-2">
          {flags.map(([name, ok]) => (
            <Flag key={name} ok={ok} label={name} />
          ))}
        </ul>
        <div className="space-y-1">
          <p className="text-sm font-medium text-slate-800">{t("backoffice.messaging.webhook")}</p>
          <code className="block overflow-x-auto rounded bg-slate-100 px-2 py-1 text-xs break-all">
            {w.webhook_url}
          </code>
          <p className="text-xs text-slate-500">
            {w.webhook_ready
              ? t("backoffice.messaging.webhookReady")
              : t("backoffice.messaging.webhookMissing")}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <Button onClick={() => check.mutate()} disabled={check.isPending}>
            {check.isPending ? t("backoffice.messaging.checking") : t("backoffice.messaging.check")}
          </Button>
          <a
            href={data.meta_status_url}
            target="_blank"
            rel="noreferrer"
            className="text-sm font-medium text-brand-700 hover:underline"
          >
            {t("backoffice.messaging.metaStatus")} ↗
          </a>
        </div>
        <ErrorText error={check.error} />
        {check.data && !check.data.ok && <p className="text-sm text-red-700">{check.data.error}</p>}
        {check.data?.ok && check.data.phone && (
          <div className="space-y-2 rounded-md border border-emerald-200 bg-emerald-50 p-3 text-sm">
            <p className="font-medium text-emerald-900">
              {t("backoffice.messaging.connected", {
                name: String(check.data.phone.verified_name ?? ""),
                phone: String(check.data.phone.display_phone_number ?? ""),
              })}
            </p>
            {check.data.phone.quality_rating != null && (
              <p className="text-emerald-900">
                {t("backoffice.messaging.quality", {
                  value: String(check.data.phone.quality_rating),
                })}
              </p>
            )}
            {check.data.templates_error && (
              <p className="text-amber-800">{check.data.templates_error}</p>
            )}
            {(check.data.templates ?? []).length > 0 && (
              <ul className="space-y-0.5">
                {(check.data.templates ?? []).map((tpl) => (
                  <li key={`${String(tpl.name)}-${String(tpl.language)}`} className="text-xs">
                    <code>{String(tpl.name)}</code> ({String(tpl.language)}) ·{" "}
                    {String(tpl.category ?? "")} · <strong>{String(tpl.status ?? "")}</strong>
                  </li>
                ))}
              </ul>
            )}
          </div>
        )}
        {sent.length > 0 && (
          <p className="text-xs text-slate-500">
            {t("backoffice.messaging.last30")}{" "}
            {sent
              .map(
                (row) =>
                  `${t(`feedback.sms.status.${row.status}`, { defaultValue: row.status })} ${row.count}`,
              )
              .join(" · ")}
          </p>
        )}
        <p className="text-xs text-slate-500">{t("backoffice.messaging.guide")}</p>
      </div>
    </Card>
  );
}

function SettingsCard({ data }: { data: MessagingOverview }) {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const [values, setValues] = useState<MessagingSettings>(data.settings);
  const set = (patch: Partial<MessagingSettings>) => setValues({ ...values, ...patch });
  const save = useMutation({
    mutationFn: () => messagingApi.save(values),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: KEY }),
  });
  const submit = (event: FormEvent) => {
    event.preventDefault();
    save.mutate();
  };
  return (
    <Card title={t("backoffice.messaging.settingsTitle")}>
      <form onSubmit={submit} className="space-y-4">
        <Select
          label={t("backoffice.messaging.defaultChannel")}
          value={values.default_channel}
          onChange={(e) =>
            set({ default_channel: e.target.value as MessagingSettings["default_channel"] })
          }
        >
          <option value="whatsapp">WhatsApp</option>
          <option value="sms">SMS</option>
        </Select>
        <label className="flex items-start gap-2 text-sm">
          <input
            type="checkbox"
            className="mt-0.5"
            checked={values.fallback_sms}
            onChange={(e) => set({ fallback_sms: e.target.checked })}
          />
          <span>{t("backoffice.messaging.fallbackSms")}</span>
        </label>
        <label className="flex items-start gap-2 text-sm">
          <input
            type="checkbox"
            className="mt-0.5"
            checked={values.fallback_email}
            onChange={(e) => set({ fallback_email: e.target.checked })}
          />
          <span>{t("backoffice.messaging.fallbackEmail")}</span>
        </label>
        <div className="grid gap-3 sm:grid-cols-2">
          <Field
            label={t("backoffice.messaging.templateFollowup")}
            hint={t("backoffice.messaging.templateFollowupHint")}
            value={values.template_followup}
            onChange={(e) => set({ template_followup: e.target.value })}
          />
          <Field
            label={t("backoffice.messaging.templateAlert")}
            hint={t("backoffice.messaging.templateAlertHint")}
            value={values.template_alert}
            onChange={(e) => set({ template_alert: e.target.value })}
          />
        </div>
        <Field
          label={t("backoffice.messaging.templateLanguages")}
          hint={t("backoffice.messaging.templateLanguagesHint")}
          value={(values.template_languages ?? []).join(", ")}
          onChange={(e) => set({ template_languages: e.target.value.split(",") })}
        />
        <ErrorText error={save.error} />
        <div className="flex items-center gap-3">
          <Button type="submit" disabled={save.isPending}>
            {t("backoffice.messaging.save")}
          </Button>
          {save.isSuccess && (
            <span role="status" className="text-sm text-emerald-700">
              {t("backoffice.messaging.saved")}
            </span>
          )}
        </div>
      </form>
    </Card>
  );
}

function OtherChannelsCard({ data }: { data: MessagingOverview }) {
  const { t } = useTranslation();
  const { sms, email } = data;
  return (
    <Card title={t("backoffice.messaging.fallbacksTitle")}>
      <div className="grid gap-6 sm:grid-cols-2">
        <div className="space-y-1 text-sm">
          <p className="font-medium">SMS</p>
          <p>
            {t("backoffice.messaging.provider")} :{" "}
            {t(`backoffice.messaging.providers.${sms.provider}`, { defaultValue: sms.provider })}
          </p>
          {sms.error && <p className="text-red-700">{sms.error}</p>}
        </div>
        <div className="space-y-1 text-sm">
          <p className="font-medium">{t("backoffice.messaging.email")}</p>
          {email.configured ? (
            <>
              <p>
                {email.host}:{email.port} · {email.security.toUpperCase()}
              </p>
              <p className="text-slate-600">
                {t("backoffice.messaging.sender")} : {email.sender || "—"}
              </p>
              <ul>
                <Flag ok={email.user_set} label="SMTP_USER" />
                <Flag ok={email.password_set} label="SMTP_PASSWORD" />
              </ul>
            </>
          ) : (
            <p className="text-amber-800">{t("backoffice.messaging.emailMissing")}</p>
          )}
        </div>
      </div>
      <p className="mt-4 text-xs text-slate-500">
        {t("backoffice.messaging.phoneUsers", { count: data.users_with_phone_alerts })}
      </p>
    </Card>
  );
}

function TestCard() {
  const { t } = useTranslation();
  const [body, setBody] = useState<MessagingTestIn>({
    channel: "whatsapp",
    to: "",
    template: "",
    language: "",
  });
  const send = useMutation({ mutationFn: () => messagingApi.test(body) });
  const submit = (event: FormEvent) => {
    event.preventDefault();
    send.mutate();
  };
  return (
    <Card title={t("backoffice.messaging.testTitle")}>
      <form onSubmit={submit} className="space-y-3">
        <p className="text-sm text-slate-600">{t("backoffice.messaging.testIntro")}</p>
        <div className="grid gap-3 sm:grid-cols-3">
          <Select
            label={t("backoffice.messaging.testChannel")}
            value={body.channel}
            onChange={(e) =>
              setBody({ ...body, channel: e.target.value as MessagingTestIn["channel"] })
            }
          >
            <option value="whatsapp">WhatsApp</option>
            <option value="sms">SMS</option>
            <option value="email">{t("backoffice.messaging.email")}</option>
          </Select>
          <Field
            label={t("backoffice.messaging.testTo")}
            required
            value={body.to}
            onChange={(e) => setBody({ ...body, to: e.target.value })}
          />
          {body.channel === "whatsapp" && (
            <Field
              label={t("backoffice.messaging.testTemplate")}
              placeholder="hello_world"
              value={body.template ?? ""}
              onChange={(e) => setBody({ ...body, template: e.target.value })}
            />
          )}
        </div>
        <ErrorText error={send.error} />
        {send.data && (
          <p
            role="status"
            className={`text-sm ${send.data.ok ? "text-emerald-700" : "text-red-700"}`}
          >
            {send.data.ok ? t("backoffice.messaging.testOk") : send.data.detail}
          </p>
        )}
        <Button type="submit" disabled={send.isPending || !body.to.trim()}>
          {t("backoffice.messaging.testSend")}
        </Button>
      </form>
    </Card>
  );
}
