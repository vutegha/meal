import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { Icon, type IconName } from "@/components/icons";
import { Button, Card, ErrorText, PageHeader } from "@/components/ui";
import { PROJECT_TABS, type ProjectTab } from "@/features/projects/tabs";
import { WaitingNote } from "@/features/projects/WaitingNote";
import { type DayItem, myDayApi, type TaskStatus } from "@/lib/api";
import { documentNames } from "@/lib/documentNames";
import { pageAccess } from "@/lib/access";
import { canWriteTasks } from "@/lib/mentions";
import { useOpenProject } from "@/lib/openProject";
import { type PendingAction, sendOrQueue, usePendingActions } from "@/lib/outbox";
import { myDayQuery, myTasksQuery } from "@/lib/queries";
import { cn } from "@/lib/utils";

import { GiveMyselfTask, MyTasksCard } from "./MyTasks";
import { OpenProjectNotice } from "./OpenProjectNotice";
import { useCurrentOrg } from "./useCurrentOrg";

const GROUPS = ["overdue", "today", "soon"] as const;

/** Couleur de chaque groupe : pastille du compteur et icône des lignes. */
const GROUP_STYLE: Record<(typeof GROUPS)[number], { dot: string; icon: string }> = {
  overdue: { dot: "bg-red-500", icon: "bg-red-50 text-red-600 ring-red-100" },
  today: { dot: "bg-mango-500", icon: "bg-mango-50 text-mango-600 ring-mango-100" },
  soon: { dot: "bg-brand-500", icon: "bg-brand-50 text-brand-700 ring-brand-100" },
};

const KIND_ICON: Record<DayItem["kind"], IconName> = {
  activity_start: "play",
  activity_finish: "check",
  activity_overdue: "alert",
  assign_responsible: "users",
  indicator_value: "chart",
  feedback_answer: "inbox",
  review_tor: "clipboard",
  review_report: "clipboard",
  review_periodic: "clipboard",
  periodic_report: "calendar",
  activity_documents: "clipboard",
};

/** Action rapide proposée sur la ligne, en plus du lien vers l'onglet du projet. */
const QUICK: Partial<Record<DayItem["kind"], TaskStatus>> = {
  activity_start: "in_progress",
  activity_finish: "done",
  activity_overdue: "done",
};

/** « Ma journée » : ce que Trasséo propose à la personne de faire, le plus pressant d'abord. */
export function MyDayPage() {
  const { t, i18n } = useTranslation();
  const { orgId, me, role } = useCurrentOrg();
  const queryClient = useQueryClient();
  const day = useQuery(myDayQuery(orgId));
  const myTasks = useQuery(myTasksQuery(orgId));
  const [adding, setAdding] = useState(false);
  const refresh = () => queryClient.invalidateQueries({ queryKey: myDayQuery(orgId).queryKey });
  const snooze = useMutation({
    mutationFn: (key: string) => myDayApi.snooze(orgId, key),
    onSuccess: refresh,
  });
  const progress = useMutation({
    networkMode: "always",
    mutationFn: (item: DayItem) =>
      sendOrQueue({
        orgId,
        projectId: item.project_id,
        label: item.label,
        payload: {
          kind: "progress",
          activityId: item.entity_id!,
          status: QUICK[item.kind]!,
          hours: null,
        },
      }),
    onSuccess: refresh,
  });
  const waiting = usePendingActions();
  // Projet ouvert : seulement ce qui le concerne.
  const open = useOpenProject(orgId);
  const items = (day.data?.items ?? []).filter((i) => !open || i.project_id === open.id);
  const openTasks = (myTasks.data ?? []).filter((x) => !open || x.project_id === open.id);
  const longDate = day.data
    ? new Date(`${day.data.today}T12:00:00`).toLocaleDateString(i18n.language, {
        weekday: "long",
        day: "numeric",
        month: "long",
      })
    : "";

  return (
    <>
      <PageHeader
        eyebrow={longDate}
        title={t("myDay.title", { name: me.full_name.split(" ")[0] })}
        description={
          day.data && items.length > 0
            ? t("myDay.intro", { count: items.length })
            : t("myDay.introEmpty")
        }
        actions={
          <>
            {canWriteTasks(role) && !adding && (
              <Button variant="outline" onClick={() => setAdding(true)}>
                <Icon name="plus" />
                {t("myDay.tasks.giveMyself")}
              </Button>
            )}
            {pageAccess("fieldHome", role) && (
              <Link
                to="/orgs/$orgId/saisies"
                params={{ orgId }}
                className="inline-flex h-9 items-center gap-1.5 rounded-lg bg-brand-700 px-3.5 text-sm font-medium text-white shadow-sm hover:bg-brand-800"
              >
                <Icon name="clipboard" />
                {t("myDay.toFieldHome")}
              </Link>
            )}
          </>
        }
      />
      {day.data && items.length > 0 && (
        <div className="grid grid-cols-3 gap-3">
          {GROUPS.map((group) => {
            const count = items.filter((i) => i.urgency === group).length;
            return (
              <div
                key={group}
                className="rounded-xl border border-slate-200/80 bg-white px-4 py-3 shadow-[0_1px_2px_rgba(23,36,42,0.04)]"
              >
                <p className="flex items-center gap-1.5 text-xs font-medium text-slate-500">
                  <span className={cn("size-2 rounded-full", GROUP_STYLE[group].dot)} />
                  {t(`myDay.summary.${group}`)}
                </p>
                <p className="mt-1 font-display text-2xl font-bold text-slate-900">{count}</p>
              </div>
            );
          })}
        </div>
      )}

      {open && <OpenProjectNotice orgId={orgId} project={open} />}
      {adding && (
        <GiveMyselfTask orgId={orgId} projectId={open?.id} onClose={() => setAdding(false)} />
      )}
      <ErrorText error={day.error ?? snooze.error ?? progress.error} />
      {day.isPending && <p className="text-sm text-slate-500">{t("common.loading")}</p>}
      {day.data && items.length === 0 && myTasks.data && openTasks.length === 0 && (
        <Card>
          <div className="flex flex-col items-center gap-3 py-8 text-center">
            <span className="inline-flex size-12 items-center justify-center rounded-full bg-brand-50 text-brand-700 ring-1 ring-brand-100">
              <Icon name="check" className="size-6" />
            </span>
            <p className="max-w-md text-sm text-slate-600">{t("myDay.empty")}</p>
          </div>
        </Card>
      )}
      {GROUPS.map((group) => {
        const list = items.filter((i) => i.urgency === group);
        if (list.length === 0) return null;
        return (
          <Card key={group} title={t(`myDay.groups.${group}`, { count: list.length })}>
            <ul className="-my-1 divide-y divide-slate-100">
              {list.map((item) => (
                <DayRow
                  tone={GROUP_STYLE[group].icon}
                  key={item.key}
                  orgId={orgId}
                  item={item}
                  busy={snooze.isPending || progress.isPending}
                  onSnooze={() => snooze.mutate(item.key)}
                  onQuick={QUICK[item.kind] ? () => progress.mutate(item) : undefined}
                  waiting={waiting.find(
                    ({ payload }) =>
                      payload.kind === "progress" && payload.activityId === item.entity_id,
                  )}
                />
              ))}
            </ul>
          </Card>
        );
      })}
      <MyTasksCard orgId={orgId} projectId={open?.id} />
      {day.data && day.data.snoozed > 0 && (
        <p className="text-xs text-slate-500">
          {t("myDay.snoozedCount", { count: day.data.snoozed })}
        </p>
      )}
    </>
  );
}

