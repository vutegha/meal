import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useNavigate, useSearch } from "@tanstack/react-router";
import {
  type FormEvent,
  type KeyboardEvent,
  type PointerEvent,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import { useTranslation } from "react-i18next";

import { ActivitySearch } from "@/components/ActivityPicker";
import { Button, Card, ErrorText } from "@/components/ui";
import { useCurrentOrg } from "@/features/orgs/useCurrentOrg";
import {
  type LogframeNode,
  type Project,
  projectsApi,
  type TaskStatus,
  type Team,
  torApi,
} from "@/lib/api";
import { flattenTree, formatNumber, formatRate } from "@/lib/format";
import { tabAccess } from "@/lib/access";
import { sendOrQueue, usePendingActions } from "@/lib/outbox";
import { permissions } from "@/lib/permissions";
import {
  executionsQuery,
  executionsSummaryQuery,
  indicatorsQuery,
  logframeQuery,
  teamQuery,
  torsQuery,
} from "@/lib/queries";
import {
  type ActivityState,
  activityState,
  type DragMode,
  dragPeriod,
  initials,
  monthEndIso,
  monthIndex,
  monthStartIso,
  onlyAssigned,
  relatedIndicators,
  type ScheduleFilter,
  onlyMatching,
  scheduleRows,
  timelineRange,
  todayIndex,
} from "@/lib/schedule";

import { AutoPlanCard } from "./AutoPlanCard";
import { ScheduleValidationCard } from "./MealPlanTab";
import { ScheduleReviewCard } from "./ScheduleReviewCard";
import { HoursField } from "./HoursField";
import { ActivityRecordings } from "./ActivityRecordings";
import { CommentThread } from "./CommentThread";
import { TorBadge } from "./TorTab";
import { JobProgress } from "./JobProgress";
import { useJob } from "./useJob";
import { WaitingNote } from "./WaitingNote";

/** Largeur d'un mois dans le diagramme, en pixels. */
const COL = 44;

type Period = [number, number];
/** Dates exactes saisies dans la fiche, au format AAAA-MM-JJ. */
type Dates = [string, string];

interface Drag {
  id: string;
  mode: DragMode;
  x: number;
  origin: Period;
  period: Period;
  moved: boolean;
}

const barStyles: Record<ActivityState, string> = {
  unscheduled: "bg-slate-300 text-slate-700",
  planned: "bg-sky-600 text-white",
  in_progress: "bg-amber-500 text-white",
  executed: "bg-emerald-600 text-white",
};

const dotStyles: Record<ActivityState, string> = {
  unscheduled: "bg-slate-300",
  planned: "bg-sky-600",
  in_progress: "bg-amber-500",
  executed: "bg-emerald-600",
};

function StateBadge({ state }: { state: ActivityState }) {
  const { t } = useTranslation();
  return (
    <span className="inline-flex items-center gap-1.5 text-xs font-medium text-slate-700">
      <span className={`h-2.5 w-2.5 rounded-full ${dotStyles[state]}`} />
      {t(`schedule.state.${state}`)}
    </span>
  );
}

function useMonthFormat() {
  const { i18n } = useTranslation();
  return useMemo(() => {
    const short = new Intl.DateTimeFormat(i18n.language, { month: "short" });
    const long = new Intl.DateTimeFormat(i18n.language, { month: "short", year: "numeric" });
    const date = (index: number) => new Date(Math.floor(index / 12), index % 12, 1);
    return {
      month: (index: number) => short.format(date(index)).replace(".", ""),
      period: ([start, end]: Period) =>
        start === end
          ? long.format(date(start))
          : `${long.format(date(start))} – ${long.format(date(end))}`,
    };
  }, [i18n.language]);
}

const periodOf = (node: LogframeNode): Period | null =>
  node.planned_start && node.planned_end
    ? [monthIndex(node.planned_start), monthIndex(node.planned_end)]
    : null;

/** Activité répétée (mars, octobre, puis janvier…) : une barre par occurrence. */
const repeatedOf = (node: LogframeNode): Period[] =>
  (node.periods ?? []).length > 1
    ? (node.periods ?? []).map((p) => [monthIndex(p.start), monthIndex(p.end)])
    : [];

export function ScheduleTab({ orgId, project }: { orgId: string; project: Project }) {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const { role, me } = useCurrentOrg();
  const canPlan = permissions.plan(role);
  const logframe = useQuery(logframeQuery(orgId, project.id));
  const team = useQuery(teamQuery(orgId, project.id));
  const names = new Map((team.data?.members ?? []).map((m) => [m.user_id, m.full_name]));
  const [mineOnly, setMineOnly] = useState(false);
  const summary = useQuery(executionsSummaryQuery(orgId, project.id));
  const runsByActivity = new Map((summary.data ?? []).map((r) => [r.activity_id, r]));
  // État de chaque activité d'après le bilan du serveur (terminée, en cours).
  const runStates = (summary.data ?? []).map((r) => ({
    activity_id: r.activity_id,
    status: r.completed > 0 ? ("completed" as const) : ("in_progress" as const),
  }));
  const formatMonth = useMonthFormat();

  const [picked, setSelected] = useState<string | null>(null);
  const [drag, setDrag] = useState<Drag | null>(null);
  // Périodes enregistrées mais pas encore relues depuis l'API : la barre ne revient pas en arrière.
  const [pending, setPending] = useState<Record<string, Period | null>>({});

  const nodes = useMemo(() => flattenTree(logframe.data ?? []), [logframe.data]);
  const byId = useMemo(() => new Map(nodes.map((n) => [n.id, n])), [nodes]);

  // Lien « Ouvrir » d'une activité (Ma journée, notifications) : sa fiche s'ouvre directement.
  const { activity: linked } = useSearch({ from: "/orgs/$orgId/projects/$projectId" });
  const navigateTab = useNavigate();
  const fromLink = linked && byId.has(linked) ? linked : null;
  const selected = picked ?? fromLink;
  const closePanel = () => {
    setSelected(null);
    if (linked) {
      void navigateTab({
        to: "/orgs/$orgId/projects/$projectId",
        params: { orgId, projectId: project.id },
        search: { tab: "schedule" },
        replace: true,
      });
    }
  };
  const [filter, setFilter] = useState<ScheduleFilter>({ outcome: null, outputs: [] });
  const allRows = scheduleRows(nodes, byId, { outcome: null, outputs: [] });
  const activities = allRows.filter((n) => n.level !== "output");
  // Le filtre n'agit que sur l'affichage : l'échelle de temps reste celle de tout le projet.
  const [query, setQuery] = useState("");
  const rows = onlyMatching(
    onlyAssigned(scheduleRows(nodes, byId, filter), mineOnly ? me.id : null),
    query,
  );
  const shownActivities = rows.filter((n) => n.level !== "output").length;
  const outcomes = nodes.filter((n) => n.level === "outcome");
  const outputs = nodes.filter(
    (n) => n.level === "output" && (!filter.outcome || n.parent_id === filter.outcome),
  );
  const toggleOutput = (id: string) =>
    setFilter((f) => ({
      ...f,
      outputs: f.outputs.includes(id) ? f.outputs.filter((o) => o !== id) : [...f.outputs, id],
    }));
  const bounds = timelineRange(project, activities);
  const months = Array.from({ length: bounds.last - bounds.first + 1 }, (_, i) => bounds.first + i);

  const save = useMutation({
    mutationFn: ({
      id,
      period,
      dates,
      periods,
    }: {
      id: string;
      period: Period | null;
      dates?: Dates;
      periods?: Dates[];
    }) =>
      projectsApi.updateNode(
        orgId,
        project.id,
        id,
        periods && periods.length > 1
          ? { periods: periods.map(([start, end]) => ({ start, end })) }
          : dates
            ? { planned_start: dates[0], planned_end: dates[1] }
            : period
              ? { planned_start: monthStartIso(period[0]), planned_end: monthEndIso(period[1]) }
              : { planned_start: null, planned_end: null },
      ),
    onMutate: ({ id, period }) => setPending((p) => ({ ...p, [id]: period })),
    onSettled: async (_data, _error, { id }) => {
      await queryClient.invalidateQueries({ queryKey: logframeQuery(orgId, project.id).queryKey });
      setPending((p) => {
        const next = { ...p };
        delete next[id];
        return next;
      });
    },
  });

  const periodFor = (node: LogframeNode): Period | null => {
    if (drag?.id === node.id) return drag.period;
    if (node.id in pending) return pending[node.id];
    return periodOf(node);
  };
  const stateFor = (node: LogframeNode) =>
    activityState({ id: node.id, planned_start: periodFor(node) ? "x" : null }, runStates);

  const onPointerDown = (event: PointerEvent<HTMLDivElement>, node: LogframeNode) => {
    if (event.button !== 0) return;
    const handle = (event.target as HTMLElement).closest<HTMLElement>("[data-drag]");
    const current = periodFor(node);
    // Activité répétée : ses périodes se modifient dans la fiche, pas en glissant.
    if (!canPlan || repeatedOf(node).length) {
      if (handle) setSelected(node.id);
      return;
    }
    let mode: DragMode;
    let origin: Period;
    if (handle && current) {
      mode = handle.dataset.drag as DragMode;
      origin = current;
    } else {
      const left = event.currentTarget.getBoundingClientRect().left;
      const month = bounds.first + Math.floor((event.clientX - left) / COL);
      mode = "create";
      origin = [month, month];
    }
    event.preventDefault();
    event.currentTarget.setPointerCapture(event.pointerId);
    setDrag({
      id: node.id,
      mode,
      x: event.clientX,
      origin,
      period: origin,
      moved: mode === "create",
    });
  };

  const onPointerMove = (event: PointerEvent<HTMLDivElement>) => {
    if (!drag) return;
    const delta = Math.round((event.clientX - drag.x) / COL);
    const period = dragPeriod(drag.mode, drag.origin[0], drag.origin[1], delta, bounds);
    if (period[0] !== drag.period[0] || period[1] !== drag.period[1] || (delta && !drag.moved))
      setDrag({ ...drag, period, moved: drag.moved || delta !== 0 });
  };

  const onPointerUp = () => {
    if (!drag) return;
    const node = byId.get(drag.id);
    setDrag(null);
    if (!drag.moved) {
      setSelected(drag.id);
      return;
    }
    const before = node ? periodOf(node) : null;
    if (before && before[0] === drag.period[0] && before[1] === drag.period[1]) return;
    save.mutate({ id: drag.id, period: drag.period });
  };

  const onKeyDown = (event: KeyboardEvent<HTMLDivElement>, node: LogframeNode) => {
    const current = periodFor(node);
    if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      setSelected(node.id);
      return;
    }
    if (
      !canPlan ||
      !current ||
      repeatedOf(node).length ||
      (event.key !== "ArrowLeft" && event.key !== "ArrowRight")
    )
      return;
    event.preventDefault();
    const delta = event.key === "ArrowLeft" ? -1 : 1;
    const period = dragPeriod(
      event.shiftKey ? "end" : "move",
      current[0],
      current[1],
      delta,
      bounds,
    );
    if (period[0] !== current[0] || period[1] !== current[1]) save.mutate({ id: node.id, period });
  };

  if (logframe.isPending) return <p className="text-sm text-slate-500">{t("common.loading")}</p>;

  const width = months.length * COL;
  const today = todayIndex();
  const now = new Date();
  const todayOffset =
    today >= bounds.first && today <= bounds.last
      ? (today - bounds.first + (now.getDate() - 1) / 31) * COL
      : null;
  const years = months.reduce<{ year: number; count: number }[]>((acc, month) => {
    const year = Math.floor(month / 12);
    if (acc.at(-1)?.year === year) acc.at(-1)!.count += 1;
    else acc.push({ year, count: 1 });
    return acc;
  }, []);
  const grid = {
    backgroundImage: "linear-gradient(to right, rgb(226 232 240) 1px, transparent 1px)",
    backgroundSize: `${COL}px 100%`,
  };
  const selectedNode = selected ? byId.get(selected) : undefined;

  return (
    <>
      <Card title={t("schedule.title")}>
        <p className="mb-3 text-sm text-slate-600">{t("schedule.intro")}</p>
        {!project.start_date && (
          <p className="mb-3 rounded-md bg-amber-50 px-3 py-2 text-sm text-amber-800">
            {t("schedule.noDates")}
          </p>
        )}
        <ErrorText error={logframe.error ?? save.error} />
        {activities.length > 0 && (
          <ActivitySearch
            className="mb-3"
            value={query}
            onChange={setQuery}
            count={shownActivities}
            total={activities.length}
          />
        )}
        {activities.some((n) => n.responsible_id === me.id) && (
          <label className="mb-3 inline-flex items-center gap-2 text-sm text-slate-700">
            <input
              type="checkbox"
              checked={mineOnly}
              onChange={(e) => setMineOnly(e.target.checked)}
            />
            {t("schedule.mineOnly")}
          </label>
        )}
        {activities.length > 0 && allRows.length - activities.length > 1 && (
          <div
            className="mb-3 space-y-2 rounded-lg bg-slate-50 p-3"
            role="group"
            aria-label={t("schedule.filter")}
          >
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-xs font-semibold text-slate-600">{t("schedule.filter")}</span>
              {outcomes.length > 1 && (
                <select
                  aria-label={t("schedule.outcome")}
                  className="max-w-xs rounded-md border border-slate-300 bg-white px-2 py-1 text-sm"
                  value={filter.outcome ?? ""}
                  onChange={(e) => setFilter({ outcome: e.target.value || null, outputs: [] })}
                >
                  <option value="">{t("schedule.allOutcomes")}</option>
                  {outcomes.map((outcome) => (
                    <option key={outcome.id} value={outcome.id}>
                      {outcome.code} {outcome.title}
                    </option>
                  ))}
                </select>
              )}
              <span className="text-xs text-slate-500">
                {t("schedule.shown", { shown: shownActivities, total: activities.length })}
              </span>
            </div>
            <div className="flex flex-wrap gap-1.5">
              <button
                type="button"
                aria-pressed={filter.outputs.length === 0}
                onClick={() => setFilter((f) => ({ ...f, outputs: [] }))}
                className={`rounded-full border px-3 py-1 text-xs font-medium ${
                  filter.outputs.length === 0
                    ? "border-brand-700 bg-brand-700 text-white"
                    : "border-slate-300 bg-white text-slate-700 hover:bg-slate-100"
                }`}
              >
                {t("schedule.allOutputs")}
              </button>
              {outputs.map((output) => {
                const active = filter.outputs.includes(output.id);
                return (
                  <button
                    key={output.id}
                    type="button"
                    aria-pressed={active}
                    title={output.title}
                    onClick={() => toggleOutput(output.id)}
                    className={`max-w-xs truncate rounded-full border px-3 py-1 text-xs ${
                      active
                        ? "border-brand-700 bg-brand-50 font-semibold text-brand-800"
                        : "border-slate-300 bg-white text-slate-700 hover:bg-slate-100"
                    }`}
                  >
                    <span className="font-mono">{output.code}</span> {output.title}
                  </button>
                );
              })}
            </div>
          </div>
        )}
        {activities.length === 0 ? (
          <p className="text-sm text-slate-500">{t("schedule.noActivity")}</p>
        ) : rows.length === 0 ? (
          <p className="text-sm text-slate-500">{t("schedule.noMatch")}</p>
        ) : (
          <div className="overflow-x-auto rounded-lg border border-slate-200" data-testid="gantt">
            <div className="min-w-max text-sm select-none">
              <div className="flex border-b border-slate-200 bg-slate-50 text-xs text-slate-500">
                <div className="sticky left-0 z-20 flex w-40 shrink-0 items-end border-r border-slate-200 bg-slate-50 px-3 py-1.5 font-medium sm:w-72">
                  {t("schedule.activity")}
                </div>
                <div style={{ width }}>
                  <div className="flex border-b border-slate-200">
                    {years.map(({ year, count }) => (
                      <div
                        key={year}
                        style={{ width: count * COL }}
                        className="truncate border-r border-slate-200 px-2 py-1 font-semibold text-slate-700"
                      >
                        {year}
                      </div>
                    ))}
                  </div>
                  <div className="flex">
                    {months.map((month) => (
                      <div
                        key={month}
                        style={{ width: COL }}
                        className={`border-r border-slate-200 py-1 text-center capitalize ${
                          month === today ? "font-semibold text-brand-800" : ""
                        }`}
                      >
                        {formatMonth.month(month)}
                      </div>
                    ))}
                  </div>
                </div>
              </div>

              {rows.map((node) => {
                if (node.level === "output")
                  return (
                    <div key={node.id} className="flex border-b border-slate-200 bg-slate-50/70">
                      <div className="sticky left-0 z-10 w-40 shrink-0 truncate border-r border-slate-200 bg-slate-50 px-3 py-1.5 text-xs font-semibold text-slate-700 sm:w-72">
                        <span className="mr-1.5 font-mono text-slate-500">{node.code}</span>
                        {node.title}
                      </div>
                      <div style={{ width, ...grid }} />
                    </div>
                  );
                const period = periodFor(node);
                const repeated = node.id in pending || drag?.id === node.id ? [] : repeatedOf(node);
                const state = stateFor(node);
                const sub = node.level === "sub_activity";
                const dragging = drag?.id === node.id;
                const months = runsByActivity.get(node.id)?.months ?? [];
                return (
                  <div
                    key={node.id}
                    className={`flex border-b border-slate-100 ${selected === node.id ? "bg-brand-50/60" : "bg-white"}`}
                  >
                    <button
                      type="button"
                      onClick={() => setSelected(node.id)}
                      className={`sticky left-0 z-10 flex w-40 shrink-0 items-center gap-2 border-r border-slate-200 bg-inherit px-3 py-2 text-left hover:bg-slate-50 sm:w-72 ${
                        sub ? "pl-7" : ""
                      }`}
                    >
                      <span className={`h-2 w-2 shrink-0 rounded-full ${dotStyles[state]}`} />
                      <span className="min-w-0 flex-1 truncate" title={node.title}>
                        <span className="mr-1.5 font-mono text-xs text-slate-500">{node.code}</span>{" "}
                        {node.title}
                      </span>
                      {node.responsible_id && names.has(node.responsible_id) && (
                        <span
                          title={t("schedule.responsibleIs", {
                            name: names.get(node.responsible_id),
                          })}
                          className={`hidden h-6 w-6 shrink-0 items-center justify-center rounded-full text-[10px] font-semibold sm:inline-flex ${
                            node.responsible_id === me.id
                              ? "bg-brand-700 text-white"
                              : "bg-slate-200 text-slate-700"
                          }`}
                        >
                          {initials(names.get(node.responsible_id) ?? "")}
                        </span>
                      )}
                      {node.status === "done" && (
                        <span className="sr-only">{t("schedule.status.done")}</span>
                      )}
                    </button>
                    <div
                      className={`relative h-10 ${canPlan ? "cursor-crosshair" : ""}`}
                      style={{ width, ...grid, touchAction: "pan-y" }}
                      onPointerDown={(e) => onPointerDown(e, node)}
                      onPointerMove={onPointerMove}
                      onPointerUp={onPointerUp}
                      onPointerCancel={() => setDrag(null)}
                    >
                      {todayOffset !== null && (
                        <div
                          className="pointer-events-none absolute inset-y-0 w-px bg-red-400"
                          style={{ left: todayOffset }}
                        />
                      )}
                      {repeated.map((occurrence, index) => (
                        <div
                          key={index}
                          data-drag="move"
                          role="button"
                          tabIndex={0}
                          aria-label={t("schedule.occurrenceLabel", {
                            code: node.code,
                            title: node.title,
                            number: index + 1,
                            count: repeated.length,
                            period: formatMonth.period(occurrence),
                          })}
                          title={`${node.code} ${node.title} · ${index + 1}/${repeated.length} · ${formatMonth.period(occurrence)}`}
                          onKeyDown={(e) => onKeyDown(e, node)}
                          className={`absolute top-1/2 flex -translate-y-1/2 cursor-pointer items-center overflow-hidden rounded-md px-1.5 text-xs font-medium shadow-sm ring-brand-800 focus:outline-none focus-visible:ring-2 ${
                            barStyles[state]
                          } ${sub ? "h-5 opacity-90" : "h-7"}`}
                          style={{
                            left: (occurrence[0] - bounds.first) * COL + 2,
                            width: (occurrence[1] - occurrence[0] + 1) * COL - 4,
                          }}
                        >
                          <span className="truncate">{node.code || node.title}</span>
                        </div>
                      ))}
                      {repeated.length ? null : period ? (
                        <div
                          data-drag="move"
                          role="button"
                          tabIndex={0}
                          aria-label={t("schedule.barLabel", {
                            code: node.code,
                            title: node.title,
                            period: formatMonth.period(period),
                          })}
                          title={`${node.code} ${node.title} · ${formatMonth.period(period)}`}
                          onKeyDown={(e) => onKeyDown(e, node)}
                          className={`group absolute top-1/2 flex -translate-y-1/2 items-center overflow-hidden rounded-md px-2 text-xs font-medium shadow-sm ring-brand-800 focus:outline-none focus-visible:ring-2 ${
                            barStyles[state]
                          } ${sub ? "h-5 opacity-90" : "h-7"} ${
                            canPlan
                              ? dragging
                                ? "cursor-grabbing"
                                : "cursor-grab"
                              : "cursor-pointer"
                          } ${dragging ? "ring-2 ring-offset-1" : ""}`}
                          style={{
                            left: (period[0] - bounds.first) * COL + 2,
                            width: (period[1] - period[0] + 1) * COL - 4,
                          }}
                        >
                          {canPlan && (
                            <span
                              data-drag="start"
                              className="absolute inset-y-0 left-0 w-2 cursor-ew-resize rounded-l-md bg-black/10 opacity-0 group-hover:opacity-100"
                            />
                          )}
                          <span className="truncate">{node.code || node.title}</span>
                          {canPlan && (
                            <span
                              data-drag="end"
                              className="absolute inset-y-0 right-0 w-2 cursor-ew-resize rounded-r-md bg-black/10 opacity-0 group-hover:opacity-100"
                            />
                          )}
                        </div>
                      ) : (
                        canPlan && (
                          <span className="pointer-events-none absolute inset-y-0 left-2 flex items-center text-xs text-slate-400 italic">
                            {t("schedule.dragToPlan")}
                          </span>
                        )
                      )}
                      {months.map((day) => {
                        const month = monthIndex(day);
                        if (month < bounds.first || month > bounds.last) return null;
                        return (
                          <span
                            key={day}
                            title={day.slice(0, 7)}
                            className="pointer-events-none absolute bottom-0.5 h-1.5 w-1.5 rotate-45 bg-slate-800"
                            style={{ left: (month - bounds.first) * COL + COL / 2 - 3 }}
                          />
                        );
                      })}
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        )}
        <div className="mt-3 flex flex-wrap items-center gap-4">
          {(["planned", "in_progress", "executed"] as const).map((state) => (
            <StateBadge key={state} state={state} />
          ))}
          <span className="inline-flex items-center gap-1.5 text-xs text-slate-600">
            <span className="h-3 w-px bg-red-400" />
            {t("schedule.today")}
          </span>
          {save.isPending && (
            <span role="status" className="text-xs text-slate-500">
              {t("schedule.saving")}
            </span>
          )}
        </div>
      </Card>

      {canPlan && <ScheduleReviewCard orgId={orgId} projectId={project.id} />}

      {tabAccess("mealPlan", role) && <ScheduleValidationCard orgId={orgId} project={project} />}

      {canPlan && <AutoPlanCard orgId={orgId} projectId={project.id} />}

      <TeamCard orgId={orgId} projectId={project.id} team={team.data} />

      {selectedNode && (
        <ActivityPanel
          key={selectedNode.id}
          orgId={orgId}
          project={project}
          activity={selectedNode}
          parent={selectedNode.parent_id ? byId.get(selectedNode.parent_id) : undefined}
          nodes={byId}
          period={periodFor(selectedNode)}
          occurrences={repeatedOf(selectedNode)}
          state={stateFor(selectedNode)}
          canPlan={canPlan}
          team={team.data}
          meId={me.id}
          onUnplan={() => save.mutate({ id: selectedNode.id, period: null })}
          onSetDates={(periods) => {
            const sorted = [...periods].sort((a, b) => a[0].localeCompare(b[0]));
            save.mutate({
              id: selectedNode.id,
              period: [monthIndex(sorted[0]![0]), monthIndex(sorted.at(-1)![1])],
              dates: sorted[0],
              periods: sorted,
            });
          }}
          onClose={closePanel}
        />
      )}
    </>
  );
}

const STATUSES: TaskStatus[] = ["todo", "in_progress", "done"];

/** Responsable et avancement d'une activité. Le responsable tient lui-même l'avancement. */
export function TaskSection({
  orgId,
  projectId,
  activity,
  team,
  canPlan,
  meId,
}: {
  orgId: string;
  projectId: string;
  activity: LogframeNode;
  team: Team | undefined;
  canPlan: boolean;
  meId: string;
}) {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const refresh = () =>
    queryClient.invalidateQueries({ queryKey: logframeQuery(orgId, projectId).queryKey });
  // Avancement choisi sans réseau : un seul en attente par activité, le dernier compte.
  const waiting = usePendingActions(projectId).find(
    ({ payload }) => payload.kind === "progress" && payload.activityId === activity.id,
  );
  const sendProgress = (status: TaskStatus, hours: number | null = null) =>
    sendOrQueue({
      client_uuid: waiting?.client_uuid,
      orgId,
      projectId,
      label: `${activity.code} ${activity.title}`.trim(),
      payload: { kind: "progress", activityId: activity.id, status, hours },
    });
  const assign = useMutation({
    mutationFn: (responsible: string | null) =>
      projectsApi.updateNode(orgId, projectId, activity.id, { responsible_id: responsible }),
    onSuccess: refresh,
  });
  const progress = useMutation({
    networkMode: "always",
    mutationFn: (status: TaskStatus) => sendProgress(status),
    onSuccess: refresh,
  });
  const hours = useMutation({
    networkMode: "always",
    mutationFn: (value: number | null) => sendProgress("done", value),
    onSuccess: refresh,
  });
  const members = (team?.members ?? []).filter((m) => !team?.defined || m.in_team);
  const responsible = team?.members.find((m) => m.user_id === activity.responsible_id);
  const canTrack = canPlan || activity.responsible_id === meId;
  const status =
    waiting?.payload.kind === "progress" ? waiting.payload.status : (activity.status ?? "todo");
  return (
    <section className="space-y-3 rounded-lg border border-slate-200 p-3">
      <h3 className="text-sm font-semibold">{t("schedule.task")}</h3>
      <div className="grid gap-3 sm:grid-cols-2">
        <label className="block text-sm">
          <span className="mb-1 block text-xs font-medium text-slate-600">
            {t("schedule.responsible")}
          </span>
          {canPlan ? (
            <select
              className="w-full rounded-md border border-slate-300 bg-white px-2 py-1.5 text-sm"
              value={activity.responsible_id ?? ""}
              disabled={assign.isPending}
              onChange={(e) => assign.mutate(e.target.value || null)}
            >
              <option value="">{t("schedule.noResponsible")}</option>
              {members.map((m) => (
                <option key={m.user_id} value={m.user_id}>
                  {m.full_name}
                </option>
              ))}
            </select>
          ) : (
            <span className="block py-1.5">
              {responsible?.full_name ?? t("schedule.noResponsible")}
            </span>
          )}
        </label>
        <label className="block text-sm">
          <span className="mb-1 block text-xs font-medium text-slate-600">
            {t("schedule.statusLabel")}
          </span>
          {canTrack ? (
            <select
              className="w-full rounded-md border border-slate-300 bg-white px-2 py-1.5 text-sm"
              value={status}
              disabled={progress.isPending}
              onChange={(e) => progress.mutate(e.target.value as TaskStatus)}
            >
              {STATUSES.map((value) => (
                <option key={value} value={value}>
                  {t(`schedule.status.${value}`)}
                </option>
              ))}
            </select>
          ) : (
            <span className="block py-1.5">{t(`schedule.status.${status}`)}</span>
          )}
        </label>
      </div>
      {status === "done" && activity.actual_end && (
        <p className="text-xs text-slate-500">
          {t("schedule.doneOn", { date: activity.actual_end })}
        </p>
      )}
      {status === "in_progress" && activity.actual_start && (
        <p className="text-xs text-slate-500">
          {t("schedule.startedOn", { date: activity.actual_start })}
        </p>
      )}
      {status === "done" && (
        <HoursField
          value={activity.hours_spent}
          canEdit={canTrack}
          pending={hours.isPending}
          onSave={(value) => hours.mutate(value)}
        />
      )}
      <WaitingNote action={waiting} />
      <p className="text-xs text-slate-500">{t("schedule.taskHelp")}</p>
      <ErrorText error={assign.error ?? progress.error ?? hours.error} />
    </section>
  );
}

/** Équipe du projet : les membres qui y travaillent reçoivent ses rappels. */
function TeamCard({
  orgId,
  projectId,
  team,
}: {
  orgId: string;
  projectId: string;
  team: Team | undefined;
}) {
  const { t } = useTranslation();
  const { role } = useCurrentOrg();
  const queryClient = useQueryClient();
  const canEdit = permissions.manageProjects(role);
  const [editing, setEditing] = useState<string[] | null>(null);
  const save = useMutation({
    mutationFn: ({ ids, auto }: { ids: string[]; auto?: boolean }) =>
      projectsApi.setTeam(orgId, projectId, ids, auto),
    onSuccess: (data) => {
      queryClient.setQueryData(teamQuery(orgId, projectId).queryKey, data);
      setEditing(null);
    },
  });
  if (!team) return null;
  const inTeam = team.members.filter((m) => !team.defined || m.in_team);
  const teamIds = team.defined ? inTeam.map((m) => m.user_id) : [];
  return (
    <Card title={t("schedule.team.title")}>
      <p className="mb-3 text-sm text-slate-600">
        {team.defined ? t("schedule.team.intro") : t("schedule.team.everyone")}
      </p>
      {editing ? (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            save.mutate({ ids: editing });
          }}
          className="space-y-3"
        >
          <ul className="grid gap-1.5 sm:grid-cols-2">
            {team.members.map((m) => (
              <li key={m.user_id}>
                <label className="flex items-center gap-2 text-sm">
                  <input
                    type="checkbox"
                    checked={editing.includes(m.user_id)}
                    onChange={(e) =>
                      setEditing((ids) =>
                        e.target.checked
                          ? [...(ids ?? []), m.user_id]
                          : (ids ?? []).filter((id) => id !== m.user_id),
                      )
                    }
                  />
                  {m.full_name}
                  <span className="text-xs text-slate-500">{t(`roles.${m.role}`)}</span>
                </label>
              </li>
            ))}
          </ul>
          <div className="flex flex-wrap gap-2">
            <Button type="submit" disabled={save.isPending}>
              {t("common.save")}
            </Button>
            <Button type="button" variant="ghost" onClick={() => setEditing(null)}>
              {t("common.cancel")}
            </Button>
          </div>
          <ErrorText error={save.error} />
        </form>
      ) : (
        <>
          <ul className="flex flex-wrap gap-2">
            {inTeam.map((m) => (
              <li
                key={m.user_id}
                className="inline-flex items-center gap-2 rounded-full bg-slate-100 py-1 pr-3 pl-1 text-sm"
              >
                <span className="inline-flex h-6 w-6 items-center justify-center rounded-full bg-white text-[10px] font-semibold text-slate-700">
                  {initials(m.full_name)}
                </span>
                {m.full_name}
              </li>
            ))}
          </ul>
          {canEdit && (
            <Button variant="ghost" className="mt-3" onClick={() => setEditing(teamIds)}>
              {t("schedule.team.edit")}
            </Button>
          )}
          <label className="mt-4 flex items-start gap-3 rounded-lg border border-slate-200/80 bg-slate-50/60 p-3 text-sm">
            <input
              type="checkbox"
              className="mt-0.5"
              checked={team.auto_assign}
              disabled={!canEdit || save.isPending}
              onChange={(e) => save.mutate({ ids: teamIds, auto: e.target.checked })}
            />
            <span>
              <span className="block font-medium text-slate-900">
                {t("schedule.team.autoAssign")}
              </span>
              <span className="mt-0.5 block text-xs text-slate-600">
                {t("schedule.team.autoAssignHint")}
              </span>
            </span>
          </label>
          <ErrorText error={save.error} />
        </>
      )}
    </Card>
  );
}

/** Dates prévues saisies à la main : la barre du chronogramme suit. */
function DatesForm({
  activity,
  onSave,
}: {
  activity: LogframeNode;
  onSave: (periods: Dates[]) => void;
}) {
  const { t } = useTranslation();
  // Une ligne par période ; plusieurs lignes pour une activité répétée.
  const initial = useMemo<Dates[]>(
    () =>
      (activity.periods ?? []).length > 1
        ? (activity.periods ?? []).map((p) => [p.start, p.end])
        : [[activity.planned_start ?? "", activity.planned_end ?? ""]],
    [activity],
  );
  const [rows, setRows] = useState<Dates[]>(initial);
  const unchanged = JSON.stringify(rows) === JSON.stringify(initial);
  const sorted = [...rows].sort((a, b) => a[0].localeCompare(b[0]));
  const overlap = sorted.some((row, i) => i > 0 && row[0] && row[0] <= sorted[i - 1]![1]);
  const setRow = (index: number, value: Dates) =>
    setRows((all) => all.map((row, i) => (i === index ? value : row)));
  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (!overlap) onSave(rows);
  };
  return (
    <form onSubmit={submit} className="space-y-2">
      {rows.length > 1 && (
        <p className="text-xs text-slate-600">
          {t("schedule.repeatedHint", { count: rows.length })}
        </p>
      )}
      {rows.map(([start, end], index) => (
        <div key={index} className="flex flex-wrap items-end gap-2">
          <label className="text-xs text-slate-600">
            {rows.length > 1
              ? t("schedule.occurrenceStart", { number: index + 1 })
              : t("schedule.plannedStart")}
            <input
              type="date"
              required
              className="mt-1 block rounded-md border border-slate-300 px-2 py-1.5 text-sm"
              value={start}
              max={end || undefined}
              onChange={(e) => setRow(index, [e.target.value, end])}
            />
          </label>
          <label className="text-xs text-slate-600">
            {rows.length > 1
              ? t("schedule.occurrenceEnd", { number: index + 1 })
              : t("schedule.plannedEnd")}
            <input
              type="date"
              required
              className="mt-1 block rounded-md border border-slate-300 px-2 py-1.5 text-sm"
              value={end}
              min={start || undefined}
              onChange={(e) => setRow(index, [start, e.target.value])}
            />
          </label>
          {rows.length > 1 && (
            <button
              type="button"
              className="pb-2 text-xs text-slate-500 underline"
              onClick={() => setRows((all) => all.filter((_, i) => i !== index))}
            >
              {t("schedule.removeOccurrence")}
            </button>
          )}
        </div>
      ))}
      {overlap && <p className="text-xs text-red-700">{t("schedule.occurrencesOverlap")}</p>}
      <div className="flex flex-wrap gap-2">
        <Button
          type="button"
          variant="ghost"
          onClick={() => setRows((all) => [...all, ["", ""]])}
          disabled={rows.length >= 60}
        >
          {t("schedule.addOccurrence")}
        </Button>
        <Button type="submit" variant="ghost" disabled={unchanged || overlap}>
          {t("schedule.saveDates")}
        </Button>
      </div>
    </form>
  );
}

/** Historique des changements de dates : ce qui était prévu, ce qui l'est maintenant, pourquoi. */
function ScheduleHistory({
  orgId,
  projectId,
  activity,
}: {
  orgId: string;
  projectId: string;
  activity: LogframeNode;
}) {
  const { t, i18n } = useTranslation();
  const changes = useQuery({
    queryKey: [
      ...logframeQuery(orgId, projectId).queryKey,
      "schedule-history",
      activity.id,
      activity.planned_start,
      activity.planned_end,
    ],
    queryFn: () => projectsApi.scheduleHistory(orgId, projectId, activity.id),
  }).data;
  if (!changes?.length) return null;
  const day = (value: string) =>
    new Date(`${value}T12:00:00`).toLocaleDateString(i18n.language, {
      day: "numeric",
      month: "short",
      year: "numeric",
    });
  const periods = (list: { start: string; end: string }[]) =>
    list.length ? list.map((p) => `${day(p.start)} – ${day(p.end)}`).join(" ; ") : "—";
  const when = new Intl.DateTimeFormat(i18n.language, { dateStyle: "medium" });
  return (
    <details className="rounded-lg border border-slate-200 p-3 text-sm">
      <summary className="cursor-pointer font-semibold">
        {t("schedule.history.title", { count: changes.length })}
      </summary>
      <ol className="mt-2 space-y-2">
        {changes.map((change) => (
          <li key={change.id} className="border-l-2 border-slate-200 pl-3">
            <p className="text-xs text-slate-500">
              {when.format(new Date(change.created_at))} ·{" "}
              {t(`schedule.history.source.${change.source}`)}
              {change.changed_by_name ? ` · ${change.changed_by_name}` : ""}
            </p>
            <p className="text-slate-500 line-through">{periods(change.previous)}</p>
            <p className="font-medium text-slate-900">{periods(change.new)}</p>
            {change.reasons.length > 0 && (
              <p className="text-xs text-slate-500">
                {change.reasons.map((r) => t(`schedule.review.issues.${r}`)).join(", ")}
              </p>
            )}
          </li>
        ))}
      </ol>
    </details>
  );
}

// --- Fiche d'une activité : TdR si elle est planifiée, indicateurs si elle est exécutée -----

function ActivityPanel({
  orgId,
  project,
  activity,
  parent,
  nodes,
  period,
  occurrences,
  state,
  canPlan,
  team,
  meId,
  onUnplan,
  onSetDates,
  onClose,
}: {
  orgId: string;
  project: Project;
  activity: LogframeNode;
  parent: LogframeNode | undefined;
  nodes: Map<string, LogframeNode>;
  period: Period | null;
  occurrences: Period[];
  state: ActivityState;
  canPlan: boolean;
  team: Team | undefined;
  meId: string;
  onUnplan: () => void;
  onSetDates: (periods: Dates[]) => void;
  onClose: () => void;
}) {
  const { t, i18n } = useTranslation();
  // Exécutions de cette activité seulement, les plus récentes d'abord.
  const executions =
    useQuery(executionsQuery(orgId, project.id, { activity_id: activity.id })).data?.items ?? [];
  const navigate = useNavigate();
  const formatMonth = useMonthFormat();
  const close = useRef<HTMLButtonElement>(null);
  const executed = state === "executed" || state === "in_progress";

  useEffect(() => {
    close.current?.focus();
    const onKey = (event: globalThis.KeyboardEvent) => {
      if (event.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  return (
    <div
      className="fixed inset-0 z-40 flex justify-end"
      role="dialog"
      aria-modal="true"
      aria-labelledby="activity-title"
    >
      <button
        type="button"
        aria-label={t("schedule.close")}
        className="absolute inset-0 bg-slate-900/20"
        onClick={onClose}
        tabIndex={-1}
      />
      <aside className="relative flex h-full w-full max-w-lg flex-col overflow-y-auto bg-white shadow-xl">
        <div className="flex items-start gap-3 border-b border-slate-200 p-4">
          <div className="min-w-0 flex-1">
            <p className="font-mono text-xs text-slate-500">{activity.code}</p>
            <h2 id="activity-title" className="text-base font-semibold">
              {activity.title}
            </h2>
            {parent && (
              <p className="mt-0.5 text-xs text-slate-500">
                {parent.code} {parent.title}
              </p>
            )}
          </div>
          <button
            ref={close}
            type="button"
            onClick={onClose}
            aria-label={t("schedule.close")}
            className="rounded-md px-2 py-1 text-slate-500 hover:bg-slate-100 hover:text-slate-900"
          >
            ✕
          </button>
        </div>

        <div className="space-y-5 p-4">
          <div className="flex flex-wrap items-center gap-3">
            <StateBadge state={state} />
            <span className="text-sm text-slate-700">
              {occurrences.length
                ? t("schedule.occurrencesList", {
                    count: occurrences.length,
                    list: occurrences.map((o) => formatMonth.period(o)).join(", "),
                  })
                : period
                  ? formatMonth.period(period)
                  : t("schedule.noPeriod")}
            </span>
            {canPlan && period && !executed && (
              <button className="text-xs text-slate-500 underline" onClick={onUnplan}>
                {t("schedule.unplan")}
              </button>
            )}
          </div>
          {canPlan && !executed && <DatesForm activity={activity} onSave={onSetDates} />}
          <ScheduleHistory orgId={orgId} projectId={project.id} activity={activity} />
          <TaskSection
            orgId={orgId}
            projectId={project.id}
            activity={activity}
            team={team}
            canPlan={canPlan}
            meId={meId}
          />
          <ActivityRecordings orgId={orgId} projectId={project.id} activity={activity} />
          <div className="rounded-lg border border-slate-200 p-3">
            <CommentThread
              orgId={orgId}
              projectId={project.id}
              target={{ activity_id: activity.id }}
            />
          </div>

          {executed ? (
            <>
              <IndicatorsSection
                orgId={orgId}
                projectId={project.id}
                activity={activity}
                nodes={nodes}
              />
              <section>
                <h3 className="mb-2 text-sm font-semibold">{t("schedule.executionsTitle")}</h3>
                <ul className="divide-y divide-slate-100 text-sm">
                  {executions.map((execution) => (
                    <li
                      key={execution.id}
                      className="flex flex-wrap items-center gap-x-3 gap-y-1 py-2"
                    >
                      <span className="min-w-0 flex-1">
                        {execution.title || activity.title}
                        <span className="block text-xs text-slate-500">
                          {new Intl.DateTimeFormat(i18n.language, { dateStyle: "medium" }).format(
                            new Date(execution.start_date),
                          )}{" "}
                          · {t("schedule.participants", { count: execution.participants_total })}
                        </span>
                      </span>
                      <Button
                        variant="ghost"
                        onClick={() =>
                          navigate({
                            to: ".",
                            search: { tab: "execution", execution: execution.id },
                          })
                        }
                      >
                        {t("schedule.open")}
                      </Button>
                    </li>
                  ))}
                </ul>
              </section>
              <TorSection
                orgId={orgId}
                projectId={project.id}
                activity={activity}
                canPlan={false}
              />
            </>
          ) : (
            <>
              <TorSection
                orgId={orgId}
                projectId={project.id}
                activity={activity}
                canPlan={canPlan}
              />
              <Button
                variant="ghost"
                onClick={() =>
                  navigate({ to: ".", search: { tab: "execution", activity: activity.id } })
                }
              >
                {t("schedule.recordExecution")}
              </Button>
            </>
          )}
        </div>
      </aside>
    </div>
  );
}

function TorSection({
  orgId,
  projectId,
  activity,
  canPlan,
}: {
  orgId: string;
  projectId: string;
  activity: LogframeNode;
  canPlan: boolean;
}) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const tors = useQuery(torsQuery(orgId, projectId));
  const [instructions, setInstructions] = useState("");
  const open = (torId: string) => navigate({ to: ".", search: { tab: "tor", tor: torId } });

  const job = useJob(orgId, async (result) => {
    await queryClient.invalidateQueries({ queryKey: torsQuery(orgId, projectId).queryKey });
    await open(String(result.result.tor_id));
  });
  const generate = useMutation({
    mutationFn: () => torApi.generate(orgId, projectId, activity.id, instructions),
    onSuccess: job.start,
  });
  const create = useMutation({
    mutationFn: () => torApi.create(orgId, projectId, activity.id),
    onSuccess: (tor) => open(tor.id),
  });
  const tor = tors.data?.find((item) => item.activity_id === activity.id);
  const busy = generate.isPending || job.running;

  if (!tor && !canPlan) return null;
  return (
    <section>
      <h3 className="mb-2 text-sm font-semibold">{t("schedule.torTitle")}</h3>
      {tors.isPending ? (
        <p className="text-sm text-slate-500">{t("common.loading")}</p>
      ) : tor ? (
        <div className="flex flex-wrap items-center gap-3">
          <TorBadge status={tor.status} />
          <span className="text-xs text-slate-500">v{tor.version}</span>
          <Button onClick={() => open(tor.id)}>{t("schedule.torOpen")}</Button>
        </div>
      ) : (
        <div className="space-y-2">
          <p className="text-sm text-slate-600">{t("schedule.torNone")}</p>
          <label className="block text-xs font-medium text-slate-700">
            {t("tor.instructions")}
            <textarea
              className="mt-1 w-full rounded-md border border-slate-300 px-2 py-1.5 text-sm font-normal"
              rows={2}
              placeholder={t("tor.instructionsPlaceholder")}
              value={instructions}
              onChange={(e) => setInstructions(e.target.value)}
            />
          </label>
          <div className="flex flex-wrap gap-2">
            <Button onClick={() => generate.mutate()} disabled={busy}>
              ✨ {t("schedule.torGenerate")}
            </Button>
            <Button
              variant="ghost"
              onClick={() => create.mutate()}
              disabled={busy || create.isPending}
            >
              {t("schedule.torBlank")}
            </Button>
          </div>
          {busy && <JobProgress label={t("schedule.torRunning")} job={job.job} />}
        </div>
      )}
      <ErrorText error={generate.error ?? job.error ?? create.error} />
    </section>
  );
}

function IndicatorsSection({
  orgId,
  projectId,
  activity,
  nodes,
}: {
  orgId: string;
  projectId: string;
  activity: LogframeNode;
  nodes: Map<string, LogframeNode>;
}) {
  const { t, i18n } = useTranslation();
  const navigate = useNavigate();
  const indicators = useQuery(indicatorsQuery(orgId, projectId));
  const related = relatedIndicators(activity, nodes, indicators.data ?? []);
  return (
    <section>
      <h3 className="text-sm font-semibold">{t("schedule.indicatorsTitle")}</h3>
      <p className="mb-2 text-xs text-slate-500">{t("schedule.indicatorsHint")}</p>
      {indicators.isPending ? (
        <p className="text-sm text-slate-500">{t("common.loading")}</p>
      ) : related.length ? (
        <ul className="space-y-3">
          {related.map((indicator) => {
            const rate = indicator.achievement_rate;
            const node = nodes.get(indicator.node_id);
            return (
              <li key={indicator.id} className="text-sm">
                <p>
                  <span className="mr-1.5 font-mono text-xs text-slate-500">{indicator.code}</span>
                  {indicator.name}
                </p>
                <p className="text-xs text-slate-500">
                  {node && node.id !== activity.id ? `${node.code} · ` : ""}
                  {t("schedule.achieved", {
                    achieved: formatNumber(indicator.achieved, i18n.language),
                    target:
                      `${formatNumber(indicator.target, i18n.language)} ${indicator.unit}`.trim(),
                  })}
                  {rate !== null && ` · ${formatRate(rate, i18n.language)}`}
                </p>
                {rate !== null && (
                  <div className="mt-1 h-1.5 rounded-full bg-slate-100">
                    <div
                      className={`h-1.5 rounded-full ${rate >= 1 ? "bg-emerald-600" : "bg-brand-600"}`}
                      style={{ width: `${Math.min(100, Math.round(rate * 100))}%` }}
                    />
                  </div>
                )}
              </li>
            );
          })}
        </ul>
      ) : (
        <p className="text-sm text-slate-500">{t("schedule.noIndicator")}</p>
      )}
      <Button
        variant="ghost"
        className="mt-2"
        onClick={() => navigate({ to: ".", search: { tab: "indicators" } })}
      >
        {t("schedule.seeIndicators")}
      </Button>
    </section>
  );
}
