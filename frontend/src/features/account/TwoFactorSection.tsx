import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, type ReactNode, useState } from "react";
import { useTranslation } from "react-i18next";

import { Button, Card, ErrorText, Field } from "@/components/ui";
import { api, type Me, type RecoveryCodes, type TotpSetup } from "@/lib/api";
import { createPasskey, passkeyCancelled, passkeySupported } from "@/lib/passkey";

import { codeHintKey } from "@/lib/mfa";

import { EmailCodeButton } from "./EmailCodeButton";

/** Nom proposé pour une nouvelle clé d'accès, d'après l'appareil. */
function deviceName(): string {
  const agent = typeof navigator === "undefined" ? "" : navigator.userAgent;
  if (/iPhone|iPad/.test(agent)) return "iPhone / iPad";
  if (/Android/.test(agent)) return "Android";
  if (/Windows/.test(agent)) return "Windows";
  if (/Mac OS X/.test(agent)) return "Mac";
  if (/Linux/.test(agent)) return "Linux";
  return "";
}

function Status({ on, children }: { on: boolean; children: ReactNode }) {
  return (
    <span
      className={
        on
          ? "rounded-full bg-emerald-50 px-2 py-0.5 text-xs font-medium text-emerald-800"
          : "rounded-full bg-slate-100 px-2 py-0.5 text-xs font-medium text-slate-600"
      }
    >
      {children}
    </span>
  );
}

function MethodBlock({
  title,
  on,
  intro,
  children,
}: {
  title: string;
  on: boolean;
  intro: string;
  children: ReactNode;
}) {
  const { t } = useTranslation();
  return (
    <section className="space-y-3 border-t border-slate-100 pt-4 first:border-t-0 first:pt-0">
      <div className="flex flex-wrap items-center gap-2">
        <h3 className="text-sm font-semibold text-slate-900">{title}</h3>
        <Status on={on}>{on ? t("account.methodOn") : t("account.methodOff")}</Status>
      </div>
      <p className="text-sm text-slate-600">{intro}</p>
      {children}
    </section>
  );
}

/** Double authentification : code par e-mail, application, clés d'accès et codes de secours. */
export function TwoFactorSection({ me }: { me: Me }) {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  // Codes de secours tout juste créés : montrés une seule fois.
  const [codes, setCodes] = useState<string[] | null>(null);
  const refresh = async () => {
    await queryClient.invalidateQueries({ queryKey: ["me"] });
    await queryClient.invalidateQueries({ queryKey: ["passkeys"] });
  };
  const showCodes = async (result: RecoveryCodes | void) => {
    if (result?.recovery_codes.length) setCodes(result.recovery_codes);
    await refresh();
  };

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
      <div className="space-y-5">
        <p className="text-sm text-slate-600">
          {me.mfa_enabled ? t("account.mfaIntroOn") : t("account.mfaIntro")}
        </p>
        <EmailMethod me={me} onDone={showCodes} />
        <PasskeyMethod me={me} onDone={showCodes} />
        <TotpMethod me={me} onDone={showCodes} />
        {me.mfa_enabled && <RecoveryBlock me={me} onDone={showCodes} />}
      </div>
    </Card>
  );
}

type MethodProps = { me: Me; onDone: (result: RecoveryCodes | void) => Promise<void> };

function CodeField({
  me,
  value,
  onChange,
  hint,
}: {
  me: Me;
  value: string;
  onChange: (value: string) => void;
  hint?: string;
}) {
  const { t } = useTranslation();
  return (
    <Field
      label={t("auth.otpCode")}
      hint={hint ?? t(codeHintKey(me))}
      autoComplete="one-time-code"
      required
      value={value}
      onChange={(e) => onChange(e.target.value)}
    />
  );
}

