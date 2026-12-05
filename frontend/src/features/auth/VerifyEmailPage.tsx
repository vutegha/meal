import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate, useSearch } from "@tanstack/react-router";
import { useEffect, useRef } from "react";
import { useTranslation } from "react-i18next";

import { Button, ErrorText } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { startSession } from "@/lib/session";

import { AuthLayout } from "./AuthLayout";

/** Bouton « Renvoyer le lien » (inscription, connexion refusée faute de confirmation). */
export function ResendVerification({ email }: { email: string }) {
  const { t } = useTranslation();
  const resend = useMutation({ mutationFn: () => api.resendVerification(email) });
  return (
    <div className="space-y-2">
      <Button
        type="button"
        variant="outline"
        className="w-full"
        disabled={!email || resend.isPending || resend.isSuccess}
        onClick={() => resend.mutate()}
      >
        {resend.isSuccess ? t("verify.resent") : t("verify.resend")}
      </Button>
      <ErrorText error={resend.error} />
    </div>
  );
}

/** Après l'inscription : le compte s'active avec le lien reçu par e-mail. */
export function CheckMailbox({ email }: { email: string }) {
  const { t } = useTranslation();
  return (
    <AuthLayout title={t("verify.checkTitle")}>
      <div className="space-y-4 text-sm text-slate-700">
        <div className="flex justify-center" aria-hidden>
          <span className="grid size-14 place-items-center rounded-full bg-brand-50 text-3xl">
            ✉
          </span>
        </div>
        <p>{t("verify.checkIntro", { email })}</p>
        <p className="text-slate-500">{t("verify.checkSpam")}</p>
        <ResendVerification email={email} />
        <p className="text-center">
          <Link to="/login" className="font-medium text-brand-700 hover:underline">
            {t("verify.toLogin")}
          </Link>
        </p>
      </div>
    </AuthLayout>
  );
}

/** Lien reçu par e-mail : confirme l'adresse et ouvre la session. */
export function VerifyEmailPage() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const { token } = useSearch({ from: "/verify-email" });
  const verify = useMutation({
    mutationFn: () => api.verifyEmail(token ?? ""),
    onSuccess: async (tokens) => {
      await startSession(queryClient, tokens);
      await navigate({ to: "/" });
    },
  });
  const started = useRef(false);
  useEffect(() => {
    if (token && !started.current) {
      started.current = true;
      verify.mutate();
    }
  }, [token, verify]);

  const already = verify.error instanceof ApiError && verify.error.status === 409;
  return (
    <AuthLayout title={t("verify.title")}>
      <div className="space-y-4 text-sm text-slate-700">
        {!token && <ErrorText error={t("verify.missing")} />}
        {token && verify.isPending && <p role="status">{t("verify.pending")}</p>}
        {verify.isSuccess && <p role="status">{t("verify.done")}</p>}
        {already && <p role="status">{t("verify.already")}</p>}
        {verify.isError && !already && (
          <>
            <ErrorText error={verify.error} />
            <p className="text-slate-500">{t("verify.expiredHint")}</p>
          </>
        )}
        {(verify.isError || !token) && (
          <Link
            to="/login"
            className="block rounded-md bg-brand-700 px-4 py-2 text-center font-medium text-white hover:bg-brand-800"
          >
            {t("verify.toLogin")}
          </Link>
        )}
      </div>
    </AuthLayout>
  );
}
