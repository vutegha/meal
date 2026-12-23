import { useTranslation } from "react-i18next";

import { Card } from "@/components/ui";
import { SITE_ORIGIN } from "@/lib/agentApp";

/** Ce que l'application ne fait pas : on dit où le faire. */
export function WebOnly() {
  const { t } = useTranslation();
  return (
    <Card title={t("agent.webOnly.title")}>
      <p className="text-sm text-slate-600">
        {t("agent.webOnly.text", { site: SITE_ORIGIN.replace(/^https?:\/\//, "") })}
      </p>
    </Card>
  );
}