function EmailMethod({ me, onDone }: MethodProps) {
  const { t } = useTranslation();
  const enabled = !!me.email_otp_enabled;
  const [code, setCode] = useState("");
  const send = useMutation({ mutationFn: api.emailCode });
  const enable = useMutation({
    mutationFn: () => api.emailOtpEnable(code),
    onSuccess: async (result) => {
      setCode("");
      send.reset();
      await onDone(result);
    },
  });
  const disable = useMutation({
    mutationFn: () => api.emailOtpDisable(code),
    onSuccess: async () => {
      setCode("");
      await onDone();
    },
  });
  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (enabled) disable.mutate();
    else enable.mutate();
  };
  return (
    <MethodBlock
      title={t("account.emailMethod")}
      on={enabled}
      intro={
        enabled ? t("account.emailMethodOn", { email: me.email }) : t("account.emailMethodIntro")
      }
    >
      {enabled || send.data ? (
        <form onSubmit={submit} className="max-w-md space-y-3">
          {send.data && !enabled && (
            <p role="status" className="rounded-md bg-sky-50 px-3 py-2 text-sm text-sky-900">
              {t("auth.emailCodeSent", { email: send.data.email_hint })}
            </p>
          )}
          <CodeField
            me={me}
            value={code}
            onChange={setCode}
            hint={enabled ? undefined : t("account.emailMethodConfirmHint")}
          />
          <ErrorText error={enable.error ?? disable.error ?? send.error} />
          <div className="flex flex-wrap items-start gap-2">
            {enabled ? (
              <>
                <Button type="submit" variant="danger" disabled={disable.isPending || !code}>
                  {t("account.totpDisable")}
                </Button>
                <EmailCodeButton />
              </>
            ) : (
              <>
                <Button type="submit" disabled={enable.isPending}>
                  {t("account.totpConfirm")}
                </Button>
                <Button
                  type="button"
                  variant="outline"
                  disabled={send.isPending}
                  onClick={() => send.mutate()}
                >
                  {t("auth.emailCodeResend")}
                </Button>
              </>
            )}
          </div>
        </form>
      ) : (
        <>
          <ErrorText error={send.error} />
          <Button onClick={() => send.mutate()} disabled={send.isPending}>
            {t("account.emailMethodEnable")}
          </Button>
        </>
      )}
    </MethodBlock>
  );
}

function PasskeyMethod({ me, onDone }: MethodProps) {
  const { t, i18n } = useTranslation();
  const supported = passkeySupported();
  const list = useQuery({ queryKey: ["passkeys"], queryFn: api.passkeys });
  const [name, setName] = useState(deviceName);
  const [removing, setRemoving] = useState<string | null>(null);
  const [password, setPassword] = useState("");
  const create = useMutation({
    mutationFn: async () => {
      const { challenge_id, options } = await api.passkeyRegisterOptions();
      return api.passkeyRegister(challenge_id, await createPasskey(options), name);
    },
    onSuccess: onDone,
  });
  const remove = useMutation({
    mutationFn: (id: string) => api.passkeyDelete(id, password),
    onSuccess: async () => {
      setRemoving(null);
      setPassword("");
      await onDone();
    },
  });
  const date = (value: string) =>
    new Date(value).toLocaleDateString(i18n.language, { dateStyle: "medium" });
  const createError = create.error && !passkeyCancelled(create.error) ? create.error : null;
  const keys = list.data ?? [];
  return (
    <MethodBlock
      title={t("account.passkeyMethod")}
      on={(me.passkeys ?? 0) > 0}
      intro={t("account.passkeyIntro")}
    >
      {keys.length > 0 && (
        <ul className="divide-y divide-slate-100 rounded-md border border-slate-200">
          {keys.map((key) => (
            <li key={key.id} className="space-y-2 px-3 py-2 text-sm">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <p className="font-medium text-slate-900">{key.name}</p>
                  <p className="text-xs text-slate-500">
                    {t("account.passkeyCreated", { date: date(key.created_at) })}
                    {key.last_used_at &&
                      ` · ${t("account.passkeyUsed", { date: date(key.last_used_at) })}`}
                  </p>
                </div>
                {removing !== key.id && (
                  <Button
                    type="button"
                    variant="danger"
                    onClick={() => {
                      setRemoving(key.id);
                      setPassword("");
                      remove.reset();
                    }}
                  >
                    {t("account.passkeyRemove")}
                  </Button>
                )}
              </div>
              {removing === key.id && (
                <form
                  className="flex flex-wrap items-end gap-2"
                  onSubmit={(event: FormEvent) => {
                    event.preventDefault();
                    remove.mutate(key.id);
                  }}
                >
                  <div className="min-w-0 flex-1">
                    <Field
                      label={t("account.confirmPassword")}
                      type="password"
                      autoComplete="current-password"
                      required
                      value={password}
                      onChange={(e) => setPassword(e.target.value)}
                    />
                  </div>
                  <Button type="submit" variant="danger" disabled={remove.isPending}>
                    {t("account.passkeyRemove")}
                  </Button>
                  <Button type="button" variant="ghost" onClick={() => setRemoving(null)}>
                    {t("common.cancel")}
                  </Button>
                </form>
              )}
            </li>
          ))}
        </ul>
      )}
      <ErrorText error={remove.error ?? list.error} />
      {supported ? (
        <form
          className="flex max-w-md flex-col gap-2 sm:flex-row sm:items-end"
          onSubmit={(event: FormEvent) => {
            event.preventDefault();
            create.mutate();
          }}
        >
          <div className="min-w-0 sm:flex-1">
            <Field
              label={t("account.passkeyName")}
              hint={t("account.passkeyNameHint")}
              maxLength={100}
              value={name}
              onChange={(e) => setName(e.target.value)}
            />
          </div>
          <Button type="submit" disabled={create.isPending}>
            {t("account.passkeyCreate")}
          </Button>
        </form>
      ) : (
        <p className="rounded-md bg-amber-50 px-3 py-2 text-sm text-amber-900">
          {t("account.passkeyUnsupported")}
        </p>
      )}
      <ErrorText error={createError} />
    </MethodBlock>
  );
}

