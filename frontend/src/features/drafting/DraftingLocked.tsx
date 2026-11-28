import { Link } from "@tanstack/react-router";
import { useTranslation } from "react-i18next";

import { Card } from "@/components/ui";
import { buttonVariants } from "@/components/ui/button";

/** Sans l'option : ce que fait le module, et le lien vers la page Abonnement pour l'ajouter. */
export function DraftingLocked({ orgId }: { orgId: string }) {
  const { t } = useTranslation();
  return (
    <Card>
      <p className="text-xs font-semibold tracking-wide text-brand-700 uppercase">
        {t("drafting.locked.eyebrow")}
      </p>
      <h1 className="mt-1 text-lg font-semibold">{t("drafting.title")}</h1>
      <p className="mt-2 max-w-2xl text-sm text-slate-600">
        {t("billing.addons.descriptions.project_drafting")} {t("drafting.locked.text")}
      </p>
      <Link
        to="/orgs/$orgId/billing"
        params={{ orgId }}
        className={buttonVariants({ className: "mt-4" })}
      >
        {t("drafting.locked.action")}
      </Link>
    </Card>
  );
}
