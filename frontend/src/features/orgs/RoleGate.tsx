import { Link } from "@tanstack/react-router";
import type { ReactNode } from "react";
import { useTranslation } from "react-i18next";

import { Card } from "@/components/ui";
import { type OrgPage, pageAccess } from "@/lib/access";

import { useCurrentOrg } from "./useCurrentOrg";

/** Page ouverte par une adresse directe alors que le rôle ne la voit pas dans son menu : on
 * l'explique plutôt que d'afficher une page qui ne répondrait que par des erreurs. */
export function RoleGate({ page, children }: { page: OrgPage; children: ReactNode }) {
  const { t } = useTranslation();
  const { orgId, role } = useCurrentOrg();
  if (pageAccess(page, role)) return <>{children}</>;
  return <NotForRole orgId={orgId} text={t(`access.reserved.${page}`, { defaultValue: "" })} />;
}

export function NotForRole({ orgId, text }: { orgId: string; text?: string }) {
  const { t } = useTranslation();
  const { role } = useCurrentOrg();
  return (
    <Card>
      <p className="text-xs font-semibold tracking-wide text-brand-700 uppercase">
        {t("access.eyebrow", { role: role ? t(`roles.${role}`) : "" })}
      </p>
      <h1 className="mt-1 text-lg font-semibold">{t("access.title")}</h1>
      <p className="mt-2 max-w-2xl text-sm text-slate-600">
        {text ? `${text} ` : ""}
        {t("access.text")}
      </p>
      <Link
        to="/orgs/$orgId"
        params={{ orgId }}
        className="mt-4 inline-block text-sm font-medium text-brand-700 underline underline-offset-2"
      >
        {t("access.back")}
      </Link>
    </Card>
  );
}
