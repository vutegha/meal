import { Link } from "@tanstack/react-router";
import { useEffect } from "react";
import { useTranslation } from "react-i18next";

import { Logo } from "./Logo";

/** Adresse qui ne correspond à aucune page : explication et retour, jamais une page blanche. */
export function NotFoundPage() {
  const { t } = useTranslation();
  useEffect(() => {
    const previous = document.title;
    document.title = `${t("notFound.title")} · Trasséo`;
    return () => {
      document.title = previous;
    };
  }, [t]);
  return (
    <main className="flex min-h-screen flex-col items-center justify-center gap-6 bg-slate-50 px-4 text-center">
      <Logo />
      <div className="max-w-md rounded-lg border border-slate-200 bg-white p-6 shadow-sm">
        <p className="font-mono text-sm text-mango-700">404</p>
        <h1 className="mt-1 text-2xl font-bold tracking-tight">{t("notFound.title")}</h1>
        <p className="mt-2 text-sm text-slate-600">{t("notFound.text")}</p>
        <Link
          to="/"
          className="mt-5 inline-block rounded-md bg-brand-700 px-4 py-2 text-sm font-medium text-white hover:bg-brand-800"
        >
          {t("notFound.home")}
        </Link>
      </div>
    </main>
  );
}
