import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate, useSearch } from "@tanstack/react-router";
import { type FormEvent, useState } from "react";
import { useTranslation } from "react-i18next";

import { Button, ErrorText, Field } from "@/components/ui";
import { api } from "@/lib/api";
import { startSession } from "@/lib/session";

import { AuthLayout } from "./AuthLayout";

export function ResetPasswordPage() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const { token } = useSearch({ from: "/reset-password" });
  const [password, setPassword] = useState("");
  // Double authentification active : le lien reçu par e-mail ne remplace pas le code, la
  // personne se connecte avec son nouveau mot de passe et son second facteur.
  const [loginRequired, setLoginRequired] = useState(false);
  const reset = useMutation({
    mutationFn: () => api.resetPassword(token ?? "", password),
    onSuccess: async (result) => {
      if (result.login_required || !result.access_token || !result.refresh_token) {
        setLoginRequired(true);
        return;
      }
      await startSession(queryClient, {
        access_token: result.access_token,
        refresh_token: result.refresh_token,
        must_change_password: result.must_change_password,
      });
      await navigate({ to: "/" });
    },
  });

  if (loginRequired)
    return (
      <AuthLayout title={t("auth.resetTitle")}>
        <p role="status" className="text-sm text-slate-700">
          {t("auth.resetLoginRequired")}
        </p>
        <Link
          to="/login"
          className="mt-4 inline-block text-sm font-medium text-brand-700 hover:underline"
        >
          {t("auth.resetGoToLogin")}
        </Link>
      </AuthLayout>
    );

  const submit = (event: FormEvent) => {
    event.preventDefault();
    reset.mutate();
  };

  return (
    <AuthLayout title={t("auth.resetTitle")}>
      <form onSubmit={submit} className="space-y-4">
        <Field
          label={t("account.newPassword")}
          type="password"
          autoComplete="new-password"
          minLength={8}
          required
          value={password}
          onChange={(e) => setPassword(e.target.value)}
        />
        <ErrorText error={token ? reset.error : t("auth.resetMissingToken")} />
        <Button type="submit" className="w-full" disabled={!token || reset.isPending}>
          {t("auth.resetSubmit")}
        </Button>
      </form>
    </AuthLayout>
  );
}
