import { useTranslation } from "react-i18next";

import { Card, PageHeader } from "@/components/ui";
import { permissions } from "@/lib/permissions";

import { MembersPanel } from "./MembersPanel";
import { RolesMatrix } from "./RolesMatrix";
import { useCurrentOrg } from "./useCurrentOrg";

export function MembersPage() {
  const { t } = useTranslation();
  const { orgId, org, me, role } = useCurrentOrg();
  if (!org) return <Card>404</Card>;
  const isAdmin = permissions.manageOrg(role);

  return (
    <>
      <PageHeader
        title={t("orgSection.tabs.members")}
        description={t("orgs.yourRole", { role: t(`roles.${org.role}`) })}
      />
      <MembersPanel orgId={orgId} isAdmin={isAdmin} currentUserId={me.id} />
      <RolesMatrix />
    </>
  );
}
