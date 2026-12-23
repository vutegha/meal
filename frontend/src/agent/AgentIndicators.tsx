import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { Icon } from "@/components/icons";
import { Button, Card, ErrorText, Field } from "@/components/ui";
import { useCurrentOrg } from "@/features/orgs/useCurrentOrg";
import { ValueForm, valuesOf, WaitingValue } from "@/features/projects/IndicatorsTab";
import { matchesActivity } from "@/lib/activitySearch";
import { formatNumber, formatRate } from "@/lib/format";
import { usePendingActions } from "@/lib/outbox";
import { permissions } from "@/lib/permissions";
import { indicatorsQuery } from "@/lib/queries";

/** Indicateurs sur téléphone : où l'on en est, et la saisie d'une valeur, même sans réseau. */
export function AgentIndicators({ orgId, projectId }: { orgId: string; projectId: string }) {
  const { t, i18n } = useTranslation();
  const { role } = useCurrentOrg();
  const canRecord = permissions.recordValues(role);
  const indicators = useQuery(indicatorsQuery(orgId, projectId));
  const waiting = usePendingActions(projectId);
  const [query, setQuery] = useState("");
  const [open, setOpen] = useState<string | null>(null);
  const all = indicators.data ?? [];
  const shown = all.filter((i) => matchesActivity({ code: i.code, title: i.name }, query));
  const num = (value: string | null) => formatNumber(value, i18n.language);

  return (
    <>
      <ErrorText error={indicators.error} />
      {indicators.isPending && <p className="text-sm text-slate-500">{t("common.loading")}</p>}
      {all.length > 5 && (
        <Field
          label={t("indicators.search")}
          type="search"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
        />
      )}
      {indicators.data && shown.length === 0 && (
        <Card>
          <p className="text-sm text-slate-600">
            {t(all.length ? "indicators.noMatch" : "indicators.empty")}
          </p>
        </Card>
      )}
      <ul className="space-y-3">
        {shown.map((indicator) => {
          const rate = Math.min(1, Math.max(0, indicator.achievement_rate ?? 0));
          return (
            <li key={indicator.id}>
              <Card>
                <p className="font-mono text-xs text-slate-500">{indicator.code}</p>
                <h2 className="text-sm font-semibold text-slate-900">{indicator.name}</h2>
                <p className="mt-2 flex items-baseline justify-between gap-3 text-sm">
                  <span>
                    <span className="text-lg font-bold text-slate-900">
                      {num(indicator.achieved)}
                    </span>{" "}
                    <span className="text-slate-500">
                      / {num(indicator.target)} {indicator.unit}
                    </span>
                  </span>
                  <span className="text-xs font-medium text-slate-600">
                    {formatRate(indicator.achievement_rate, i18n.language)}
                  </span>
                </p>
                <div className="mt-1 h-1.5 rounded-full bg-slate-100" aria-hidden="true">
                  <div
                    className="h-1.5 rounded-full bg-brand-600"
                    style={{ width: `${rate * 100}%` }}
                  />
                </div>
                {valuesOf(waiting, indicator.id).map((action) => (
                  <WaitingValue key={action.client_uuid} action={action} />
                ))}
                {canRecord && open !== indicator.id && (
                  <Button
                    className="mt-3 w-full"
                    variant="outline"
                    onClick={() => setOpen(indicator.id)}
                  >
                    <Icon name="plus" />
                    {t("indicators.addValue")}
                  </Button>
                )}
                {open === indicator.id && (
                  <div className="mt-3 overflow-hidden rounded-lg border border-slate-200">
                    <ValueForm
                      orgId={orgId}
                      projectId={projectId}
                      indicator={indicator}
                      onDone={() => setOpen(null)}
                    />
                  </div>
                )}
              </Card>
            </li>
          );
        })}
      </ul>
    </>
  );
}
