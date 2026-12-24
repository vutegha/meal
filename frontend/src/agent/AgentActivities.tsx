import { useQuery } from "@tanstack/react-query";
import { Link, useBlocker, useSearch } from "@tanstack/react-router";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { Icon } from "@/components/icons";
import { Badge, Button, Card, ErrorText, Field } from "@/components/ui";
import { useCurrentOrg } from "@/features/orgs/useCurrentOrg";
import { ActivityRecordings } from "@/features/projects/ActivityRecordings";
import { CommentThread } from "@/features/projects/CommentThread";
import { TaskSection } from "@/features/projects/ScheduleTab";
import { matchesActivity } from "@/lib/activitySearch";
import type { LogframeNode, Project } from "@/lib/api";
import { flattenTree, formatDate } from "@/lib/format";
import { permissions } from "@/lib/permissions";
import { executionsQuery, logframeQuery, teamQuery } from "@/lib/queries";

import { isActivity } from "./prepare";

const PROJECT = "/orgs/$orgId/projects/$projectId" as const;

/** Occurrences d'une activité répétée, sinon sa période. */
const periodsOf = (node: LogframeNode) =>
  node.periods?.length
    ? node.periods
    : node.planned_start && node.planned_end
      ? [{ start: node.planned_start, end: node.planned_end }]
      : [];

/** Activités du projet en simple liste : les siennes d'abord, puis une fiche par activité. */
export function AgentActivities({ orgId, project }: { orgId: string; project: Project }) {
  const { t, i18n } = useTranslation();
  const { me } = useCurrentOrg();
  const { activity: openId } = useSearch({ from: PROJECT });
  const logframe = useQuery(logframeQuery(orgId, project.id));
  const [query, setQuery] = useState("");
  const [everyone, setEveryone] = useState(false);
  const all = flattenTree(logframe.data ?? []).filter(isActivity);
  const mine = all.filter((a) => a.responsible_id === me.id);
  // Sans activité à son nom, la personne voit tout de suite celles du projet.
  const showAll = everyone || mine.length === 0;
  const start = (a: LogframeNode) => periodsOf(a)[0]?.start ?? "9999";
  const shown = (showAll ? all : mine)
    .filter((a) => matchesActivity(a, query))
    .sort((a, b) => start(a).localeCompare(start(b)));
  const opened = openId ? all.find((a) => a.id === openId) : undefined;

  if (opened) return <ActivitySheet orgId={orgId} project={project} activity={opened} />;
  return (
    <>
      <ErrorText error={logframe.error} />
      {logframe.isPending && <p className="text-sm text-slate-500">{t("common.loading")}</p>}
      {mine.length > 0 && (
        <div role="group" aria-label={t("tasks.filter")} className="flex gap-2">
          <Button
            size="sm"
            variant={showAll ? "outline" : "primary"}
            aria-pressed={!showAll}
            onClick={() => setEveryone(false)}
          >
            {t("agent.activities.mine")} ({mine.length})
          </Button>
          <Button
            size="sm"
            variant={showAll ? "primary" : "outline"}
            aria-pressed={showAll}
            onClick={() => setEveryone(true)}
          >
            {t("agent.activities.all")} ({all.length})
          </Button>
        </div>
      )}
      {all.length > 5 && (
        <Field
          label={t("common.search")}
          type="search"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
        />
      )}
      {logframe.data && shown.length === 0 && (
        <Card>
          <p className="text-sm text-slate-600">{t("agent.activities.empty")}</p>
        </Card>
      )}
      {shown.length > 0 && (
        <ul className="divide-y divide-slate-100 rounded-xl border border-slate-200/80 bg-white">
          {shown.map((a) => (
            <li key={a.id}>
              <Link
                to={PROJECT}
                params={{ orgId, projectId: project.id }}
                search={{ tab: "schedule", activity: a.id }}
                className="flex items-center gap-3 px-4 py-3 active:bg-slate-50"
              >
                <span className="min-w-0 flex-1">
                  <span className="block text-sm font-medium text-slate-900">{a.title}</span>
                  <span className="mt-0.5 block text-xs text-slate-500">
                    <span className="font-mono">{a.code}</span>
                    {periodsOf(a)[0] &&
                      ` · ${formatDate(periodsOf(a)[0].start, i18n.language)} – ${formatDate(periodsOf(a)[0].end, i18n.language)}`}
                  </span>
                </span>
                <Badge className="shrink-0 whitespace-nowrap">
                  {t(`schedule.status.${a.status ?? "todo"}`)}
                </Badge>
                <Icon name="chevronRight" className="size-4 shrink-0 text-slate-400" />
              </Link>
            </li>
          ))}
        </ul>
      )}
    </>
  );
}

