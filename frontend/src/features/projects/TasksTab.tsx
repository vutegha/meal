import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useMemo, useState } from "react";
import { useTranslation } from "react-i18next";

import { Button, Card, ErrorText } from "@/components/ui";
import { useCurrentOrg } from "@/features/orgs/useCurrentOrg";
import { type Project, type ProjectPerson, type ProjectTask, tasksApi } from "@/lib/api";
import { flattenTree, formatDate } from "@/lib/format";
import { canWriteTasks, mentionedIds } from "@/lib/mentions";
import { logframeQuery, peopleQuery, tasksQuery } from "@/lib/queries";
import { cn } from "@/lib/utils";

import { CommentThread, WithMentions } from "./CommentThread";
import { MentionInput } from "./MentionInput";

type Filter = "open" | "mine" | "done" | "all";

const today = () => new Date().toISOString().slice(0, 10);

/** Liste des tâches du projet : chacun crée une tâche et la confie à un collègue avec « @ ». */
export function TasksTab({ orgId, project }: { orgId: string; project: Project }) {
  const { t, i18n } = useTranslation();
  const queryClient = useQueryClient();
  const { role, me } = useCurrentOrg();
  const canWrite = canWriteTasks(role);
  const tasks = useQuery(tasksQuery(orgId, project.id));
  const people = useQuery(peopleQuery(orgId, project.id));
  const logframe = useQuery({ ...logframeQuery(orgId, project.id), enabled: canWrite });
  const activities = useMemo(
    () =>
      flattenTree(logframe.data ?? []).filter(
        (n) => n.level === "activity" || n.level === "sub_activity",
      ),
    [logframe.data],
  );
  const [filter, setFilter] = useState<Filter>("open");
  const [title, setTitle] = useState("");
  const [due, setDue] = useState("");
  const [activity, setActivity] = useState("");
  const [openId, setOpenId] = useState<string | null>(null);

  const refresh = () =>
    queryClient.invalidateQueries({ queryKey: tasksQuery(orgId, project.id).queryKey });
  const mentioned = mentionedIds(title, people.data ?? []);
  const assignee = (people.data ?? []).find((p) => p.user_id === mentioned[0]);
  const create = useMutation({
    mutationFn: () =>
      tasksApi.create(orgId, project.id, {
        title: title.trim(),
        assignee_id: mentioned[0] ?? null,
        due_on: due || null,
        activity_id: activity || null,
      }),
    onSuccess: () => {
      setTitle("");
      setDue("");
      setActivity("");
      void refresh();
    },
  });
  const update = useMutation({
    mutationFn: ({ id, ...body }: { id: string; done?: boolean; assignee_id?: string | null }) =>
      tasksApi.update(orgId, project.id, id, body),
    onSuccess: refresh,
  });
  const remove = useMutation({
    mutationFn: (id: string) => tasksApi.remove(orgId, project.id, id),
    onSuccess: refresh,
  });
  const submit = () => {
    if (title.trim() && !create.isPending) create.mutate();
  };

  const all = tasks.data ?? [];
  const shown = all.filter((task) =>
    filter === "open"
      ? !task.done_at
      : filter === "mine"
        ? !task.done_at && task.assignee_id === me.id
        : filter === "done"
          ? !!task.done_at
          : true,
  );
  const counts: Record<Filter, number> = {
    open: all.filter((x) => !x.done_at).length,
    mine: all.filter((x) => !x.done_at && x.assignee_id === me.id).length,
    done: all.filter((x) => !!x.done_at).length,
    all: all.length,
  };

  return (
    <div className="space-y-4">
      {canWrite && (
        <Card title={t("tasks.newTitle")}>
          <form
            className="space-y-3"
            onSubmit={(e) => {
              e.preventDefault();
              submit();
            }}
          >
            <MentionInput
              value={title}
              onChange={setTitle}
              people={people.data ?? []}
              label={t("tasks.titleLabel")}
              placeholder={t("tasks.titlePlaceholder")}
              maxLength={500}
              onSubmit={submit}
              disabled={create.isPending}
            />
            <div className="flex flex-wrap items-end gap-3">
              <label className="text-sm">
                <span className="mb-1 block text-xs font-medium text-slate-600">
                  {t("tasks.due")}
                </span>
                <input
                  type="date"
                  value={due}
                  onChange={(e) => setDue(e.target.value)}
                  className="rounded-md border border-slate-300 bg-white px-2 py-1.5 text-sm"
                />
              </label>
              {activities.length > 0 && (
                <label className="w-full min-w-0 text-sm sm:w-auto sm:max-w-xs sm:flex-1">
                  <span className="mb-1 block text-xs font-medium text-slate-600">
                    {t("tasks.activity")}
                  </span>
                  <select
                    value={activity}
                    onChange={(e) => setActivity(e.target.value)}
                    className="w-full rounded-md border border-slate-300 bg-white px-2 py-1.5 text-sm"
                  >
                    <option value="">{t("tasks.noActivity")}</option>
                    {activities.map((a) => (
                      <option key={a.id} value={a.id}>
                        {`${a.code} ${a.title}`.trim()}
                      </option>
                    ))}
                  </select>
                </label>
              )}
              <Button type="submit" disabled={!title.trim() || create.isPending}>
                {t("tasks.add")}
              </Button>
            </div>
            <p className="text-xs text-slate-500">
              {assignee ? t("tasks.willAssign", { name: assignee.full_name }) : t("tasks.help")}
            </p>
            <ErrorText error={create.error} />
          </form>
        </Card>
      )}

      <Card>
        <div role="group" aria-label={t("tasks.filter")} className="mb-3 flex flex-wrap gap-1">
          {(["open", "mine", "done", "all"] as Filter[]).map((value) => (
            <Button
              key={value}
              size="sm"
              variant={filter === value ? "primary" : "ghost"}
              aria-pressed={filter === value}
              onClick={() => setFilter(value)}
            >
              {t(`tasks.filters.${value}`)} ({counts[value]})
            </Button>
          ))}
        </div>
        <ErrorText error={tasks.error ?? update.error ?? remove.error} />
        {tasks.isPending ? (
          <p className="text-sm text-slate-500">{t("common.loading")}</p>
        ) : shown.length === 0 ? (
          <p className="text-sm text-slate-600">{t(`tasks.empty.${filter}`)}</p>
        ) : (
          <ul className="divide-y divide-slate-100">
            {shown.map((task) => (
              <TaskRow
                key={task.id}
                task={task}
                orgId={orgId}
                projectId={project.id}
                people={people.data ?? []}
                language={i18n.language}
                open={openId === task.id}
                onToggleComments={() => setOpenId(openId === task.id ? null : task.id)}
                onDone={(done) => update.mutate({ id: task.id, done })}
                onAssign={(assigneeId) => update.mutate({ id: task.id, assignee_id: assigneeId })}
                onDelete={() => remove.mutate(task.id)}
                busy={update.isPending || remove.isPending}
              />
            ))}
          </ul>
        )}
      </Card>
    </div>
  );
}

