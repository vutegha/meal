import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate } from "@tanstack/react-router";
import { type FormEvent, useState } from "react";
import { useTranslation } from "react-i18next";

import { Button, ErrorText, Field } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { demoQuery } from "@/lib/demo";
import { getPasskey, passkeyCancelled, passkeySupported } from "@/lib/passkey";
import { startSession } from "@/lib/session";
import type { Tokens } from "@/lib/tokens";

import { AuthLayout } from "./AuthLayout";

/** Indication sous le champ du code, selon les méthodes actives sur le compte. */
function otpHintKey(methods: string[]): string {
  const email = methods.includes("email");
  const totp = methods.includes("totp");
  if (email && totp) return "auth.otpHintBoth";
  if (email) return "auth.otpHintEmail";
  if (totp) return "auth.otpHint";
  return "auth.otpHintRecovery";
}

export function LoginPage() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [otp, setOtp] = useState("");
  const [needsOtp, setNeedsOtp] = useState(false);
  const [methods, setMethods] = useState<string[]>([]);
  // Adresse masquée où le code vient de partir, ou « unavailable » / « limited ».
  const [emailState, setEmailState] = useState<string | null>(null);
  // Instance de démonstration : identifiants publics affichés et entrée en un clic.
  const demo = useQuery(demoQuery).data;
  const isDemo = !!demo?.enabled && !!demo.email && !!demo.password;
  // Pas de clé d'accès sur le compte partagé de la démonstration.
  const canPasskey = passkeySupported() && !isDemo;

  const enter = async (tokens: Tokens) => {
    await startSession(queryClient, tokens);
    await navigate({ to: "/" });
  };
  const onOtpError = (error: Error) => {
    if (error instanceof ApiError && error.otpRequired) {
      setNeedsOtp(true);
      setMethods(error.mfaMethods);
      if (error.otpEmail) setEmailState(error.otpEmail);
    }
  };
  const login = useMutation({
    mutationFn: (credentials?: { email: string; password: string }) =>
      credentials
        ? api.login(credentials.email, credentials.password)
        : api.login(email, password, needsOtp ? otp : undefined),
    onSuccess: enter,
    onError: onOtpError,
  });
  const resend = useMutation({
    mutationFn: () => api.login(email, password, undefined, true),
    onSuccess: enter,
    onError: onOtpError,
  });
  const passkey = useMutation({
    mutationFn: async () => {
      const { challenge_id, options } = await api.passkeyLoginOptions(email || undefined);
      return api.passkeyLogin(challenge_id, await getPasskey(options));
    },
    onSuccess: enter,
  });
  // La première demande de code n'est pas une erreur : la personne n'a encore rien saisi.
  const firstOtpPrompt = login.error instanceof ApiError && login.error.otpRequired && !otp;
  const passkeyError = passkey.error && !passkeyCancelled(passkey.error) ? passkey.error : null;
  const codeExpected = methods.some((m) => m === "email" || m === "totp");

  const submit = (event: FormEvent) => {
    event.preventDefault();
    login.mutate(undefined);
  };
  const enterDemo = () => {
    if (demo?.email && demo.password) login.mutate({ email: demo.email, password: demo.password });
  };

  const emailNotice =
    emailState === "unavailable"
      ? { tone: "bg-amber-50 text-amber-900", text: t("auth.emailCodeUnavailable") }
      : emailState === "limited"
        ? { tone: "bg-amber-50 text-amber-900", text: t("auth.emailCodeLimited") }
        : emailState
          ? { tone: "bg-sky-50 text-sky-900", text: t("auth.emailCodeSent", { email: emailState }) }
          : null;

  return (
    <AuthLayout title={isDemo ? t("demo.loginTitle") : t("auth.loginTitle")}>
      {isDemo && (
        <div className="mb-5 space-y-3 rounded-lg border border-mango-300 bg-mango-50 p-4 text-sm">
          <p className="text-slate-700">{t("demo.loginIntro")}</p>
          <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1">
            <dt className="text-slate-500">{t("common.email")}</dt>
            <dd className="font-mono font-medium text-ink">{demo.email}</dd>
            <dt className="text-slate-500">{t("common.password")}</dt>
            <dd className="font-mono font-medium text-ink">{demo.password}</dd>
          </dl>
          <Button
            type="button"
            className="w-full bg-mango-500 text-ink hover:bg-mango-300"
            disabled={login.isPending}
            onClick={enterDemo}
          >
            {t("demo.enter")}
          </Button>
        </div>
      )}
      <form onSubmit={submit} className="space-y-4">
        <Field
          label={t("common.email")}
          type="email"
          autoComplete="username webauthn"
          required
          value={email}
          onChange={(e) => setEmail(e.target.value)}
        />
        <Field
          label={t("common.password")}
          type="password"
          autoComplete="current-password"
          required
          value={password}
          onChange={(e) => setPassword(e.target.value)}
        />
        {needsOtp && (
          <div className="space-y-3 rounded-lg border border-slate-200 bg-slate-50 p-3">
            <p className="text-sm font-medium text-slate-800">{t("auth.secondStep")}</p>
            {emailNotice && (
              <p role="status" className={`rounded-md px-3 py-2 text-sm ${emailNotice.tone}`}>
                {emailNotice.text}
              </p>
            )}
            {!codeExpected && methods.includes("passkey") && (
              <p className="text-sm text-slate-600">{t("auth.passkeyExpected")}</p>
            )}
            <Field
              label={t("auth.otpCode")}
              hint={t(otpHintKey(methods))}
              autoComplete="one-time-code"
              inputMode={codeExpected ? "numeric" : undefined}
              required
              autoFocus
              value={otp}
              onChange={(e) => setOtp(e.target.value)}
            />
            <div className="flex flex-wrap gap-2">
              {methods.includes("email") && (
                <Button
                  type="button"
                  variant="outline"
                  disabled={resend.isPending}
                  onClick={() => resend.mutate()}
                >
                  {t("auth.emailCodeResend")}
                </Button>
              )}
              {methods.includes("passkey") && canPasskey && (
                <Button
                  type="button"
                  variant="outline"
                  disabled={passkey.isPending}
                  onClick={() => passkey.mutate()}
                >
                  {t("auth.passkeyUse")}
                </Button>
              )}
            </div>
          </div>
        )}
        <ErrorText error={firstOtpPrompt ? null : (login.error ?? passkeyError)} />
        <Button type="submit" className="w-full" disabled={login.isPending}>
          {t("auth.loginSubmit")}
        </Button>
      </form>
      {canPasskey && !needsOtp && (
        <div className="mt-4 space-y-2">
          <div className="flex items-center gap-3 text-xs uppercase text-slate-400">
            <span className="h-px flex-1 bg-slate-200" />
            {t("auth.or")}
            <span className="h-px flex-1 bg-slate-200" />
          </div>
          <Button
            type="button"
            variant="outline"
            className="w-full"
            disabled={passkey.isPending}
            onClick={() => passkey.mutate()}
          >
            {t("auth.passkeyLogin")}
          </Button>
          <p className="text-center text-xs text-slate-500">{t("auth.passkeyLoginHint")}</p>
        </div>
      )}
      {!isDemo && (
        <>
          <p className="mt-4 text-center text-sm">
            <Link to="/forgot-password" className="text-brand-700 hover:underline">
              {t("auth.forgotLink")}
            </Link>
          </p>
          <p className="mt-3 text-center text-sm text-slate-600">
            {t("auth.noAccount")}{" "}
            <Link to="/register" className="font-medium text-brand-700 hover:underline">
              {t("auth.createAccount")}
            </Link>
          </p>
        </>
      )}
    </AuthLayout>
  );
}