function ActivitySheet({
  orgId,
  project,
  activity,
}: {
  orgId: string;
  project: Project;
  activity: LogframeNode;
}) {
  const { t, i18n } = useTranslation();
  const { me, role } = useCurrentOrg();
  const team = useQuery(teamQuery(orgId, project.id));
  const executions = useQuery(executionsQuery(orgId, project.id, { activity_id: activity.id }));
  const params = { orgId, projectId: project.id };
  // Un doigt sur le menu du bas ne doit pas faire perdre une heure de réunion.
  const [unsaved, setUnsaved] = useState(false);
  useBlocker({
    shouldBlockFn: () => unsaved && !window.confirm(t("recordings.recorder.leave")),
    enableBeforeUnload: false,
  });
  return (
    <>
      <Card>
        <p className="font-mono text-xs text-slate-500">{activity.code}</p>
        <h2 className="font-display font-semibold text-slate-900">{activity.title}</h2>
        {periodsOf(activity).map((p) => (
          <p key={p.start} className="mt-1 flex items-center gap-1.5 text-sm text-slate-600">
            <Icon name="calendar" className="size-4 text-slate-400" />
            {formatDate(p.start, i18n.language)} – {formatDate(p.end, i18n.language)}
          </p>
        ))}
        {activity.description && (
          <p className="mt-3 text-sm whitespace-pre-line text-slate-700">{activity.description}</p>
        )}
        {permissions.recordValues(role) && (
          <Link
            to={PROJECT}
            params={params}
            search={{ tab: "execution", activity: activity.id }}
            className="mt-4 inline-flex min-h-11 w-full items-center justify-center gap-2 rounded-lg bg-brand-700 px-4 text-sm font-medium text-white"
          >
            <Icon name="play" />
            {t("schedule.recordExecution")}
          </Link>
        )}
      </Card>
      <ActivityRecordings
        orgId={orgId}
        projectId={project.id}
        activity={activity}
        onUnsaved={setUnsaved}
      />
      <TaskSection
        orgId={orgId}
        projectId={project.id}
        activity={activity}
        team={team.data}
        canPlan={false}
        meId={me.id}
      />
      {!!executions.data?.items.length && (
        <Card title={t("schedule.executionsTitle")}>
          <ul className="-my-2 divide-y divide-slate-100">
            {executions.data.items.map((e) => (
              <li key={e.id}>
                <Link
                  to={PROJECT}
                  params={params}
                  search={{ tab: "execution", execution: e.id }}
                  className="flex min-h-12 items-center gap-3 py-2 text-sm"
                >
                  <span className="min-w-0 flex-1">
                    {e.title || activity.title}
                    <span className="block text-xs text-slate-500">
                      {formatDate(e.start_date, i18n.language)} ·{" "}
                      {t("schedule.participants", { count: e.participants_total })}
                    </span>
                  </span>
                  <Icon name="chevronRight" className="size-4 text-slate-400" />
                </Link>
              </li>
            ))}
          </ul>
        </Card>
      )}
      <Card>
        <CommentThread orgId={orgId} projectId={project.id} target={{ activity_id: activity.id }} />
      </Card>
    </>
  );
}
