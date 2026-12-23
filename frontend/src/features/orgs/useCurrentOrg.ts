import { useSuspenseQuery } from "@tanstack/react-query";
import { useParams } from "@tanstack/react-router";

import { AGENT_APP, agentRole } from "@/lib/agentApp";
import { meQuery } from "@/lib/queries";

export function useCurrentOrg() {
  const { orgId } = useParams({ strict: false }) as { orgId: string };
  const { data: me } = useSuspenseQuery(meQuery);
  const org = me.organizations.find((o) => o.id === orgId);
  return { orgId, org, me, role: AGENT_APP ? agentRole(org?.role) : org?.role };
}
