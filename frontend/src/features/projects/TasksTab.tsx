import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useNavigate, useSearch } from "@tanstack/react-router";
import { type ReactNode, useEffect, useMemo, useRef, useState } from "react";
import { useTranslation } from "react-i18next";

import { ActivityPicker } from "@/components/ActivityPicker";
import { Icon } from "@/components/icons";
import { Button, Card, ErrorText, FileButton } from "@/components/ui";
import { useCurrentOrg } from "@/features/orgs/useCurrentOrg";
import { download, type Project, type ProjectPerson, type ProjectTask, tasksApi } from "@/lib/api";
import { flattenTree, formatDate } from "@/lib/format";
import { preparePhoto } from "@/lib/media";
import { canWriteTasks, mentionedIds } from "@/lib/mentions";
import { type PendingAction, sendOrQueue, toStoredFiles, usePendingActions } from "@/lib/outbox";
import { logframeQuery, peopleQuery, pendingDocumentsQuery, tasksQuery } from "@/lib/queries";
import { parseHours } from "@/lib/timesheet";
import { cn } from "@/lib/utils";

import { CommentThread, WithMentions } from "./CommentThread";
import { HoursField } from "./HoursField";
import { DocumentTasks } from "./DocumentTasks";
import { MentionInput } from "./MentionInput";
import { WaitingNote } from "./WaitingNote";

type Filter = "open" | "mine" | "done" | "all";

const today = () => new Date().toISOString().slice(0, 10);

/** Liste des tâches du projet : chacun crée une tâche et la confie à un collègue avec « @ ». */
export function TasksTab({ orgId, project }: { orgId: string; project: Project }) {
  const { t, i18n } = useTranslation();
  const queryClient = useQueryClient();
  const { role, me } = useCurrentOrg();
  const canWrite = canWriteTasks(role);
  const tasks = useQuery(tasksQuery(orgId, project.id));
  const documents = useQuery(pendingDocumentsQuery(orgId, project.id));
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
  // Fiche ouverte : choisie dans la liste ou reçue par un lien (notification, Ma journée).
  const { task: linked } = useSearch({ from: "/orgs/$orgId/projects/$projectId" });
  const navigate = useNavigate();
  const [picked, setPicked] = useState<string | null>(null);
  const openId = picked ?? linked ?? null;
  const closePanel = () => {
    setPicked(null);
    if (linked) void navigate({ to: ".", search: { tab: "tasks" }, replace: true });
  };
  const [completing, setCompleting] = useState<string | null>(null);
  const waiting = usePendingActions(project.id);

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
  const openTask = openId ? all.find((task) => task.id === openId) : undefined;
  const shown = all.filter((task) =>
    filter === "open"
      ? !task.done_at
      : filter === "mine"
        ? !task.done_at && task.assignee_id === me.id
        : filter === "done"
          ? !!task.done_at
          : true,
  );
  // Documents attendus d'activités réalisées : tâches tenues par Trasséo jusqu'à leur remise.
  const pendingDocs = documents.data ?? [];
  const myDocs = pendingDocs.filter((x) => x.responsible_id === me.id);
  const shownDocs = filter === "done" ? [] : filter === "mine" ? myDocs : pendingDocs;
  const counts: Record<Filter, number> = {
    open: all.filter((x) => !x.done_at).length + pendingDocs.length,
    mine: all.filter((x) => !x.done_at && x.assignee_id === me.id).length + myDocs.length,
    done: all.filter((x) => !!x.done_at).length,
    all: all.length + pendingDocs.length,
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
                  <ActivityPicker
                    activities={activities}
                    emptyLabel={t("tasks.noActivity")}
                    value={activity}
                    onChange={setActivity}
                  />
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
        <ErrorText error={tasks.error ?? documents.error ?? update.error ?? remove.error} />
        <DocumentTasks orgId={orgId} projectId={project.id} items={shownDocs} />
        {tasks.isPending ? (
          <p className="text-sm text-slate-500">{t("common.loading")}</p>
        ) : shown.length === 0 ? (
          shownDocs.length === 0 && (
            <p className="text-sm text-slate-600">{t(`tasks.empty.${filter}`)}</p>
          )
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
                onOpen={() => setPicked(task.id)}
                closing={completing === task.id}
                onClosing={(on) => setCompleting(on ? task.id : null)}
                onDone={(done) => update.mutate({ id: task.id, done })}
                onAssign={(assigneeId) => update.mutate({ id: task.id, assignee_id: assigneeId })}
                onDelete={() => remove.mutate(task.id)}
                busy={update.isPending || remove.isPending}
                waiting={completionOf(waiting, task.id)}
              />
            ))}
          </ul>
        )}
      </Card>
      {openTask && (
        <TaskPanel
          orgId={orgId}
          projectId={project.id}
          task={openTask}
          onClose={closePanel}
          onDone={() => {
            if (openTask.done_at) update.mutate({ id: openTask.id, done: false });
            else {
              setCompleting(openTask.id);
              closePanel();
            }
          }}
        />
      )}
    </div>
  );
}

