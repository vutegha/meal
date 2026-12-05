import { useTranslation } from "react-i18next";

import { PageHeader } from "@/components/ui";

import { AuditPanel } from "./AuditPanel";
import { useCurrentOrg } from "./useCurrentOrg";

/** Journal d'audit de l'organisation, réservé à l'administrateur. */
export function AuditPage() {
  const { t } = useTranslation();
  const { orgId } = useCurrentOrg();
  return (
    <>
      <PageHeader title={t("orgs.audit")} description={t("orgs.auditIntro")} />
      <AuditPanel orgId={orgId} />
    </>
  );
}
