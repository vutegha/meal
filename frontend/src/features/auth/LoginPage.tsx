import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate } from "@tanstack/react-router";
import { type FormEvent, useState } from "react";
import { useTranslation } from "react-i18next";

import { Button, ErrorText, Field } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { demoQuery } from "@/lib/demo";
import { startSession } from "@/lib/session";

import { AuthLayout } from "./AuthLayout";

export function LoginPage() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [otp, setOtp] = useState("");
  const [needsOtp, setNeedsOtp] = useState(false);
  // Instance de démonstration : identifiants publics affichés et entrée en un clic.
  const demo = useQuery(demoQuery).data;
  const isDemo = !!demo?.enabled && !!demo.email && !!demo.password;
  const login = useMutation({
    mutationFn: (credentials?: { email: string; password: string }) =>
      credentials
        ? api.login(credentials.email, credentials.password)
        : api.login(email, password, needsOtp ? otp : undefined),
    onSuccess: async (tokens) => {
      await startSession(queryClient, tokens);
      await navigate({ to: "/" });
    },
    onError: (error) => {
      if (error instanceof ApiError && error.otpRequired) setNeedsOtp(true);
    },
  });
  // La première demande de code n'est pas une erreur : la personne n'a encore rien saisi.
  const firstOtpPrompt = login.error instanceof ApiError && login.error.otpRequired && !otp;

  const submit = (event: FormEvent) => {
    event.preventDefault();
    login.mutate(undefined);
  };
  const enterDemo = () => {
    if (demo?.email && demo.password) login.mutate({ email: demo.email, password: demo.password });
  };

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
          autoComplete="email"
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
          <Field
            label={t("auth.otpCode")}
            hint={t("auth.otpHint")}
            autoComplete="one-time-code"
            required
            autoFocus
            value={otp}
            onChange={(e) => setOtp(e.target.value)}
          />
        )}
        <ErrorText error={firstOtpPrompt ? null : login.error} />
        <Button type="submit" className="w-full" disabled={login.isPending}>
          {t("auth.loginSubmit")}
        </Button>
      </form>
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
