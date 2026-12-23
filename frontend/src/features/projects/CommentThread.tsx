import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Fragment, type ReactNode, useState } from "react";
import { useTranslation } from "react-i18next";

import { Button, ErrorText } from "@/components/ui";
import { useCurrentOrg } from "@/features/orgs/useCurrentOrg";
import { type CommentTarget, type ProjectPerson, tasksApi } from "@/lib/api";
import { canWriteTasks, mentionedIds } from "@/lib/mentions";
import { sendOrQueue, sentComment, usePendingActions } from "@/lib/outbox";
import { commentsQuery, peopleQuery, projectKey } from "@/lib/queries";

import { MentionInput } from "./MentionInput";
import { WaitingNote } from "./WaitingNote";

/** Le texte avec les « @Prénom Nom » des personnes de l'équipe mis en valeur. */
export function WithMentions({ text, people }: { text: string; people: ProjectPerson[] }) {
  const names = people
    .map((p) => p.full_name)
    .filter(Boolean)
    .sort((a, b) => b.length - a.length)
    .map((n) => n.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"));
  if (names.length === 0) return <>{text}</>;
  const parts = text.split(new RegExp(`(@(?:${names.join("|")}))`, "g"));
  return (
    <>
      {parts.map((part, i): ReactNode =>
        i % 2 === 1 ? (
          <span key={i} className="rounded bg-brand-50 px-0.5 font-medium text-brand-800">
            {part}
          </span>
        ) : (
          <Fragment key={i}>{part}</Fragment>
        ),
      )}
    </>
  );
}

/** Fil de commentaires d'une activité ou d'une tâche. Chaque commentaire part par e-mail au
 * responsable et aux personnes citées avec « @ ». */
export function CommentThread({
  orgId,
  projectId,
  target,
}: {
  orgId: string;
  projectId: string;
  target: CommentTarget;
}) {
  const { t, i18n } = useTranslation();
  const queryClient = useQueryClient();
  const { role } = useCurrentOrg();
  const canWrite = canWriteTasks(role);
  const comments = useQuery(commentsQuery(orgId, projectId, target));
  const people = useQuery(peopleQuery(orgId, projectId));
  const [text, setText] = useState("");
  const refresh = () => {
    void queryClient.invalidateQueries({
      queryKey: commentsQuery(orgId, projectId, target).queryKey,
    });
    void queryClient.invalidateQueries({ queryKey: [...projectKey(orgId, projectId), "tasks"] });
  };
  const post = useMutation({
    networkMode: "always",
    // Sans réseau, le commentaire attend sur l'appareil et part à son retour.
    mutationFn: async () =>
      sentComment(
        await sendOrQueue({
          orgId,
          projectId,
          label: text.trim().slice(0, 80),
          payload: {
            kind: "comment",
            target,
            text: text.trim(),
            mentionIds: mentionedIds(text, people.data ?? []),
          },
        }),
      ),
    onSuccess: () => {
      setText("");
      refresh();
    },
  });
  const waiting = usePendingActions(projectId).filter(
    ({ payload }) =>
      payload.kind === "comment" && JSON.stringify(payload.target) === JSON.stringify(target),
  );
  const remove = useMutation({
    mutationFn: (id: string) => tasksApi.removeComment(orgId, projectId, id),
    onSuccess: refresh,
  });
  const submit = () => {
    if (text.trim() && !post.isPending) post.mutate();
  };
  const format = (iso: string) =>
    new Date(iso).toLocaleString(i18n.language, { dateStyle: "medium", timeStyle: "short" });

  return (
    <section className="space-y-3" aria-label={t("comments.title")}>
      <h3 className="text-sm font-semibold">
        {t("comments.title")}
        {comments.data && comments.data.length > 0 && (
          <span className="ml-1.5 text-xs font-normal text-slate-500">
            ({comments.data.length})
          </span>
        )}
      </h3>
      {comments.isPending ? (
        <p className="text-sm text-slate-500">{t("common.loading")}</p>
      ) : comments.data && comments.data.length === 0 && waiting.length === 0 ? (
        <p className="text-sm text-slate-500">{t("comments.empty")}</p>
      ) : (
        <ul className="space-y-2">
          {comments.data?.map((c) => (
            <li key={c.id} className="rounded-md bg-slate-50 px-3 py-2">
              <div className="flex items-baseline justify-between gap-2">
                <p className="text-xs text-slate-600">
                  <span className="font-semibold text-slate-800">
                    {c.author_name ?? t("comments.formerMember")}
                  </span>{" "}
                  · {format(c.created_at)}
                </p>
                {c.can_delete && (
                  <button
                    type="button"
                    className="text-xs text-slate-500 hover:text-red-700"
                    disabled={remove.isPending}
                    onClick={() => remove.mutate(c.id)}
                  >
                    {t("comments.delete")}
                  </button>
                )}
              </div>
              <p className="mt-1 text-sm whitespace-pre-line text-slate-900">
                <WithMentions text={c.body} people={people.data ?? []} />
              </p>
            </li>
          ))}
          {waiting.map((action) => (
            <li key={action.client_uuid} className="rounded-md bg-slate-50 px-3 py-2">
              <p className="text-sm whitespace-pre-line text-slate-900">
                {action.payload.kind === "comment" && action.payload.text}
              </p>
              <WaitingNote action={action} />
            </li>
          ))}
        </ul>
      )}
      {canWrite && (
        <div className="space-y-2">
          <MentionInput
            multiline
            value={text}
            onChange={setText}
            people={people.data ?? []}
            label={t("comments.label")}
            placeholder={t("comments.placeholder")}
            maxLength={4000}
            onSubmit={submit}
            disabled={post.isPending}
          />
          <div className="flex flex-wrap items-center gap-3">
            <Button size="sm" disabled={!text.trim() || post.isPending} onClick={submit}>
              {t("comments.send")}
            </Button>
            <p className="text-xs text-slate-500">{t("comments.help")}</p>
          </div>
          {post.data && (
            <p role="status" className="text-xs text-emerald-700">
              {post.data.notified > 0
                ? t("comments.notified", { count: post.data.notified })
                : t("comments.notNotified")}
            </p>
          )}
        </div>
      )}
      <ErrorText error={comments.error ?? post.error ?? remove.error} />
    </section>
  );
}
