import { useTranslation } from "react-i18next";

import { Card } from "@/components/ui";

import { AuditPanel } from "./AuditPanel";
import { useCurrentOrg } from "./useCurrentOrg";

/** Journal d'audit de l'organisation, réservé à l'administrateur. */
export function AuditPage() {
  const { t } = useTranslation();
  const { orgId } = useCurrentOrg();
  return (
    <>
      <Card>
        <h1 className="text-2xl font-bold tracking-tight text-slate-900">{t("orgs.audit")}</h1>
        <p className="mt-1 max-w-2xl text-sm text-slate-600">{t("orgs.auditIntro")}</p>
      </Card>
      <AuditPanel orgId={orgId} />
    </>
  );
}
