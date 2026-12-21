import { useMutation, useQuery, useQueryClient, useSuspenseQuery } from "@tanstack/react-query";
import { useNavigate } from "@tanstack/react-router";
import { type FormEvent, useState } from "react";
import { useTranslation } from "react-i18next";

import { Button, Card, ErrorText, Field, PageHeader } from "@/components/ui";
import { api, type Me } from "@/lib/api";
import { meQuery } from "@/lib/queries";
import { endSession } from "@/lib/session";
import { LanguageSwitcher } from "@/components/LanguageSwitcher";

import { EmailCodeButton } from "./EmailCodeButton";
import { SecurityEvents } from "./SecurityEvents";
import { asksCode, codeHintKey } from "@/lib/mfa";
import { TwoFactorSection } from "./TwoFactorSection";

/** Mon compte : mot de passe, double authentification et sessions ouvertes. */
export function AccountPage() {
  const { t } = useTranslation();
  const { data: me } = useSuspenseQuery(meQuery);
  return (
    <div className="space-y-6">
      <PageHeader title={t("account.title")} />
      {me.must_change_password && (
        <p role="status" className="rounded-md bg-amber-50 px-3 py-2 text-sm text-amber-900">
          {t("account.mustChange")}
        </p>
      )}
      <Card title={t("language.title")}>
        <div className="space-y-3">
          <p className="text-sm text-slate-600">{t("language.intro")}</p>
          <LanguageSwitcher />
        </div>
      </Card>
      <NotificationsCard
        alerts={me.email_alerts}
        digest={me.email_digest}
        planning={me.email_planning}
      />
      <PhoneAlertsCard phone={me.phone ?? ""} enabled={me.phone_alerts ?? false} />
      <PasswordCard />
      <TwoFactorSection me={me} />
      <SessionsCard />
      <SecurityCard />
      <DeleteAccountCard me={me} />
    </div>
  );
}

function PasswordCard() {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const [form, setForm] = useState({ current: "", next: "" });
  const change = useMutation({
    mutationFn: () => api.changePassword(form.current, form.next),
    onSuccess: async () => {
      setForm({ current: "", next: "" });
      await queryClient.invalidateQueries({ queryKey: ["me"] });
      await queryClient.invalidateQueries({ queryKey: ["sessions"] });
    },
  });
  const submit = (event: FormEvent) => {
    event.preventDefault();
    change.mutate();
  };
  return (
    <Card title={t("account.password")}>
      <form onSubmit={submit} className="grid gap-3 sm:grid-cols-2">
        <Field
          label={t("account.currentPassword")}
          type="password"
          autoComplete="current-password"
          required
          value={form.current}
          onChange={(e) => setForm({ ...form, current: e.target.value })}
        />
        <Field
          label={t("account.newPassword")}
          type="password"
          autoComplete="new-password"
          minLength={8}
          required
          value={form.next}
          onChange={(e) => setForm({ ...form, next: e.target.value })}
        />
        <div className="space-y-2 sm:col-span-2">
          <p className="text-xs text-slate-500">{t("account.passwordHint")}</p>
          <ErrorText error={change.error} />
          {change.isSuccess && (
            <p role="status" className="text-sm text-emerald-700">
              {t("account.passwordChanged")}
            </p>
          )}
          <Button type="submit" disabled={change.isPending}>
            {t("account.changePassword")}
          </Button>
        </div>
      </form>
    </Card>
  );
}

function DeleteAccountCard({ me }: { me: Me }) {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const [password, setPassword] = useState("");
  const [code, setCode] = useState("");
  const remove = useMutation({
    mutationFn: () => api.deleteAccount(password, code),
    onSuccess: async () => {
      await endSession(queryClient);
      await navigate({ to: "/" });
    },
  });
  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (window.confirm(t("account.deleteConfirm"))) remove.mutate();
  };
  return (
    <Card title={t("account.delete")}>
      <form onSubmit={submit} className="space-y-3">
        <p className="text-sm text-slate-600">{t("account.deleteIntro")}</p>
        <div className="grid gap-3 sm:grid-cols-2">
          <Field
            label={t("account.confirmPassword")}
            type="password"
            autoComplete="current-password"
            required
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
          {asksCode(me) && (
            <Field
              label={t("auth.otpCode")}
              hint={t(codeHintKey(me))}
              autoComplete="one-time-code"
              required
              value={code}
              onChange={(e) => setCode(e.target.value)}
            />
          )}
        </div>
        {me.email_otp_enabled && <EmailCodeButton />}
        <ErrorText error={remove.error} />
        <Button type="submit" variant="danger" disabled={remove.isPending}>
          {t("account.deleteAction")}
        </Button>
      </form>
    </Card>
  );
}

function SecurityCard() {
  const { t } = useTranslation();
  const events = useQuery({ queryKey: ["security-events"], queryFn: api.securityEvents });
  return (
    <Card title={t("security.title")}>
      <p className="mb-2 text-sm text-slate-600">{t("security.intro")}</p>
      <ErrorText error={events.error} />
      {events.data && <SecurityEvents events={events.data} />}
    </Card>
  );
}