function TaskRow({
  task,
  orgId,
  projectId,
  people,
  language,
  onOpen,
  closing,
  onClosing,
  onDone,
  onAssign,
  onDelete,
  busy,
  waiting,
}: {
  task: ProjectTask;
  orgId: string;
  projectId: string;
  people: ProjectPerson[];
  language: string;
  onOpen: () => void;
  closing: boolean;
  onClosing: (on: boolean) => void;
  onDone: (done: boolean) => void;
  onAssign: (assigneeId: string | null) => void;
  onDelete: () => void;
  busy: boolean;
  /** Tâche terminée sur l'appareil, pas encore reçue par le serveur. */
  waiting?: PendingAction;
}) {
  const { t } = useTranslation();
  const setClosing = onClosing;
  const late = !task.done_at && !!task.due_on && task.due_on < today();
  const actions = (
    <>
      <CommentsButton count={task.comments} onClick={onOpen} />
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
          checked={!!task.done_at || !!waiting}
          disabled={!task.can_edit || busy || !!waiting}
          onChange={(e) => (e.target.checked ? setClosing(true) : onDone(false))}
          aria-label={task.done_at ? t("tasks.markOpen") : t("tasks.markDone")}
        />
        <div className="min-w-0 flex-1">
          <button
            type="button"
            onClick={onOpen}
            className={cn(
              "text-left text-sm text-slate-900 hover:text-brand-800 hover:underline",
              task.done_at && "text-slate-500 line-through",
            )}
          >
            <WithMentions text={task.title} people={people} />
          </button>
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
      {task.done_at && (
        <TaskOutcome task={task} orgId={orgId} projectId={projectId} language={language} />
      )}
      <WaitingNote action={waiting} />
      {closing && !task.done_at && (
        <CompleteTask
          task={task}
          orgId={orgId}
          projectId={projectId}
          onClose={() => setClosing(false)}
        />
      )}
    </li>
  );
}

/** Fin de tâche enregistrée sans réseau, s'il y en a une. */
export const completionOf = (actions: PendingAction[], taskId: string) =>
  actions.find(({ payload }) => payload.kind === "task" && payload.taskId === taskId);

const formatSize = (bytes: number) =>
  bytes < 1024 * 1024
    ? `${Math.max(1, Math.round(bytes / 1024))} Ko`
    : `${(bytes / 1048576).toFixed(1)} Mo`;

