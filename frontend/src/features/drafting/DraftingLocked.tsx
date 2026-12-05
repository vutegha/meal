import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { Card } from "@/components/ui";
import { DRAFTING } from "@/lib/drafting";
import { catalogQuery, subscriptionQuery } from "@/lib/queries";

import { AddonCard } from "../orgs/BillingPage";
import { useCurrentOrg } from "../orgs/useCurrentOrg";

/** L'option n'est pas encore en vente (prix non fixé) : on le dit, sans renvoyer vers une page où
 * rien ne peut être acheté. */
export function useDraftingSoon(): boolean {
  const { data: catalog } = useQuery(catalogQuery);
  const addon = catalog?.addons?.find((a) => a.id === DRAFTING);
  return addon !== undefined && !addon.available;
}

/** Sans l'option : ce que fait le module et, pour l'administrateur, l'option elle-même à ajouter
 * à la formule en cours (sans passer par le choix des formules). */
export function DraftingLocked({ orgId }: { orgId: string }) {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const { role } = useCurrentOrg();
  const soon = useDraftingSoon();
  const isAdmin = role === "admin";
  const { data: catalog } = useQuery(catalogQuery);
  const { data: sub } = useQuery({ ...subscriptionQuery(orgId), enabled: isAdmin && !soon });
  const [message, setMessage] = useState("");
  const addon = catalog?.addons?.find((a) => a.id === DRAFTING);
  // L'administrateur voit l'option elle-même (description, prix, achat) juste en dessous.
  const offer = !soon && isAdmin && addon && catalog && sub;
  return (
    <Card>
      <p className="text-xs font-semibold tracking-wide text-brand-700 uppercase">
        {t(soon ? "drafting.locked.soonEyebrow" : "drafting.locked.eyebrow")}
      </p>
      <h1 className="mt-1 text-lg font-semibold">{t("drafting.title")}</h1>
      <p className="mt-2 max-w-2xl text-sm text-slate-600">
        {!offer && `${t("billing.addons.descriptions.project_drafting")} `}
        {t(
          soon
            ? "drafting.locked.soonText"
            : isAdmin
              ? "drafting.locked.text"
              : "drafting.locked.askAdmin",
        )}
      </p>
      {message && (
        <p role="status" className="mt-4 rounded-md bg-emerald-50 p-3 text-sm text-emerald-800">
          {message}
        </p>
      )}
      {offer && (
        <div className="mt-4 max-w-2xl">
          <AddonCard
            orgId={orgId}
            addon={addon}
            catalog={catalog}
            sub={sub}
            isAdmin
            onDone={async (text) => {
              setMessage(text);
              await queryClient.invalidateQueries({ queryKey: ["orgs", orgId] });
              await queryClient.invalidateQueries({ queryKey: ["me"] });
            }}
          />
          <p className="mt-3 text-xs text-slate-500">
            {t("drafting.locked.planKept", { plan: t(`billing.plans.${sub.plan}`) })}{" "}
            <Link
              to="/orgs/$orgId/billing"
              params={{ orgId }}
              hash="options"
              className="font-medium text-brand-700 hover:underline"
            >
              {t("drafting.locked.action")}
            </Link>
          </p>
        </div>
      )}
    </Card>
  );
}
