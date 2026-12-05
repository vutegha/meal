import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { Icon } from "@/components/icons";
import { Button, Card, ErrorText } from "@/components/ui";
import { type AutoPlanItem, projectsApi } from "@/lib/api";
import { projectKey } from "@/lib/queries";
import { cn } from "@/lib/utils";

/** « Planifier et attribuer avec Trasséo » : propositions de dates et de responsables pour tout le
 * chronogramme, que le planificateur retient ligne à ligne puis applique d'un clic. */
export function AutoPlanCard({ orgId, projectId }: { orgId: string; projectId: string }) {
  const { t, i18n } = useTranslation();
  const queryClient = useQueryClient();
  const [open, setOpen] = useState(false);
  const [skipped, setSkipped] = useState<Set<string>>(new Set());
  const [done, setDone] = useState<number | null>(null);
  const plan = useQuery({
    queryKey: [...projectKey(orgId, projectId), "auto-plan"],
    queryFn: () => projectsApi.autoPlan(orgId, projectId),
    enabled: open,
  });
  const items = plan.data?.items ?? [];
  const chosen = items.filter((i) => !skipped.has(i.node_id));
  const apply = useMutation({
    mutationFn: () =>
      projectsApi.applyAutoPlan(
        orgId,
        projectId,
        chosen.map((i) => ({
          node_id: i.node_id,
          planned_start: i.dates_proposed ? i.planned_start : null,
          planned_end: i.dates_proposed ? i.planned_end : null,
          responsible_id: i.responsible_proposed ? i.responsible_id : null,
        })),
      ),
    onSuccess: async (result) => {
      setDone(result.updated);
      setSkipped(new Set());
      await queryClient.invalidateQueries({ queryKey: projectKey(orgId, projectId) });
    },
  });
  const date = (value: string | null) =>
    value
      ? new Date(`${value}T12:00:00`).toLocaleDateString(i18n.language, {
          day: "numeric",
          month: "short",
          year: "numeric",
        })
      : "—";
  const reasons = (item: AutoPlanItem) =>
    [
      t("schedule.autoPlan.reasonLoad", { count: item.overlapping }),
      item.overdue > 0 && t("schedule.autoPlan.reasonOverdue", { count: item.overdue }),
      item.same_output > 0 && t("schedule.autoPlan.reasonOutput"),
      item.executions > 0 && t("schedule.autoPlan.reasonExecutions", { count: item.executions }),
    ]
      .filter(Boolean)
      .join(" · ");

  return (
    <Card>
      <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div className="flex gap-3">
          <span className="inline-flex size-10 shrink-0 items-center justify-center rounded-xl bg-brand-50 text-brand-700 ring-1 ring-brand-100">
            <Icon name="sparkles" className="size-5" />
          </span>
          <div>
            <h2 className="text-base font-semibold tracking-tight text-slate-900">
              {t("schedule.autoPlan.title")}
            </h2>
            <p className="mt-1 max-w-2xl text-sm text-slate-600">{t("schedule.autoPlan.intro")}</p>
          </div>
        </div>
        {!open && (
          <Button
            onClick={() => {
              setDone(null);
              setOpen(true);
            }}
          >
            {t("schedule.autoPlan.open")}
          </Button>
        )}
      </div>

      {open && (
        <div className="mt-4 space-y-3">
          <p className="rounded-lg bg-slate-50 px-3 py-2 text-xs leading-relaxed text-slate-600">
            {t("schedule.autoPlan.rules")}
          </p>
          <ErrorText error={plan.error ?? apply.error} />
          {plan.isPending && <p className="text-sm text-slate-500">{t("common.loading")}</p>}
          {plan.data && !plan.data.can_plan_dates && (
            <p className="text-sm text-mango-700">{t("schedule.autoPlan.noEndDate")}</p>
          )}
          {done !== null && (
            <p role="status" className="text-sm font-medium text-brand-800">
              {t("schedule.autoPlan.applied", { count: done })}
            </p>
          )}
          {plan.data && items.length === 0 && done === null && (
            <p className="text-sm text-slate-600">{t("schedule.autoPlan.none")}</p>
          )}
          {items.length > 0 && (
            <>
              <ul className="divide-y divide-slate-100 rounded-xl border border-slate-200/80">
                {items.map((item) => {
                  const kept = !skipped.has(item.node_id);
                  return (
                    <li
                      key={item.node_id}
                      className={cn(
                        "grid gap-2 px-3 py-3 text-sm sm:grid-cols-[auto_1fr_11rem_14rem] sm:items-start sm:gap-4",
                        !kept && "opacity-50",
                      )}
                    >
                      <input
                        type="checkbox"
                        className="mt-1"
                        aria-label={`${item.code} ${item.title}`}
                        checked={kept}
                        onChange={(e) =>
                          setSkipped((s) => {
                            const next = new Set(s);
                            if (e.target.checked) next.delete(item.node_id);
                            else next.add(item.node_id);
                            return next;
                          })
                        }
                      />
                      <p className="min-w-0 font-medium text-slate-900">
                        <span className="font-mono text-xs text-slate-500">{item.code}</span>{" "}
                        {item.title}
                      </p>
                      <p className="text-slate-700">
                        {date(item.planned_start)} – {date(item.planned_end)}
                        <Tag on={item.dates_proposed} />
                      </p>
                      <div>
                        {item.responsible_proposed ? (
                          <>
                            <p className="font-medium text-slate-900">
                              {item.responsible_name}
                              <Tag on />
                            </p>
                            <p className="mt-0.5 text-xs text-slate-500">{reasons(item)}</p>
                          </>
                        ) : (
                          <p className="text-slate-500">{t("schedule.autoPlan.kept")}</p>
                        )}
                      </div>
                    </li>
                  );
                })}
              </ul>
              <div className="flex flex-wrap gap-2">
                <Button
                  disabled={chosen.length === 0 || apply.isPending}
                  onClick={() => apply.mutate()}
                >
                  <Icon name="check" />
                  {t("schedule.autoPlan.apply", { count: chosen.length })}
                </Button>
                <Button variant="ghost" onClick={() => setOpen(false)}>
                  {t("common.cancel")}
                </Button>
              </div>
            </>
          )}
        </div>
      )}
    </Card>
  );
}

function Tag({ on }: { on: boolean }) {
  const { t } = useTranslation();
  if (!on) return null;
  return (
    <span className="ml-1.5 inline-flex rounded-full bg-brand-50 px-1.5 py-0.5 align-middle text-[10px] font-semibold tracking-wide text-brand-700 uppercase ring-1 ring-brand-100">
      {t("schedule.autoPlan.proposed")}
    </span>
  );
}