/** Résultat atteint et pièces d'une tâche terminée. */
function TaskOutcome({
  task,
  orgId,
  projectId,
  language,
}: {
  task: ProjectTask;
  orgId: string;
  projectId: string;
  language: string;
}) {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const [error, setError] = useState<unknown>(null);
  const hours = useMutation({
    mutationFn: (value: number | null) =>
      tasksApi.update(orgId, projectId, task.id, { hours_spent: value }),
    onSuccess: () =>
      queryClient.invalidateQueries({ queryKey: tasksQuery(orgId, projectId).queryKey }),
  });
  const open = async (fileId: string, filename: string) => {
    setError(null);
    try {
      await download(tasksApi.filePath(orgId, projectId, task.id, fileId), filename);
    } catch (e) {
      setError(e);
    }
  };
  return (
    <div className="mt-2 ml-7 rounded-md border border-emerald-100 bg-emerald-50/60 px-3 py-2 text-sm">
      <p className="text-xs font-semibold text-emerald-900">
        {t("tasks.outcome.title")}
        {task.done_by_name && task.done_at && (
          <span className="font-normal text-emerald-800">
            {" "}
            ·{" "}
            {t("tasks.outcome.by", {
              name: task.done_by_name,
              date: formatDate(task.done_at.slice(0, 10), language),
            })}
          </span>
        )}
      </p>
      {task.result && <p className="mt-1 whitespace-pre-line text-slate-900">{task.result}</p>}
      <div className="mt-1.5">
        <HoursField
          value={task.hours_spent}
          canEdit={task.can_edit}
          pending={hours.isPending}
          onSave={(value) => hours.mutate(value)}
        />
      </div>
      {task.files.length > 0 && (
        <ul className="mt-2 flex flex-wrap gap-2">
          {task.files.map((f) => (
            <li key={f.id}>
              <button
                type="button"
                onClick={() => void open(f.id, f.filename)}
                className="inline-flex items-center gap-1.5 rounded-md border border-slate-200 bg-white px-2 py-1 text-xs text-slate-800 hover:bg-slate-50"
              >
                <Icon name="download" className="h-3.5 w-3.5 text-slate-500" />
                {f.filename}
                <span className="text-slate-500">({formatSize(f.size_bytes)})</span>
                {f.is_photo && !f.consent_given && (
                  <span className="text-amber-700">· {t("tasks.outcome.noConsent")}</span>
                )}
              </button>
            </li>
          ))}
        </ul>
      )}
      <ErrorText error={error ?? hours.error} />
    </div>
  );
}

/** Photo réduite sur l'appareil : moins de données mobiles, moins de place en attente. */
async function lighter(file: File): Promise<File> {
  if (!file.type.startsWith("image/")) return file;
  const { blob, filename } = await preparePhoto(file);
  return new File([blob], filename, { type: blob.type || file.type });
}

const IMAGE = /\.(jpe?g|png|webp|heic)$/i;

/** Terminer une tâche : bref résultat atteint, pièces justificatives au besoin. Sert aussi dans
 * « Ma journée » (`onCompleted` y rafraîchit la liste de la personne). */