function TaskRow({
  task,
  orgId,
  projectId,
  people,
  language,
  open,
  onToggleComments,
  onDone,
  onAssign,
  onDelete,
  busy,
}: {
  task: ProjectTask;
  orgId: string;
  projectId: string;
  people: ProjectPerson[];
  language: string;
  open: boolean;
  onToggleComments: () => void;
  onDone: (done: boolean) => void;
  onAssign: (assigneeId: string | null) => void;
  onDelete: () => void;
  busy: boolean;
}) {
  const { t } = useTranslation();
  const late = !task.done_at && !!task.due_on && task.due_on < today();
  const actions = (
    <>
      <Button size="sm" variant="ghost" aria-expanded={open} onClick={onToggleComments}>
        {t("tasks.comments", { count: task.comments })}
      </Button>
      {task.can_delete && (
        <Button size="sm" variant="ghost" disabled={busy} onClick={onDelete}>
          {t("tasks.delete")}
        </Button>
      )}
    </>
  );
  return (
    <li className="py-3">
      <div className="flex items-start gap-3">
        <input
          type="checkbox"
          className="mt-1 h-4 w-4 shrink-0 accent-brand-700"
          checked={!!task.done_at}
          disabled={!task.can_edit || busy}
          onChange={(e) => onDone(e.target.checked)}
          aria-label={task.done_at ? t("tasks.markOpen") : t("tasks.markDone")}
        />
        <div className="min-w-0 flex-1">
          <p
            className={cn("text-sm text-slate-900", task.done_at && "text-slate-500 line-through")}
          >
            <WithMentions text={task.title} people={people} />
          </p>
          <p className="mt-1 flex flex-wrap gap-x-3 gap-y-1 text-xs text-slate-500">
            {task.can_edit ? (
              <select
                aria-label={t("tasks.assignee")}
                className="rounded border border-slate-200 bg-white px-1 py-0.5 text-xs"
                value={task.assignee_id ?? ""}
                disabled={busy}
                onChange={(e) => onAssign(e.target.value || null)}
              >
                <option value="">{t("tasks.unassigned")}</option>
                {task.assignee_id && !people.some((p) => p.user_id === task.assignee_id) && (
                  <option value={task.assignee_id}>{task.assignee_name}</option>
                )}
                {people.map((p) => (
                  <option key={p.user_id} value={p.user_id}>
                    {p.full_name}
                  </option>
                ))}
              </select>
            ) : (
              <span>
                {task.assignee_name
                  ? t("tasks.assignedTo", { name: task.assignee_name })
                  : t("tasks.unassigned")}
              </span>
            )}
            {task.due_on && (
              <span className={cn(late && "font-semibold text-red-700")}>
                {late
                  ? t("tasks.late", { date: formatDate(task.due_on, language) })
                  : t("tasks.dueOn", { date: formatDate(task.due_on, language) })}
              </span>
            )}
            {task.activity_label && <span>{task.activity_label}</span>}
            {task.created_by_name && (
              <span>{t("tasks.createdBy", { name: task.created_by_name })}</span>
            )}
          </p>
        </div>
        <div className="hidden shrink-0 gap-1 sm:flex">{actions}</div>
      </div>
      <div className="mt-2 flex gap-1 pl-7 sm:hidden">{actions}</div>
      {open && (
        <div className="mt-3 rounded-lg sm:ml-7 border border-slate-200 p-3">
          <CommentThread orgId={orgId} projectId={projectId} target={{ task_id: task.id }} />
        </div>
      )}
    </li>
  );
}
