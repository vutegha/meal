import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { ActivityPicker } from "@/components/ActivityPicker";
import { Icon } from "@/components/icons";
import { Button, Card, ErrorText } from "@/components/ui";
import {
  CommentsButton,
  completionOf,
  CompleteTask,
  TaskPanel,
} from "@/features/projects/TasksTab";
import { WaitingNote } from "@/features/projects/WaitingNote";
import { type MyTask, myDayApi } from "@/lib/api";
import { formatDate } from "@/lib/format";
import { type PendingAction, usePendingActions } from "@/lib/outbox";
import { myActivitiesQuery, myDayQuery, myTasksQuery } from "@/lib/queries";
import { cn } from "@/lib/utils";

const today = () => new Date().toISOString().slice(0, 10);

const FIELD = "w-full rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-sm";
const LABEL = "mb-1 block text-xs font-medium text-slate-600";

/** « Me donner une tâche » : la personne choisit un projet de son équipe, puis une activité, et
 * se confie une tâche. Elle figure aussi dans l'onglet « Tâches » du projet. */
export function GiveMyselfTask({
  orgId,
  projectId: openProjectId,
  onClose,
}: {
  orgId: string;
  /** Projet ouvert : seul proposé. */
  projectId?: string;
  onClose: () => void;
}) {
  const { t, i18n } = useTranslation();
  const queryClient = useQueryClient();
  const choices = useQuery(myActivitiesQuery(orgId));
  const projects = (choices.data ?? []).filter((p) => !openProjectId || p.id === openProjectId);
  const [projectId, setProjectId] = useState("");
  const [activityId, setActivityId] = useState("");
  const [title, setTitle] = useState("");
  const [due, setDue] = useState("");
  // Un seul projet : il est choisi d'office.
  const project =
    projects.find((p) => p.id === projectId) ?? (projects.length === 1 ? projects[0] : undefined);
  const activities = [...(project?.activities ?? [])].sort(
    (a, b) => Number(b.mine) - Number(a.mine),
  );
  const activity = activities.find((a) => a.id === activityId);
  const add = useMutation({
    mutationFn: () =>
      myDayApi.addTask(orgId, {
        project_id: project!.id,
        activity_id: activityId,
        title: title.trim(),
        due_on: due || null,
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: myDayQuery(orgId).queryKey });
      onClose();
    },
  });
  const ready = !!project && !!activityId && title.trim().length > 0 && !add.isPending;
  const span =
    activity && (activity.planned_start || activity.planned_end)
      ? t("myDay.tasks.activityDates", {
          start: activity.planned_start ? formatDate(activity.planned_start, i18n.language) : "…",
          end: activity.planned_end ? formatDate(activity.planned_end, i18n.language) : "…",
        })
      : "";

  return (
    <Card title={t("myDay.tasks.newTitle")}>
      {choices.isPending ? (
        <p className="text-sm text-slate-500">{t("common.loading")}</p>
      ) : projects.length === 0 ? (
        <div className="space-y-3">
          <p className="text-sm text-slate-600">{t("myDay.tasks.noActivities")}</p>
          <Button size="sm" variant="ghost" onClick={onClose}>
            {t("common.cancel")}
          </Button>
        </div>
      ) : (
        <form
          className="space-y-3"
          onSubmit={(e) => {
            e.preventDefault();
            if (ready) add.mutate();
          }}
        >
          <div className="grid gap-3 sm:grid-cols-2">
            <label className="block text-sm">
              <span className={LABEL}>{t("myDay.tasks.project")}</span>
              <select
                className={FIELD}
                value={project?.id ?? ""}
                onChange={(e) => {
                  setProjectId(e.target.value);
                  setActivityId("");
                }}
              >
                {projects.length > 1 && <option value="">{t("myDay.tasks.chooseProject")}</option>}
                {projects.map((p) => (
                  <option key={p.id} value={p.id}>
                    {`${p.code} · ${p.title}`}
                  </option>
                ))}
              </select>
            </label>
            <label className="block text-sm">
              <span className={LABEL}>{t("myDay.tasks.activity")}</span>
              <ActivityPicker
                activities={activities}
                value={activityId}
                disabled={!project}
                required
                onChange={setActivityId}
                describe={(a) => (a.mine ? t("myDay.tasks.yourActivity") : "")}
              />
              {span && <span className="mt-1 block text-xs text-slate-500">{span}</span>}
            </label>
          </div>
          <label className="block text-sm">
            <span className={LABEL}>{t("myDay.tasks.titleLabel")}</span>
            <input
              className={FIELD}
              value={title}
              maxLength={500}
              onChange={(e) => setTitle(e.target.value)}
              placeholder={t("myDay.tasks.titlePlaceholder")}
            />
          </label>
          <div className="flex flex-wrap items-end gap-3">
            <label className="text-sm">
              <span className={LABEL}>{t("tasks.due")}</span>
              <input
                type="date"
                value={due}
                onChange={(e) => setDue(e.target.value)}
                className="rounded-md border border-slate-300 bg-white px-2 py-1.5 text-sm"
              />
            </label>
            <Button type="submit" disabled={!ready}>
              <Icon name="plus" className="size-4" />
              {t("myDay.tasks.add")}
            </Button>
            <Button type="button" variant="ghost" onClick={onClose}>
              {t("common.cancel")}
            </Button>
          </div>
          <p className="text-xs text-slate-500">{t("myDay.tasks.help")}</p>
          <ErrorText error={add.error} />
        </form>
      )}
    </Card>
  );
}

