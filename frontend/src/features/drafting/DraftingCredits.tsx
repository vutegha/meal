import { useQuery } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";

import { DRAFTING } from "@/lib/drafting";
import { subscriptionQuery } from "@/lib/queries";

/** Crédits de rédaction de l'option utilisés ce mois : chaque rédaction par l'IA en prend un. */
export function DraftingCredits({ orgId }: { orgId: string }) {
  const { t } = useTranslation();
  const { data: sub } = useQuery(subscriptionQuery(orgId));
  const addon = sub?.addons.find((a) => a.id === DRAFTING);
  if (!addon || addon.monthly_credits === null) return null;
  return (
    <p className="text-sm text-slate-600">
      {t("drafting.credits", {
        used: addon.credits_used_this_month,
        limit: addon.monthly_credits,
      })}
    </p>
  );
}