function TotpMethod({ me, onDone }: MethodProps) {
  const { t } = useTranslation();
  const [setup, setSetup] = useState<TotpSetup | null>(null);
  const [code, setCode] = useState("");
  const finish = async (result: RecoveryCodes | void) => {
    setSetup(null);
    setCode("");
    await onDone(result);
  };
  const start = useMutation({ mutationFn: api.totpSetup, onSuccess: setSetup });
  const enable = useMutation({ mutationFn: () => api.totpEnable(code), onSuccess: finish });
  const disable = useMutation({ mutationFn: () => api.totpDisable(code), onSuccess: finish });
  return (
    <MethodBlock
      title={t("account.totpMethod")}
      on={me.totp_enabled}
      intro={me.totp_enabled ? t("account.totpOn") : t("account.totpIntro")}
    >
      {me.totp_enabled ? (
        <form
          onSubmit={(event: FormEvent) => {
            event.preventDefault();
            disable.mutate();
          }}
          className="max-w-md space-y-3"
        >
          <CodeField me={me} value={code} onChange={setCode} />
          <ErrorText error={disable.error} />
          <div className="flex flex-wrap items-start gap-2">
            <Button type="submit" variant="danger" disabled={disable.isPending || !code}>
              {t("account.totpDisable")}
            </Button>
            {me.email_otp_enabled && <EmailCodeButton />}
          </div>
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
          <div className="max-w-xs">
            <Field
              label={t("auth.otpCode")}
              autoComplete="one-time-code"
              inputMode="numeric"
              required
              value={code}
              onChange={(e) => setCode(e.target.value)}
            />
          </div>
          <ErrorText error={enable.error} />
          <Button type="submit" disabled={enable.isPending}>
            {t("account.totpConfirm")}
          </Button>
        </form>
      ) : (
        <>
          <ErrorText error={start.error} />
          <Button
            variant={me.mfa_enabled ? "outline" : "primary"}
            onClick={() => start.mutate()}
            disabled={start.isPending}
          >
            {t("account.totpEnable")}
          </Button>
        </>
      )}
    </MethodBlock>
  );
}

function RecoveryBlock({ me, onDone }: MethodProps) {
  const { t } = useTranslation();
  const [code, setCode] = useState("");
  const left = me.recovery_codes_left;
  const renew = useMutation({
    mutationFn: () => api.totpRecoveryCodes(code),
    onSuccess: async (result) => {
      setCode("");
      await onDone(result);
    },
  });
  return (
    <section className="space-y-3 border-t border-slate-100 pt-4">
      <h3 className="text-sm font-semibold text-slate-900">{t("account.recoveryTitle")}</h3>
      <p className={left <= 3 ? "text-sm text-amber-700" : "text-sm text-slate-600"}>
        {t("account.recoveryLeft", { count: left })}
        {left <= 3 && <span className="block">{t("account.recoveryLow")}</span>}
      </p>
      <form
        onSubmit={(event: FormEvent) => {
          event.preventDefault();
          renew.mutate();
        }}
        className="max-w-md space-y-3"
      >
        <CodeField me={me} value={code} onChange={setCode} />
        <ErrorText error={renew.error} />
        <div className="flex flex-wrap items-start gap-2">
          <Button type="submit" variant="outline" disabled={renew.isPending}>
            {t("account.recoveryRenew")}
          </Button>
          {me.email_otp_enabled && <EmailCodeButton />}
        </div>
        <p className="text-xs text-slate-500">{t("account.recoveryRenewHint")}</p>
      </form>
    </section>
  );
}