/** Tâches confiées à la personne (par elle-même ou par un collègue), pas encore terminées. */
export function MyTasksCard({ orgId, projectId }: { orgId: string; projectId?: string }) {
  const { t } = useTranslation();
  const tasks = useQuery(myTasksQuery(orgId));
  const queryClient = useQueryClient();
  const [closing, setClosing] = useState<string | null>(null);
  const [opened, setOpened] = useState<string | null>(null);
  const waiting = usePendingActions();
  const list = (tasks.data ?? []).filter((x) => !projectId || x.project_id === projectId);
  const openTask = opened ? list.find((x) => x.id === opened) : undefined;
  if (tasks.isPending || (list.length === 0 && !tasks.error)) return null;
  return (
    <Card title={t("myDay.tasks.title", { count: list.length })}>
      <ErrorText error={tasks.error} />
      <ul className="-my-1 divide-y divide-slate-100">
        {list.map((task) => (
          <MyTaskRow
            key={task.id}
            orgId={orgId}
            task={task}
            closing={closing === task.id}
            waiting={completionOf(waiting, task.id)}
            onClose={(open) => setClosing(open ? task.id : null)}
            onOpen={() => setOpened(task.id)}
            onCompleted={() =>
              void queryClient.invalidateQueries({ queryKey: myTasksQuery(orgId).queryKey })
            }
          />
        ))}
      </ul>
      {openTask && (
        <TaskPanel
          orgId={orgId}
          projectId={openTask.project_id}
          task={openTask}
          projectLabel={`${openTask.project_code} · ${openTask.project_title}`}
          onClose={() => {
            setOpened(null);
            void queryClient.invalidateQueries({ queryKey: myTasksQuery(orgId).queryKey });
          }}
          onDone={() => {
            setClosing(openTask.id);
            setOpened(null);
          }}
        />
      )}
    </Card>
  );
}

function MyTaskRow({
  orgId,
  task,
  closing,
  waiting,
  onClose,
  onOpen,
  onCompleted,
}: {
  orgId: string;
  task: MyTask;
  closing: boolean;
  waiting?: PendingAction;
  onClose: (open: boolean) => void;
  onOpen: () => void;
  onCompleted: () => void;
}) {
  const { t, i18n } = useTranslation();
  const late = !!task.due_on && task.due_on < today();
  return (
    <li className="py-3">
      <div className="flex flex-col gap-2 sm:flex-row sm:items-start">
        <div className="flex min-w-0 flex-1 items-start gap-3">
          <input
            type="checkbox"
            className="mt-1 h-4 w-4 shrink-0 accent-brand-700"
            checked={closing || !!waiting}
            disabled={!task.can_edit || !!waiting}
            onChange={(e) => onClose(e.target.checked)}
            aria-label={t("tasks.markDone")}
          />
          <div className="min-w-0">
            <button
              type="button"
              onClick={onOpen}
              className="text-left text-sm font-medium text-slate-900 hover:text-brand-800 hover:underline"
            >
              {task.title}
            </button>
            <p className="mt-1 flex flex-wrap gap-x-3 gap-y-1 text-xs text-slate-500">
              <span>
                <span className="font-mono text-slate-600">{task.project_code}</span>
                {task.activity_label ? ` · ${task.activity_label}` : ` · ${task.project_title}`}
              </span>
              {task.due_on && (
                <span className={cn(late && "font-semibold text-red-700")}>
                  {late
                    ? t("tasks.late", { date: formatDate(task.due_on, i18n.language) })
                    : t("tasks.dueOn", { date: formatDate(task.due_on, i18n.language) })}
                </span>
              )}
              {task.created_by_id !== task.assignee_id && task.created_by_name && (
                <span>{t("myDay.tasks.givenBy", { name: task.created_by_name })}</span>
              )}
            </p>
          </div>
        </div>
        <div className="flex shrink-0 items-center gap-2 pl-7 sm:pl-0">
          <CommentsButton count={task.comments} onClick={onOpen} />
          <Link
            to="/orgs/$orgId/projects/$projectId"
            params={{ orgId, projectId: task.project_id }}
            search={{ tab: "tasks", task: task.id }}
            className="inline-flex h-8 items-center gap-1 rounded-lg border border-slate-200 bg-white px-2.5 text-xs font-medium text-slate-700 shadow-sm hover:border-slate-300 hover:bg-slate-50"
          >
            {t("myDay.open")}
            <Icon name="chevronRight" className="size-3.5" />
          </Link>
        </div>
      </div>
      <WaitingNote action={waiting} />
      {closing && !waiting && (
        <CompleteTask
          task={task}
          orgId={orgId}
          projectId={task.project_id}
          onClose={() => onClose(false)}
          onCompleted={onCompleted}
        />
      )}
    </li>
  );
}