export function CompleteTask({
  task,
  orgId,
  projectId,
  onClose,
  onCompleted,
}: {
  task: ProjectTask;
  orgId: string;
  projectId: string;
  onClose: () => void;
  onCompleted?: () => void;
}) {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const [result, setResult] = useState(task.result);
  const [files, setFiles] = useState<File[]>([]);
  const [consent, setConsent] = useState(false);
  const [hoursText, setHoursText] = useState("");
  const hours = parseHours(hoursText);
  const photos = files.some((f) => f.type.startsWith("image/") || IMAGE.test(f.name));
  const complete = useMutation({
    networkMode: "always",
    mutationFn: async () =>
      sendOrQueue({
        orgId,
        projectId,
        label: task.title,
        payload: {
          kind: "task",
          taskId: task.id,
          result: result.trim(),
          files: await toStoredFiles(await Promise.all(files.map(lighter))),
          consent: consent && photos,
          hours: hours ?? null,
        },
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: tasksQuery(orgId, projectId).queryKey });
      onCompleted?.();
      onClose();
    },
  });
  const tooShort = result.trim().length < 3 || hours === undefined;
  return (
    <form
      className="mt-3 space-y-3 rounded-lg border border-brand-200 bg-brand-50/40 p-3 sm:ml-7"
      onSubmit={(e) => {
        e.preventDefault();
        if (!tooShort) complete.mutate();
      }}
    >
      <h3 className="text-sm font-semibold">{t("tasks.complete.title")}</h3>
      <label className="block text-sm">
        <span className="mb-1 block text-xs font-medium text-slate-700">
          {t("tasks.complete.result")}
        </span>
        <textarea
          rows={3}
          required
          autoFocus
          maxLength={2000}
          value={result}
          onChange={(e) => setResult(e.target.value)}
          placeholder={t("tasks.complete.resultPlaceholder")}
          className="w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm"
        />
      </label>
      <label className="block text-sm">
        <span className="mb-1 block text-xs font-medium text-slate-700">
          {t("tasks.complete.hours")}
        </span>
        <input
          type="text"
          inputMode="decimal"
          className="w-28 rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm"
          value={hoursText}
          onChange={(e) => setHoursText(e.target.value)}
          placeholder="4,5"
          aria-invalid={hours === undefined}
        />
        <span className="mt-1 block text-xs text-slate-500">
          {hours === undefined ? t("timesheet.hoursInvalid") : t("tasks.complete.hoursHelp")}
        </span>
      </label>
      <div className="space-y-2 text-sm">
        <p className="text-xs font-medium text-slate-700">{t("tasks.complete.files")}</p>
        {files.length > 0 && (
          <ul className="flex flex-wrap gap-2">
            {files.map((f, index) => (
              <li
                key={`${f.name}-${index}`}
                className="inline-flex items-center gap-1.5 rounded-md border border-slate-200 bg-white px-2 py-1 text-xs"
              >
                {f.name}
                <button
                  type="button"
                  className="text-slate-500 hover:text-red-700"
                  aria-label={t("tasks.complete.removeFile", { name: f.name })}
                  onClick={() => setFiles(files.filter((_, i) => i !== index))}
                >
                  ×
                </button>
              </li>
            ))}
          </ul>
        )}
        {files.length < 5 && (
          <FileButton
            label={t("tasks.complete.addFile")}
            accept="image/*,audio/*,video/*,.pdf,.doc,.docx,.xls,.xlsx,.txt,.csv"
            onFile={(file) => setFiles([...files, file])}
          />
        )}
      </div>
      {photos && (
        <label className="flex items-start gap-2 text-xs text-slate-700">
          <input
            type="checkbox"
            className="mt-0.5 accent-brand-700"
            checked={consent}
            onChange={(e) => setConsent(e.target.checked)}
          />
          {t("tasks.complete.consent")}
        </label>
      )}
      <p className="text-xs text-slate-500">{t("tasks.complete.help")}</p>
      <div className="flex flex-wrap gap-2">
        <Button type="submit" size="sm" disabled={tooShort || complete.isPending}>
          {complete.isPending ? t("tasks.complete.sending") : t("tasks.complete.submit")}
        </Button>
        <Button type="button" size="sm" variant="ghost" onClick={onClose}>
          {t("common.cancel")}
        </Button>
      </div>
      <ErrorText error={complete.error} />
    </form>
  );
}

/**
 * Fiche d'une tâche, à la manière de Todoist : on clique la tâche et un panneau s'ouvre avec
 * ses détails, son résultat et le fil de commentaires (saisie avec @ en bas).
 */
