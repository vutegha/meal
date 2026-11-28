import { Link } from "@tanstack/react-router";
import { useTranslation } from "react-i18next";

import { buttonVariants } from "@/components/ui/button";
import { Card } from "@/components/ui/card";

/** L'espace n'a pas (ou plus) l'option : ce qui est écrit reste lisible, rien ne s'ajoute.
 * `compact` : une simple ligne, en tête d'un brouillon. */
export function OptionNotice({ orgId, compact = false }: { orgId: string; compact?: boolean }) {
  const { t } = useTranslation();
  if (compact)
    return (
      <p className="rounded-md bg-slate-50 px-3 py-2 text-sm text-slate-600">
        <span aria-hidden>🔒 </span>
        {t("drafting.option.locked")}{" "}
        <Link
          to="/orgs/$orgId/billing"
          params={{ orgId }}
          className="font-medium text-brand-700 underline underline-offset-2"
        >
          {t("drafting.option.action")}
        </Link>
      </p>
    );
  return (
    <Card>
      <p className="text-xs font-semibold tracking-wide text-brand-700 uppercase">
        {t("drafting.option.eyebrow")}
      </p>
      <p className="mt-1 max-w-2xl text-sm text-slate-700">
        {t("billing.addons.descriptions.project_drafting")}
      </p>
      <p className="mt-2 max-w-2xl text-sm text-slate-600">{t("drafting.option.locked")}</p>
      <Link
        to="/orgs/$orgId/billing"
        params={{ orgId }}
        className={buttonVariants({ className: "mt-4" })}
      >
        {t("drafting.option.action")}
      </Link>
    </Card>
  );
}
