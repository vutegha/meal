import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { type ReactNode, useState } from "react";
import { useTranslation } from "react-i18next";

import { ActivitySearch } from "@/components/ActivityPicker";
import { searchActivities } from "@/lib/activitySearch";
import { Card } from "@/components/ui";
import { useCurrentOrg } from "@/features/orgs/useCurrentOrg";
import { permissions } from "@/lib/permissions";
import type { LogframeNode, Participants, Project } from "@/lib/api";
import { flattenTree, formatMoney, formatNumber, formatRate } from "@/lib/format";
import {
  budgetSummaryQuery,
  executionsSummaryQuery,
  feedbackStatsQuery,
  indicatorsQuery,
  logframeQuery,
  teamQuery,
  torsQuery,
} from "@/lib/queries";

import { AskProject } from "./AskProject";
import { ProgressBadge } from "./ProgressBadge";
import { TorBadge } from "./TorTab";

function Bar({ rate, tone = "brand" }: { rate: number | null; tone?: "brand" | "red" }) {
  const width = Math.min(100, Math.max(0, (rate ?? 0) * 100));
  return (
    <div className="h-2 w-full overflow-hidden rounded-full bg-slate-100">
      <div
        className={`h-full rounded-full ${tone === "red" ? "bg-red-500" : "bg-brand-600"}`}
        style={{ width: `${width}%` }}
      />
    </div>
  );
}

export function Kpi({
  label,
  value,
  children,
}: {
  label: string;
  value: string;
  children?: ReactNode;
}) {
  return (
    <div className="rounded-xl border border-slate-200/80 bg-white p-4 shadow-[0_1px_2px_rgba(23,36,42,0.04),0_1px_3px_rgba(23,36,42,0.06)]">
      <p className="text-xs font-medium tracking-wide text-slate-500 uppercase">{label}</p>
      <p className="mt-1 text-2xl font-semibold text-brand-800 tabular-nums">{value}</p>
      <div className="mt-2 space-y-1 text-xs text-slate-600">{children}</div>
    </div>
  );
}

const PEOPLE: (keyof Omit<Participants, "with_disability">)[] = ["women", "men", "girls", "boys"];
const PEOPLE_COLORS = ["bg-brand-700", "bg-brand-400", "bg-mango-500", "bg-slate-500"];