function SessionsCard() {
  const { t, i18n } = useTranslation();
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const sessions = useQuery({ queryKey: ["sessions"], queryFn: api.sessions });
  const logoutAll = useMutation({
    mutationFn: api.logoutAll,
    onSuccess: async () => {
      await endSession(queryClient);
      await navigate({ to: "/login" });
    },
  });
  const revoke = useMutation({
    mutationFn: api.revokeSession,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["sessions"] }),
  });
  const date = (value: string) =>
    new Date(value).toLocaleString(i18n.language, { dateStyle: "medium", timeStyle: "short" });
  return (
    <Card title={t("account.sessions")}>
      <ul className="divide-y divide-slate-100">
        {sessions.data?.map((s) => (
          <li key={s.id} className="flex items-center gap-3 py-2 text-sm">
            <div className="min-w-0 flex-1">
              <p className="truncate font-medium">
                {s.user_agent || t("account.unknownDevice")}
                {s.current && (
                  <span className="ml-2 text-xs text-emerald-700">{t("account.thisDevice")}</span>
                )}
              </p>
              <p className="text-xs text-slate-500">
                {t("account.openedOn", { date: date(s.created_at) })}
              </p>
            </div>
            {!s.current && (
              <button
                type="button"
                className="shrink-0 rounded px-2 py-1 text-xs font-medium text-red-700 hover:bg-red-50"
                disabled={revoke.isPending}
                onClick={() => revoke.mutate(s.id)}
              >
                {t("account.revokeSession")}
              </button>
            )}
          </li>
        ))}
      </ul>
      <ErrorText error={sessions.error ?? revoke.error ?? logoutAll.error} />
      <Button variant="danger" className="mt-3" onClick={() => logoutAll.mutate()}>
        {t("account.logoutAll")}
      </Button>
    </Card>
  );
}

/** E-mails de notification : alertes immédiates et résumé du lundi. */
function NotificationsCard({
  alerts,
  digest,
  planning,
}: {
  alerts: boolean;
  digest: boolean;
  planning: boolean;
}) {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const save = useMutation({
    mutationFn: (body: {
      email_alerts?: boolean;
      email_digest?: boolean;
      email_planning?: boolean;
    }) => api.updateMe(body),
    onSuccess: (me) => queryClient.setQueryData(meQuery.queryKey, me),
  });
  const options = [
    { key: "email_alerts", checked: alerts, label: t("notifications.emailAlerts") },
    { key: "email_digest", checked: digest, label: t("notifications.emailDigest") },
    { key: "email_planning", checked: planning, label: t("notifications.emailPlanning") },
  ] as const;
  return (
    <Card title={t("notifications.emailTitle")}>
      <div className="space-y-3">
        <p className="text-sm text-slate-600">{t("notifications.emailIntro")}</p>
        {options.map((option) => (
          <label key={option.key} className="flex items-start gap-2 text-sm text-slate-800">
            <input
              type="checkbox"
              className="mt-0.5"
              checked={option.checked}
              disabled={save.isPending}
              onChange={(e) => save.mutate({ [option.key]: e.target.checked })}
            />
            <span>{option.label}</span>
          </label>
        ))}
        <ErrorText error={save.error} />
      </div>
    </Card>
  );
}

/** Alertes sur WhatsApp (repli SMS) : numéro de la personne et son accord explicite. */
function PhoneAlertsCard({ phone, enabled }: { phone: string; enabled: boolean }) {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const [value, setValue] = useState(phone);
  // Ce qui vient d'être enregistré, affiché sous le champ (le numéro est remis en forme).
  const [saved, setSaved] = useState<string | null>(null);
  const save = useMutation({
    mutationFn: (body: { phone?: string; phone_alerts?: boolean }) => api.updateMe(body),
    onSuccess: (me, body) => {
      queryClient.setQueryData(meQuery.queryKey, me);
      setValue(me.phone ?? "");
      if (body.phone !== undefined)
        setSaved(me.phone ? t("notifications.phoneSaved", { phone: me.phone }) : null);
    },
  });
  const submit = (event: FormEvent) => {
    event.preventDefault();
    setSaved(null);
    save.mutate({ phone: value.trim() });
  };
  // Erreur du numéro : sous le champ ; celle de la case à cocher : sous la case.
  const phoneError =
    save.error && save.variables?.phone !== undefined ? (save.error as Error).message : undefined;
  return (
    <Card title={t("notifications.phoneTitle")}>
      <div className="space-y-3">
        <p className="text-sm text-slate-600">{t("notifications.phoneIntro")}</p>
        <form onSubmit={submit} className="flex flex-wrap items-end gap-2">
          <div className="min-w-0 flex-1">
            <Field
              label={t("notifications.phone")}
              hint={t("notifications.phoneHint")}
              type="tel"
              autoComplete="tel"
              inputMode="tel"
              value={value}
              error={phoneError}
              onChange={(e) => {
                setValue(e.target.value);
                setSaved(null);
              }}
            />
          </div>
          <Button type="submit" disabled={save.isPending || value === phone}>
            {t("notifications.phoneSave")}
          </Button>
        </form>
        <label className="flex items-start gap-2 text-sm text-slate-800">
          <input
            type="checkbox"
            className="mt-0.5"
            checked={enabled}
            disabled={save.isPending || !phone}
            onChange={(e) => save.mutate({ phone_alerts: e.target.checked })}
          />
          <span>{t("notifications.phoneAlerts")}</span>
        </label>
        {saved && (
          <p role="status" className="text-sm text-emerald-700">
            {saved}
          </p>
        )}
        {!phoneError && <ErrorText error={save.error} />}
      </div>
    </Card>
  );
}
