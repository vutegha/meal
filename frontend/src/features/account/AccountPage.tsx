import { useMutation, useQuery, useQueryClient, useSuspenseQuery } from "@tanstack/react-query";
import { useNavigate } from "@tanstack/react-router";
import { type FormEvent, useState } from "react";
import { useTranslation } from "react-i18next";

import { Button, Card, ErrorText, Field } from "@/components/ui";
import { api, type RecoveryCodes, type TotpSetup } from "@/lib/api";
import { meQuery } from "@/lib/queries";
import { endSession } from "@/lib/session";
import { LanguageSwitcher } from "@/components/LanguageSwitcher";

/** Mon compte : mot de passe, double authentification et sessions ouvertes. */
export function AccountPage() {
  const { t } = useTranslation();
  const { data: me } = useSuspenseQuery(meQuery);
  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-bold tracking-tight text-slate-900">{t("account.title")}</h1>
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
      <NotificationsCard alerts={me.email_alerts} digest={me.email_digest} />
      <PhoneAlertsCard phone={me.phone ?? ""} enabled={me.phone_alerts ?? false} />
      <PasswordCard />
      <TotpCard enabled={me.totp_enabled} codesLeft={me.recovery_codes_left} />
      <SessionsCard />
      <DeleteAccountCard totp={me.totp_enabled} />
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

function TotpCard({ enabled, codesLeft }: { enabled: boolean; codesLeft: number }) {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const [setup, setSetup] = useState<TotpSetup | null>(null);
  const [code, setCode] = useState("");
  // Codes de secours tout juste créés : montrés une seule fois.
  const [codes, setCodes] = useState<string[] | null>(null);
  const done = async () => {
    setSetup(null);
    setCode("");
    await queryClient.invalidateQueries({ queryKey: ["me"] });
  };
  const showCodes = async (result: RecoveryCodes) => {
    setCodes(result.recovery_codes);
    await done();
  };
  const start = useMutation({ mutationFn: api.totpSetup, onSuccess: setSetup });
  const enable = useMutation({ mutationFn: () => api.totpEnable(code), onSuccess: showCodes });
  const renew = useMutation({
    mutationFn: () => api.totpRecoveryCodes(code),
    onSuccess: showCodes,
  });
  const disable = useMutation({ mutationFn: () => api.totpDisable(code), onSuccess: done });

  const codeField = (hint?: string) => (
    <Field
      label={t("auth.otpCode")}
      hint={hint}
      autoComplete="one-time-code"
      required
      value={code}
      onChange={(e) => setCode(e.target.value)}
    />
  );

  if (codes) {
    return (
      <Card title={t("account.recoveryTitle")}>
        <p className="mb-3 text-sm text-slate-600">{t("account.recoveryIntro")}</p>
        <ul className="mb-4 grid max-w-sm grid-cols-2 gap-2 font-mono text-sm">
          {codes.map((c) => (
            <li key={c} className="rounded bg-slate-100 px-2 py-1 text-center">
              {c}
            </li>
          ))}
        </ul>
        <div className="flex flex-wrap gap-2">
          <Button
            variant="ghost"
            onClick={() => void navigator.clipboard?.writeText(codes.join("\n"))}
          >
            {t("account.recoveryCopy")}
          </Button>
          <Button onClick={() => setCodes(null)}>{t("account.recoveryDone")}</Button>
        </div>
      </Card>
    );
  }

  return (
    <Card title={t("account.totp")}>
      <p className="mb-3 text-sm text-slate-600">
        {enabled ? t("account.totpOn") : t("account.totpIntro")}
      </p>
      {enabled ? (
        <form
          onSubmit={(event: FormEvent) => {
            event.preventDefault();
            renew.mutate();
          }}
          className="max-w-md space-y-3"
        >
          <p className={codesLeft <= 3 ? "text-sm text-amber-700" : "text-sm text-slate-600"}>
            {t("account.recoveryLeft", { count: codesLeft })}
            {codesLeft <= 3 && <span className="block">{t("account.recoveryLow")}</span>}
          </p>
          {codeField(t("account.recoveryHint"))}
          <ErrorText error={renew.error ?? disable.error} />
          <div className="flex flex-wrap gap-2">
            <Button type="submit" disabled={renew.isPending}>
              {t("account.recoveryRenew")}
            </Button>
            <Button
              type="button"
              variant="danger"
              disabled={disable.isPending || !code}
              onClick={() => disable.mutate()}
            >
              {t("account.totpDisable")}
            </Button>
          </div>
          <p className="text-xs text-slate-500">{t("account.recoveryRenewHint")}</p>
        </form>
      ) : setup ? (
        <form
          onSubmit={(event: FormEvent) => {
            event.preventDefault();
            enable.mutate();
          }}
          className="space-y-3"
        >
          <p className="text-sm">{t("account.totpScan")}</p>
          <img src={setup.qr_svg} alt={t("account.totpQr")} className="h-44 w-44" />
          <p className="text-xs text-slate-500">
            {t("account.totpManual")} <code className="break-all">{setup.secret}</code>
          </p>
          <div className="max-w-xs">{codeField()}</div>
          <ErrorText error={enable.error} />
          <Button type="submit" disabled={enable.isPending}>
            {t("account.totpConfirm")}
          </Button>
        </form>
      ) : (
        <>
          <ErrorText error={start.error} />
          <Button onClick={() => start.mutate()} disabled={start.isPending}>
            {t("account.totpEnable")}
          </Button>
        </>
      )}
    </Card>
  );
}

function DeleteAccountCard({ totp }: { totp: boolean }) {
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
          {totp && (
            <Field
              label={t("auth.otpCode")}
              inputMode="numeric"
              autoComplete="one-time-code"
              required
              value={code}
              onChange={(e) => setCode(e.target.value)}
            />
          )}
        </div>
        <ErrorText error={remove.error} />
        <Button type="submit" variant="danger" disabled={remove.isPending}>
          {t("account.deleteAction")}
        </Button>
      </form>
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
  const date = (value: string) =>
    new Date(value).toLocaleString(i18n.language, { dateStyle: "medium", timeStyle: "short" });
  return (
    <Card title={t("account.sessions")}>
      <ul className="divide-y divide-slate-100">
        {sessions.data?.map((s) => (
          <li key={s.id} className="py-2 text-sm">
            <p className="truncate font-medium">
              {s.user_agent || t("account.unknownDevice")}
              {s.current && (
                <span className="ml-2 text-xs text-emerald-700">{t("account.thisDevice")}</span>
              )}
            </p>
            <p className="text-xs text-slate-500">
              {t("account.openedOn", { date: date(s.created_at) })}
            </p>
          </li>
        ))}
      </ul>
      <ErrorText error={sessions.error ?? logoutAll.error} />
      <Button variant="danger" className="mt-3" onClick={() => logoutAll.mutate()}>
        {t("account.logoutAll")}
      </Button>
    </Card>
  );
}

/** E-mails de notification : alertes immédiates et résumé du lundi. */
function NotificationsCard({ alerts, digest }: { alerts: boolean; digest: boolean }) {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const save = useMutation({
    mutationFn: (body: { email_alerts?: boolean; email_digest?: boolean }) => api.updateMe(body),
    onSuccess: (me) => queryClient.setQueryData(meQuery.queryKey, me),
  });
  const options = [
    { key: "email_alerts", checked: alerts, label: t("notifications.emailAlerts") },
    { key: "email_digest", checked: digest, label: t("notifications.emailDigest") },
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
  const save = useMutation({
    mutationFn: (body: { phone?: string; phone_alerts?: boolean }) => api.updateMe(body),
    onSuccess: (me) => {
      queryClient.setQueryData(meQuery.queryKey, me);
      setValue(me.phone ?? "");
    },
  });
  const submit = (event: FormEvent) => {
    event.preventDefault();
    save.mutate({ phone: value.trim() });
  };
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
              onChange={(e) => setValue(e.target.value)}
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
        <ErrorText error={save.error} />
      </div>
    </Card>
  );
}
