import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate, useSearch } from "@tanstack/react-router";
import { type FormEvent, useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";

import { Button, ErrorText, Field } from "@/components/ui";
import { api, ApiError, BASE, type SsoProvider } from "@/lib/api";
import { AGENT_APP } from "@/lib/agentApp";
import { openDirectory } from "@/lib/directory";
import { demoQuery } from "@/lib/demo";
import { getPasskey, passkeyCancelled, passkeySupported } from "@/lib/passkey";
import { startSession } from "@/lib/session";
import type { Tokens } from "@/lib/tokens";

import { AuthLayout } from "./AuthLayout";
import { ResendVerification } from "./VerifyEmailPage";

const SSO_ERRORS = ["unknown", "mfa", "unverified", "failed", "cancelled", "disabled"];

function GoogleMark() {
  return (
    <svg viewBox="0 0 48 48" className="size-5" aria-hidden>
      <path
        fill="#FFC107"
        d="M43.6 20.5H42V20H24v8h11.3C33.7 32.7 29.2 36 24 36c-6.6 0-12-5.4-12-12s5.4-12 12-12c3.1 0 5.8 1.2 7.9 3.1l5.7-5.7C34 6.1 29.3 4 24 4 12.9 4 4 12.9 4 24s8.9 20 20 20 20-8.9 20-20c0-1.3-.1-2.4-.4-3.5z"
      />
      <path
        fill="#FF3D00"
        d="m6.3 14.7 6.6 4.8C14.7 15.1 19 12 24 12c3.1 0 5.8 1.2 7.9 3.1l5.7-5.7C34 6.1 29.3 4 24 4 16.3 4 9.7 8.3 6.3 14.7z"
      />
      <path
        fill="#4CAF50"
        d="M24 44c5.2 0 9.9-2 13.4-5.2l-6.2-5.2C29.2 35.1 26.7 36 24 36c-5.2 0-9.6-3.3-11.3-8l-6.5 5C9.5 39.6 16.2 44 24 44z"
      />
      <path
        fill="#1976D2"
        d="M43.6 20.5H42V20H24v8h11.3c-.8 2.2-2.2 4.2-4.1 5.6l6.2 5.2C37 39.2 44 34 44 24c0-1.3-.1-2.4-.4-3.5z"
      />
    </svg>
  );
}

function MicrosoftMark() {
  return (
    <svg viewBox="0 0 23 23" className="size-5" aria-hidden>
      <path fill="#F25022" d="M1 1h10v10H1z" />
      <path fill="#7FBA00" d="M12 1h10v10H12z" />
      <path fill="#00A4EF" d="M1 12h10v10H1z" />
      <path fill="#FFB900" d="M12 12h10v10H12z" />
    </svg>
  );
}

/** « Continuer avec Google / Microsoft » : le fournisseur reconnaît le compte déjà ouvert sur
 * l'ordinateur ; seul un compte Trasséo de même adresse peut entrer. */
function SsoButtons({ providers, email }: { providers: SsoProvider[]; email: string }) {
  const { t } = useTranslation();
  if (!providers.length) return null;
  const hint = email.includes("@") ? `?login_hint=${encodeURIComponent(email)}` : "";
  return (
    <div className="space-y-2">
      {providers.map((p) => (
        <a
          key={p}
          href={`${BASE}/auth/oauth/${p}/start${hint}`}
          className="flex w-full items-center justify-center gap-3 rounded-md border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-800 shadow-xs transition hover:bg-slate-50"
        >
          {p === "google" ? <GoogleMark /> : <MicrosoftMark />}
          {t(`sso.${p}`)}
        </a>
      ))}
      <p className="text-center text-xs text-slate-500">{t("sso.hint")}</p>
    </div>
  );
}

/** « Continuer avec l'annuaire de mon organisation » : le domaine de l'adresse désigne
 * l'espace dont l'annuaire (Entra ID, Google Workspace, Okta…) authentifie la personne. */
function OrgDirectoryButton({ email }: { email: string }) {
  const { t } = useTranslation();
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const go = async () => {
    if (!email.includes("@")) return setNote(t("sso.directory.emailFirst"));
    setBusy(true);
    try {
      const found = await api.ssoLookup(email.trim());
      if (found.sso) {
        await openDirectory(email.trim());
        // Le site a quitté la page ; dans l'application, elle attend derrière le navigateur.
        return AGENT_APP && setBusy(false);
      }
      setNote(t("sso.directory.none"));
    } catch {
      setNote(t("sso.errors.failed"));
    }
    setBusy(false);
  };
  return (
    <div className="space-y-1">
      <Button
        type="button"
        variant="outline"
        className="w-full"
        disabled={busy}
        onClick={() => void go()}
      >
        {t("sso.directory.button")}
      </Button>
      {note && (
        <p role="status" className="text-center text-xs text-slate-600">
          {note}
        </p>
      )}
    </div>
  );
}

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
  const providers = useQuery({
    queryKey: ["sso-providers"],
    queryFn: api.ssoProviders,
    // Sur le site seulement : l'App Store demande, avec ces boutons, une autre connexion privée.
    enabled: !isDemo && !AGENT_APP,
    staleTime: 5 * 60_000,
  }).data?.providers;
  const { sso_error: ssoError } = useSearch({ from: "/login" });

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
  // Retour de Google / Microsoft : ticket à usage unique dans le fragment de l'adresse.
  const sso = useMutation({
    mutationFn: (ticket: string) => api.ssoExchange(ticket),
    onSuccess: enter,
  });
  const ssoStarted = useRef(false);
  useEffect(() => {
    const ticket = window.location.hash.startsWith("#sso=")
      ? decodeURIComponent(window.location.hash.slice(5))
      : "";
    if (ticket && !ssoStarted.current) {
      ssoStarted.current = true;
      window.history.replaceState(null, "", window.location.pathname);
      sso.mutate(ticket);
    }
  }, [sso]);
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
        {ssoError && (
          <p role="alert" className="rounded-md bg-amber-50 px-3 py-2 text-sm text-amber-900">
            {t(`sso.errors.${SSO_ERRORS.includes(ssoError) ? ssoError : "failed"}`)}
          </p>
        )}
        <ErrorText
          error={
            firstOtpPrompt || (login.error instanceof ApiError && login.error.emailUnverified)
              ? null
              : (login.error ?? passkeyError ?? sso.error)
          }
        />
        {login.error instanceof ApiError && login.error.emailUnverified && (
          <div className="space-y-2 rounded-md bg-slate-50 p-3 text-sm text-slate-700">
            <p>{t("verify.loginBlocked")}</p>
            <ResendVerification email={email} />
          </div>
        )}
        <Button type="submit" className="w-full" disabled={login.isPending}>
          {t("auth.loginSubmit")}
        </Button>
      </form>
      {(canPasskey || !!providers?.length) && !needsOtp && (
        <div className="mt-4 space-y-2">
          <div className="flex items-center gap-3 text-xs uppercase text-slate-400">
            <span className="h-px flex-1 bg-slate-200" />
            {t("auth.or")}
            <span className="h-px flex-1 bg-slate-200" />
          </div>
          <SsoButtons providers={providers ?? []} email={email} />
        </div>
      )}
      {!isDemo && !needsOtp && (
        <div className="mt-2">
          <OrgDirectoryButton email={email} />
        </div>
      )}
      {canPasskey && !needsOtp && (
        <div className="mt-2 space-y-2">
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
          {/* Application mobile : le compte vient de l'invitation de l'organisation. */}
          <p className="mt-3 text-center text-sm text-slate-600">
            {AGENT_APP ? (
              t("agent.invited")
            ) : (
              <>
                {t("auth.noAccount")}{" "}
                <Link to="/register" className="font-medium text-brand-700 hover:underline">
                  {t("auth.createAccount")}
                </Link>
              </>
            )}
          </p>
        </>
      )}
    </AuthLayout>
  );
}