function DayRow({
  tone,
  orgId,
  item,
  busy,
  onSnooze,
  onQuick,
  waiting,
}: {
  tone: string;
  orgId: string;
  item: DayItem;
  busy: boolean;
  onSnooze: () => void;
  onQuick?: () => void;
  waiting?: PendingAction;
}) {
  const { t, i18n } = useTranslation();
  const tab = PROJECT_TABS.includes(item.tab as ProjectTab) ? (item.tab as ProjectTab) : undefined;
  const date = item.due
    ? new Date(`${item.due}T12:00:00`).toLocaleDateString(i18n.language, { dateStyle: "medium" })
    : "";
  return (
    <li className="flex flex-col gap-3 py-4 sm:flex-row sm:items-center">
      <div className="flex min-w-0 flex-1 gap-3">
        <span
          className={cn(
            "inline-flex size-9 shrink-0 items-center justify-center rounded-lg ring-1",
            tone,
          )}
        >
          <Icon name={KIND_ICON[item.kind] ?? "arrowRight"} className="size-[18px]" />
        </span>
        <div className="min-w-0">
          <p className="text-sm leading-snug font-medium text-slate-900">
            {item.kind === "activity_documents"
              ? item.missing.length
                ? t("expectedDocs.taskMissing", {
                    label: item.label,
                    documents: documentNames(t, item.missing, i18n.language),
                  })
                : t("expectedDocs.taskValidate", { label: item.label })
              : t(`myDay.kinds.${item.kind}`, { label: item.label, date })}
          </p>
          <p className="mt-1 truncate text-xs text-slate-500">
            <span className="font-mono text-slate-600">{item.project_code}</span> ·{" "}
            {item.project_title}
          </p>
          <WaitingNote action={waiting} />
        </div>
      </div>
      <div className="flex shrink-0 flex-wrap items-center gap-2 pl-12 sm:pl-0">
        {onQuick && !waiting && (
          <Button size="sm" disabled={busy} onClick={onQuick}>
            {t(`myDay.quick.${item.kind}`)}
          </Button>
        )}
        {tab && (
          <Link
            to="/orgs/$orgId/projects/$projectId"
            params={{ orgId, projectId: item.project_id }}
            search={
              item.kind === "activity_documents"
                ? item.entity_id
                  ? { tab, execution: item.entity_id }
                  : { tab, activity: item.activity_id ?? undefined }
                : tab === "schedule" && item.entity_id
                  ? { tab, activity: item.entity_id }
                  : tab === "tasks" && item.entity_id
                    ? { tab, task: item.entity_id }
                    : { tab }
            }
            className="inline-flex h-8 items-center gap-1 rounded-lg border border-slate-200 bg-white px-2.5 text-xs font-medium text-slate-700 shadow-sm hover:border-slate-300 hover:bg-slate-50"
          >
            {t("myDay.open")}
            <Icon name="chevronRight" className="size-3.5" />
          </Link>
        )}
        {item.can_snooze && (
          <Button size="sm" variant="ghost" disabled={busy} onClick={onSnooze}>
            <Icon name="snooze" className="size-3.5" />
            {t("myDay.snooze")}
          </Button>
        )}
      </div>
    </li>
  );
}
