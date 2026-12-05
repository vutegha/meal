import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { useTranslation } from "react-i18next";

import { Card } from "@/components/ui";
import { buttonVariants } from "@/components/ui/button";
import { DRAFTING } from "@/lib/drafting";
import { catalogQuery } from "@/lib/queries";

import { useCurrentOrg } from "../orgs/useCurrentOrg";

/** L'option n'est pas encore en vente (prix non fixé) : on le dit, sans renvoyer vers une page où
 * rien ne peut être acheté. */
export function useDraftingSoon(): boolean {
  const { data: catalog } = useQuery(catalogQuery);
  const addon = catalog?.addons?.find((a) => a.id === DRAFTING);
  return addon !== undefined && !addon.available;
}

/** Sans l'option : ce que fait le module et, pour l'administrateur, le lien vers l'Abonnement. */
export function DraftingLocked({ orgId }: { orgId: string }) {
  const { t } = useTranslation();
  const { role } = useCurrentOrg();
  const soon = useDraftingSoon();
  const isAdmin = role === "admin";
  return (
    <Card>
      <p className="text-xs font-semibold tracking-wide text-brand-700 uppercase">
        {t(soon ? "drafting.locked.soonEyebrow" : "drafting.locked.eyebrow")}
      </p>
      <h1 className="mt-1 text-lg font-semibold">{t("drafting.title")}</h1>
      <p className="mt-2 max-w-2xl text-sm text-slate-600">
        {t("billing.addons.descriptions.project_drafting")}{" "}
        {t(
          soon
            ? "drafting.locked.soonText"
            : isAdmin
              ? "drafting.locked.text"
              : "drafting.locked.askAdmin",
        )}
      </p>
      {!soon && isAdmin && (
        <Link
          to="/orgs/$orgId/billing"
          params={{ orgId }}
          className={buttonVariants({ className: "mt-4" })}
        >
          {t("drafting.locked.action")}
        </Link>
      )}
    </Card>
  );
}