/** Vue d'ensemble : budget, réalisations, personnes atteintes, indicateurs et suivi par activité. */
export function DashboardTab({ orgId, project }: { orgId: string; project: Project }) {
  const { t, i18n } = useTranslation();
  const lang = i18n.language;
  const { role } = useCurrentOrg();
  const logframe = useQuery(logframeQuery(orgId, project.id));
  const budget = useQuery(budgetSummaryQuery(orgId, project.id));
  const indicators = useQuery(indicatorsQuery(orgId, project.id));
  const executions = useQuery(executionsSummaryQuery(orgId, project.id));
  const tors = useQuery(torsQuery(orgId, project.id));
  const feedback = useQuery(feedbackStatsQuery(orgId, project.id));
  const [query, setQuery] = useState("");

  if ([logframe, budget, indicators, executions, tors].some((q) => q.isPending))
    return <p className="text-sm text-slate-500">{t("common.loading")}</p>;

  const activities = flattenTree(logframe.data ?? []).filter(
    (n) => n.level === "activity" || n.level === "sub_activity",
  );
  // Bilan par activité calculé par le serveur : aucune exécution n'est chargée une à une.
  const runs = executions.data ?? [];
  const shown = searchActivities(activities, query);
  const runsByActivity = new Map(runs.map((r) => [r.activity_id, r]));
  const done = new Set(runs.filter((r) => r.completed > 0).map((r) => r.activity_id));
  const people = runs.reduce(
    (sum, e) => {
      for (const key of [...PEOPLE, "with_disability"] as const) sum[key] += e.participants[key];
      return sum;
    },
    { women: 0, men: 0, girls: 0, boys: 0, with_disability: 0 } as Participants,
  );
  const reached = PEOPLE.reduce((sum, key) => sum + people[key], 0);
  // Comparé à ce qui est attendu à date (cibles par période ou prorata), pas à la cible finale.
  const onTrack = (indicators.data ?? []).filter((i) => i.status === "on_track").length;
  const torByActivity = new Map((tors.data ?? []).map((tor) => [tor.activity_id, tor]));
  const budgetByActivity = new Map(
    (budget.data?.by_activity ?? []).map((row) => [row.activity_id, row]),
  );
  const money = (value: string | number) => formatMoney(value, project.currency, lang);

  if (!activities.length && !(indicators.data ?? []).length)
    return (
      <Card>
        <p className="text-sm text-slate-600">{t("dashboard.empty")}</p>
      </Card>
    );

  return (
    <>
      {permissions.plan(role) && <AskProject orgId={orgId} projectId={project.id} />}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Kpi label={t("dashboard.budget")} value={formatRate(budget.data?.execution_rate, lang)}>
          <Bar rate={budget.data?.execution_rate ?? 0} />
          <p>
            {t("dashboard.budgetOf", {
              spent: money(budget.data?.spent ?? 0),
              planned: money(budget.data?.planned ?? 0),
            })}
          </p>
          {!!budget.data?.over_budget_lines && (
            <p className="text-red-700">
              {t("dashboard.overLines", { count: budget.data.over_budget_lines })}
            </p>
          )}
        </Kpi>
        <Kpi label={t("dashboard.activities")} value={String(done.size)}>
          <Bar rate={activities.length ? done.size / activities.length : 0} />
          <p>{t("dashboard.activitiesOf", { total: activities.length })}</p>
        </Kpi>
        <Kpi label={t("dashboard.participants")} value={formatNumber(reached, lang)}>
          {reached > 0 && (
            <div className="flex h-2 w-full overflow-hidden rounded-full bg-slate-100">
              {PEOPLE.map((key, index) => (
                <div
                  key={key}
                  className={PEOPLE_COLORS[index]}
                  style={{ width: `${(people[key] / reached) * 100}%` }}
                />
              ))}
            </div>
          )}
          <p>{t("dashboard.disability", { count: people.with_disability })}</p>
        </Kpi>
        <Kpi
          label={t("dashboard.indicators")}
          value={`${onTrack} / ${(indicators.data ?? []).length}`}
        >
          <Bar rate={indicators.data?.length ? onTrack / indicators.data.length : 0} />
          <p>{t("dashboard.indicatorsOnTrack", { count: onTrack })}</p>
        </Kpi>
      </div>

      <UpcomingCard orgId={orgId} project={project} activities={activities} />

      {!!feedback.data?.total && (
        <Card title={t("dashboard.accountability")}>
          <p className="text-sm text-slate-700">
            {t("dashboard.feedbackSummary", {
              total: feedback.data.total,
              open: feedback.data.open,
              rate: formatRate(feedback.data.response_rate, lang),
            })}
            {feedback.data.overdue > 0 && (
              <span className="ml-2 rounded bg-red-100 px-1.5 py-0.5 text-xs font-medium text-red-800">
                {t("dashboard.feedbackOverdue", { count: feedback.data.overdue })}
              </span>
            )}{" "}
            <Link to="." search={{ tab: "feedback" }} className="text-brand-700 hover:underline">
              {t("dashboard.seeFeedback")}
            </Link>
          </p>
        </Card>
      )}

      {reached > 0 && (
        <Card title={t("dashboard.disaggregation")}>
          <ul className="grid grid-cols-2 gap-3 text-sm sm:grid-cols-5">
            {PEOPLE.map((key, index) => (
              <li key={key} className="flex items-center gap-2">
                <span className={`size-3 rounded-sm ${PEOPLE_COLORS[index]}`} />
                <span className="text-slate-600">{t(`execution.people.${key}`)}</span>
                <span className="ml-auto font-semibold tabular-nums">
                  {formatNumber(people[key], lang)}
                </span>
              </li>
            ))}
            <li className="flex items-center gap-2">
              <span className="text-slate-600">♿ {t("execution.people.with_disability")}</span>
              <span className="ml-auto font-semibold tabular-nums">
                {formatNumber(people.with_disability, lang)}
              </span>
            </li>
          </ul>
        </Card>
      )}

      <Card title={t("dashboard.byIndicator")}>
        {indicators.data?.length ? (
          <ul className="space-y-3">
            {indicators.data.map((indicator) => (
              <li key={indicator.id} className="grid gap-1 sm:grid-cols-[1fr_12rem] sm:gap-4">
                <p className="text-sm">
                  <span className="mr-2 font-mono text-xs text-slate-500">{indicator.code}</span>
                  {indicator.name}
                </p>
                <div>
                  <p className="text-xs text-slate-600 tabular-nums">
                    {formatNumber(indicator.achieved ?? 0, lang)}
                    {indicator.target !== null
                      ? ` / ${formatNumber(indicator.target, lang)} ${indicator.unit}`
                      : ` ${indicator.unit} · ${t("dashboard.noTarget")}`}
                    {indicator.achievement_rate !== null &&
                      ` · ${formatRate(indicator.achievement_rate, lang)}`}
                  </p>
                  <Bar rate={indicator.achievement_rate} />
                  <ProgressBadge
                    status={indicator.status}
                    expected={indicator.expected_to_date}
                    unit={indicator.unit}
                  />
                </div>
              </li>
            ))}
          </ul>
        ) : (
          <p className="text-sm text-slate-500">{t("dashboard.noIndicator")}</p>
        )}
      </Card>

      <Card title={t("dashboard.byActivity")}>
        {activities.length > 0 && (
          <ActivitySearch
            className="mb-2"
            value={query}
            onChange={setQuery}
            count={shown.length}
            total={activities.length}
          />
        )}
        {activities.length ? (
          <div className="-mx-5 overflow-x-auto px-5">
            <table className="w-full text-sm sm:min-w-[36rem]">
              <thead>
                <tr className="text-left text-xs text-slate-500">
                  <th className="py-2 font-medium">{t("dashboard.colActivity")}</th>
                  <th className="hidden py-2 font-medium sm:table-cell">{t("dashboard.colTor")}</th>
                  <th className="py-2 text-right font-medium">{t("dashboard.colExecutions")}</th>
                  <th className="hidden py-2 text-right font-medium sm:table-cell">
                    {t("dashboard.colReports")}
                  </th>
                  <th className="w-28 py-2 pl-4 font-medium sm:w-40">{t("dashboard.colBudget")}</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {shown.map((activity) => {
                  const tor = torByActivity.get(activity.id);
                  const count = runsByActivity.get(activity.id)?.count ?? 0;
                  const line = budgetByActivity.get(activity.id);
                  return (
                    <tr key={activity.id}>
                      <td className="py-2 pr-3">
                        <ActivityLink activity={activity} />
                      </td>
                      <td className="hidden py-2 pr-3 sm:table-cell">
                        {tor ? (
                          <Link to="." search={{ tab: "tor", tor: tor.id }}>
                            <TorBadge status={tor.status} />
                          </Link>
                        ) : (
                          <span className="text-xs text-slate-400">–</span>
                        )}
                      </td>
                      <td className="py-2 text-right tabular-nums">
                        {count ? (
                          <Link
                            to="."
                            search={{ tab: "execution" }}
                            className="text-brand-700 hover:underline"
                          >
                            {count}
                          </Link>
                        ) : (
                          <span className="text-slate-400">0</span>
                        )}
                      </td>
                      <td className="hidden py-2 text-right tabular-nums sm:table-cell">
                        {runsByActivity.get(activity.id)?.approved_reports ?? 0}
                      </td>
                      <td className="py-2 pl-4">
                        {line ? (
                          <>
                            <Bar
                              rate={line.execution_rate}
                              tone={(line.execution_rate ?? 0) > 1 ? "red" : "brand"}
                            />
                            <p className="mt-0.5 text-xs text-slate-500 tabular-nums">
                              {formatRate(line.execution_rate, lang)} · {money(line.planned)}
                            </p>
                          </>
                        ) : (
                          <span className="text-xs text-slate-400">–</span>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        ) : (
          <p className="text-sm text-slate-500">{t("dashboard.noActivity")}</p>
        )}
      </Card>
    </>
  );
}

/** Titre d'une activité : ouvre sa fiche dans le chronogramme. */
function ActivityLink({
  activity,
  className = "",
}: {
  activity: LogframeNode;
  className?: string;
}) {
  return (
    <Link
      to="."
      search={{ tab: "schedule", activity: activity.id }}
      className={`hover:text-brand-700 hover:underline ${className}`}
    >
      <span className="mr-1.5 font-mono text-xs text-slate-500">{activity.code}</span>
      {activity.title}
    </Link>
  );
}

/** Activités des 30 prochains jours et activités en retard, avec leur responsable. */
function UpcomingCard({
  orgId,
  project,
  activities,
}: {
  orgId: string;
  project: Project;
  activities: LogframeNode[];
}) {
  const { t, i18n } = useTranslation();
  const team = useQuery(teamQuery(orgId, project.id));
  const names = new Map((team.data?.members ?? []).map((m) => [m.user_id, m.full_name]));
  // Bornes figées au premier affichage : aujourd'hui et dans 30 jours.
  const [[today, horizon]] = useState(() => {
    const now = new Date();
    const later = new Date(now);
    later.setDate(later.getDate() + 30);
    return [now.toISOString().slice(0, 10), later.toISOString().slice(0, 10)];
  });
  const rows = activities
    .filter((a) => a.status !== "done" && a.planned_start && a.planned_end)
    // En retard (fin passée) ou qui se déroule dans les 30 prochains jours.
    .filter((a) => a.planned_start! <= horizon)
    .sort((a, b) => (a.planned_end! < b.planned_end! ? -1 : 1))
    .slice(0, 8);
  if (rows.length === 0) return null;
  const date = (iso: string) =>
    new Date(`${iso}T12:00:00`).toLocaleDateString(i18n.language, {
      day: "numeric",
      month: "short",
    });
  return (
    <Card title={t("dashboard.upcoming.title")}>
      <ul className="divide-y divide-slate-100 text-sm">
        {rows.map((a) => {
          const late = a.planned_end! < today;
          return (
            <li
              key={a.id}
              className="relative -mx-2 flex flex-wrap items-center gap-x-3 gap-y-1 rounded-md px-2 py-2 hover:bg-slate-50"
            >
              {/* Toute la ligne ouvre la fiche de l'activité. */}
              <ActivityLink activity={a} className="min-w-0 flex-1 after:absolute after:inset-0" />
              <span className="text-xs text-slate-600">
                {date(a.planned_start!)} – {date(a.planned_end!)}
              </span>
              <span className="w-40 truncate text-xs text-slate-600">
                {a.responsible_id && names.has(a.responsible_id)
                  ? names.get(a.responsible_id)
                  : t("schedule.noResponsible")}
              </span>
              <span
                className={`rounded-full px-2 py-0.5 text-xs font-medium ${
                  late
                    ? "bg-red-50 text-red-700"
                    : a.status === "in_progress"
                      ? "bg-mango-50 text-mango-700"
                      : "bg-slate-100 text-slate-700"
                }`}
              >
                {late ? t("dashboard.upcoming.late") : t(`schedule.status.${a.status ?? "todo"}`)}
              </span>
            </li>
          );
        })}
      </ul>
      <Link
        to="."
        search={{ tab: "schedule" }}
        className="mt-2 inline-block text-sm font-medium text-brand-700 hover:underline"
      >
        {t("dashboard.upcoming.seeSchedule")}
      </Link>
    </Card>
  );
}
