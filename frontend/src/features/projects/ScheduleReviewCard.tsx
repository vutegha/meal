import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { Icon } from "@/components/icons";
import { Badge, Button, Card, ErrorText } from "@/components/ui";
import { mealPlanApi, projectsApi, type ScheduleReviewItem } from "@/lib/api";
import { projectKey } from "@/lib/queries";
import { cn } from "@/lib/utils";

const day = (value: string) => new Date(`${value}T12:00:00`).getTime();

/** « Évaluer le chronogramme avec Trasséo » : problèmes des dates (souvent mal extraites du
 * document de projet) et chronogramme réaliste proposé, à retenir ligne à ligne. */
export function ScheduleReviewCard({ orgId, projectId }: { orgId: string; projectId: string }) {
  const { t, i18n } = useTranslation();
  const queryClient = useQueryClient();
  const [open, setOpen] = useState(false);
  const [skipped, setSkipped] = useState<Set<string>>(new Set());
  const [done, setDone] = useState<number | null>(null);
  const review = useQuery({
    queryKey: [...projectKey(orgId, projectId), "schedule-review"],
    queryFn: () => mealPlanApi.reviewSchedule(orgId, projectId),
    enabled: open,
  });
  const data = review.data;
  const shown = (data?.items ?? []).filter((i) => i.changed || i.issues.length > 0);
  const chosen = shown.filter(
    (i) => i.changed && i.proposed_start && i.proposed_end && !skipped.has(i.node_id),
  );
  const currentOf = (i: ScheduleReviewItem) =>
    i.current_periods?.length
      ? i.current_periods
      : i.current_start && i.current_end
        ? [{ start: i.current_start, end: i.current_end }]
        : [];
  const proposedOf = (i: ScheduleReviewItem) =>
    i.proposed_periods?.length
      ? i.proposed_periods
      : i.proposed_start && i.proposed_end
        ? [{ start: i.proposed_start, end: i.proposed_end }]
        : [];
  const apply = useMutation({
    mutationFn: () =>
      projectsApi.applyAutoPlan(
        orgId,
        projectId,
        chosen.map((i) => ({
          node_id: i.node_id,
          planned_start: i.proposed_start,
          planned_end: i.proposed_end,
          // Activité répétée : toutes ses occurrences.
          periods: i.proposed_periods?.length ? i.proposed_periods : null,
          responsible_id: null,
          // Gardés dans l'historique du chronogramme : pourquoi les dates ont changé.
          reasons: i.issues,
        })),
        "review",
      ),
    onSuccess: async (result) => {
      setDone(result.updated);
      setSkipped(new Set());
      await queryClient.invalidateQueries({ queryKey: projectKey(orgId, projectId) });
    },
  });
  const format = (value: string | null | undefined) =>
    value
      ? new Date(`${value}T12:00:00`).toLocaleDateString(i18n.language, {
          day: "numeric",
          month: "short",
          year: "numeric",
        })
      : "—";

  // Échelle du mini-Gantt : la période du projet, élargie aux dates actuelles hors période.
  const bounds = (() => {
    const values = [
      data?.project_start,
      data?.project_end,
      ...shown.flatMap((i) => [...currentOf(i), ...proposedOf(i)].flatMap((p) => [p.start, p.end])),
    ].filter((v): v is string => !!v);
    if (values.length === 0) return null;
    const times = values.map(day);
    return { min: Math.min(...times), max: Math.max(...times) };
  })();
  const bar = (start: string | null | undefined, end: string | null | undefined) => {
    if (!bounds || !start || !end) return null;
    const span = Math.max(1, bounds.max - bounds.min);
    return {
      left: `${((day(start) - bounds.min) / span) * 100}%`,
      width: `${Math.max(1, ((day(end) - day(start)) / span) * 100)}%`,
    };
  };

  const periodsText = (periods: { start: string; end: string }[]) =>
    periods.map((p) => `${format(p.start)} – ${format(p.end)}`).join(" ; ");

  // Activité répétée : combien de fois, d'après quoi.
  const repetitionText = (item: ScheduleReviewItem) => {
    const r = item.repetition;
    if (!r) return null;
    if (r.source === "budget")
      return t("schedule.review.repetition.budget", { count: r.count, line: r.line });
    if (r.every_months)
      return t("schedule.review.repetition.every", { count: r.count, months: r.every_months });
    return t("schedule.review.repetition.title", { count: r.count });
  };

  // D'où vient la durée attendue : le budget, ou le type d'activité.
  const basis = (item: ScheduleReviewItem) => {
    const expected = item.expected;
    if (!expected) return null;
    if (item.repetition || item.current_periods?.length) {
      if (expected.source === "type")
        return t("schedule.review.basis.occurrence", {
          count: expected.days,
          type: t(`schedule.review.types.${expected.type}`),
        });
      if (expected.source === "budget")
        return t("schedule.review.basis.occurrenceBudget", { count: expected.days });
      return t("schedule.review.basis.occurrenceDefault", { count: expected.days });
    }
    if (expected.source === "budget")
      return t("schedule.review.basis.budget", { count: expected.days, line: expected.line });
    const type = t(`schedule.review.types.${expected.type}`);
    if (expected.sessions > 1)
      return t("schedule.review.basis.sessions", {
        count: expected.days,
        sessions: expected.sessions,
        type,
      });
    return t("schedule.review.basis.type", {
      count: expected.days,
      type,
      min: expected.type_min,
      max: expected.type_max,
    });
  };

  const row = (item: ScheduleReviewItem) => {
    const kept = !skipped.has(item.node_id);
    const current = currentOf(item).map((p) => bar(p.start, p.end));
    const proposed = item.changed ? proposedOf(item).map((p) => bar(p.start, p.end)) : [];
    const currentPeriods = currentOf(item);
    const proposedPeriods = proposedOf(item);
    return (
      <li
        key={item.node_id}
        className={cn(
          "grid gap-2 px-3 py-3 text-sm lg:grid-cols-[auto_minmax(0,1.2fr)_minmax(0,1fr)_minmax(0,1fr)] lg:items-start lg:gap-4",
          item.changed && !kept && "opacity-50",
        )}
      >
        {item.changed ? (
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
        ) : (
          <span className="w-[13px]" />
        )}
        <div className="min-w-0">
          <p className="font-medium text-slate-900">
            <span className="font-mono text-xs text-slate-500">{item.code}</span> {item.title}
          </p>
          <div className="mt-1 flex flex-wrap gap-1">
            {item.issues.map((issue) => (
              <Badge key={issue} tone="warning">
                {t(`schedule.review.issues.${issue}`)}
              </Badge>
            ))}
            {item.fixed && <Badge>{t("schedule.review.fixed")}</Badge>}
          </div>
        </div>
        <div className="text-slate-700">
          <p className="text-xs text-slate-500">{t("schedule.review.current")}</p>
          <p>
            {currentPeriods.length > 1 && (
              <span className="font-medium">
                {t("schedule.review.occurrences", { count: currentPeriods.length })} :{" "}
              </span>
            )}
            {currentPeriods.length
              ? periodsText(currentPeriods)
              : `${format(item.current_start)} – ${format(item.current_end)}`}
          </p>
          <p className="mt-1 text-xs text-slate-500">{t("schedule.review.proposed")}</p>
          <p className={cn(item.changed && "font-medium text-brand-800")}>
            {item.changed && proposedPeriods.length > 1 && (
              <>{t("schedule.review.occurrences", { count: proposedPeriods.length })} : </>
            )}
            {item.changed ? periodsText(proposedPeriods) : t("schedule.review.unchanged")}
          </p>
          {item.repetition && <p className="mt-1 text-xs text-slate-500">{repetitionText(item)}</p>}
          {item.expected && <p className="mt-1 text-xs text-slate-500">{basis(item)}</p>}
        </div>
        <div className="relative hidden h-10 rounded-md bg-slate-50 ring-1 ring-slate-100 lg:block">
          {current.map(
            (style, index) =>
              style && (
                <span
                  key={`c${index}`}
                  className="absolute top-1.5 h-2.5 rounded-sm bg-slate-300"
                  style={style}
                  title={t("schedule.review.current")}
                />
              ),
          )}
          {proposed.map(
            (style, index) =>
              style && (
                <span
                  key={`p${index}`}
                  className="absolute bottom-1.5 h-2.5 rounded-sm bg-brand-600"
                  style={style}
                  title={t("schedule.review.proposed")}
                />
              ),
          )}
        </div>
      </li>
    );
  };

  return (
    <Card>
      <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div className="flex gap-3">
          <span className="inline-flex size-10 shrink-0 items-center justify-center rounded-xl bg-brand-50 text-brand-700 ring-1 ring-brand-100">
            <Icon name="sparkles" className="size-5" />
          </span>
          <div>
            <h2 className="text-base font-semibold tracking-tight text-slate-900">
              {t("schedule.review.title")}
            </h2>
            <p className="mt-1 max-w-2xl text-sm text-slate-600">{t("schedule.review.intro")}</p>
          </div>
        </div>
        {!open && (
          <Button
            onClick={() => {
              setDone(null);
              setOpen(true);
            }}
          >
            {t("schedule.review.open")}
          </Button>
        )}
      </div>

      {open && (
        <div className="mt-4 space-y-3">
          <p className="rounded-lg bg-slate-50 px-3 py-2 text-xs leading-relaxed text-slate-600">
            {t("schedule.review.rules")}
          </p>
          <ErrorText error={review.error ?? apply.error} />
          {review.isFetching && <p className="text-sm text-slate-500">{t("common.loading")}</p>}
          {data && !data.can_propose && (
            <p className="text-sm text-mango-700">{t("schedule.review.noDates")}</p>
          )}
          {done !== null && (
            <p role="status" className="text-sm font-medium text-brand-800">
              {t("schedule.review.applied", { count: done })}
            </p>
          )}
          {data && shown.length === 0 && !review.isFetching && (
            <p className="text-sm font-medium text-emerald-700">{t("schedule.review.allGood")}</p>
          )}
          {shown.length > 0 && (
            <>
              <p className="text-sm text-slate-700">
                {t("schedule.review.summary", {
                  count: shown.filter((i) => i.issues.length > 0).length,
                })}
              </p>
              {data?.window_start && data.window_end && (
                <p className="text-xs text-slate-500">
                  {t("schedule.review.window", {
                    start: format(data.window_start),
                    end: format(data.window_end),
                  })}
                </p>
              )}
              <ul className="divide-y divide-slate-100 rounded-xl border border-slate-200/80">
                {shown.map(row)}
              </ul>
              <div className="flex flex-wrap gap-2">
                <Button
                  disabled={chosen.length === 0 || apply.isPending}
                  onClick={() => apply.mutate()}
                >
                  <Icon name="check" />
                  {t("schedule.review.apply", { count: chosen.length })}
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