export function TaskPanel({
  orgId,
  projectId,
  task,
  projectLabel,
  onClose,
  onDone,
}: {
  orgId: string;
  projectId: string;
  task: ProjectTask;
  /** Projet de la tâche, affiché quand la fiche est ouverte depuis Ma journée. */
  projectLabel?: string;
  onClose: () => void;
  /** Cocher la tâche depuis la fiche (terminer ouvre la saisie du résultat). */
  onDone?: () => void;
}) {
  const { t, i18n } = useTranslation();
  const people = useQuery(peopleQuery(orgId, projectId));
  const close = useRef<HTMLButtonElement>(null);
  const late = !task.done_at && !!task.due_on && task.due_on < today();

  useEffect(() => {
    close.current?.focus();
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  const detail = (label: string, value: ReactNode) => (
    <div className="grid grid-cols-[7.5rem_1fr] gap-2 py-1.5 text-sm">
      <dt className="text-slate-500">{label}</dt>
      <dd className="min-w-0 text-slate-900">{value}</dd>
    </div>
  );

  return (
    <div
      className="fixed inset-0 z-40 flex justify-end"
      role="dialog"
      aria-modal="true"
      aria-labelledby="task-title"
    >
      <button
        type="button"
        aria-label={t("schedule.close")}
        className="absolute inset-0 bg-slate-900/20"
        onClick={onClose}
        tabIndex={-1}
      />
      <aside className="relative flex h-full w-full max-w-lg flex-col bg-white shadow-xl">
        <div className="flex items-start gap-3 border-b border-slate-200 p-4">
          {onDone && (
            <input
              type="checkbox"
              className="mt-1 h-4 w-4 shrink-0 accent-brand-700"
              checked={!!task.done_at}
              disabled={!task.can_edit}
              onChange={onDone}
              aria-label={task.done_at ? t("tasks.markOpen") : t("tasks.markDone")}
            />
          )}
          <div className="min-w-0 flex-1">
            {projectLabel && <p className="text-xs text-slate-500">{projectLabel}</p>}
            <h2
              id="task-title"
              className={cn(
                "text-base font-semibold text-slate-900",
                task.done_at && "text-slate-500 line-through",
              )}
            >
              <WithMentions text={task.title} people={people.data ?? []} />
            </h2>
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
        <div className="flex-1 space-y-5 overflow-y-auto p-4">
          <dl className="divide-y divide-slate-100">
            {detail(
              t("tasks.assignee"),
              task.assignee_name ?? <span className="text-slate-500">{t("tasks.unassigned")}</span>,
            )}
            {detail(
              t("tasks.due"),
              task.due_on ? (
                <span className={cn(late && "font-semibold text-red-700")}>
                  {formatDate(task.due_on, i18n.language)}
                  {late && ` · ${t("tasks.panel.late")}`}
                </span>
              ) : (
                <span className="text-slate-500">–</span>
              ),
            )}
            {detail(
              t("tasks.activity"),
              task.activity_label ?? (
                <span className="text-slate-500">{t("tasks.noActivity")}</span>
              ),
            )}
            {task.created_by_name &&
              detail(
                t("tasks.panel.createdBy"),
                `${task.created_by_name} · ${formatDate(task.created_at.slice(0, 10), i18n.language)}`,
              )}
          </dl>
          {task.done_at && (
            <TaskOutcome task={task} orgId={orgId} projectId={projectId} language={i18n.language} />
          )}
          <div className="border-t border-slate-200 pt-4">
            <CommentThread orgId={orgId} projectId={projectId} target={{ task_id: task.id }} />
          </div>
        </div>
      </aside>
    </div>
  );
}

/** Pastille de commentaires d'une tâche (bulle et nombre), qui ouvre sa fiche. */
export function CommentsButton({ count, onClick }: { count: number; onClick: () => void }) {
  const { t } = useTranslation();
  return (
    <button
      type="button"
      onClick={onClick}
      aria-label={t("tasks.comments", { count })}
      title={t("tasks.comments", { count })}
      className={cn(
        "inline-flex h-7 items-center gap-1 rounded-md px-1.5 text-xs hover:bg-slate-100",
        count > 0 ? "font-medium text-brand-800" : "text-slate-500",
      )}
    >
      <Icon name="comment" className="size-4" />
      {count > 0 && <span className="tabular-nums">{count}</span>}
    </button>
  );
}
