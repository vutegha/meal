import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { Button, Card, ErrorText, Pager, PageHeader } from "@/components/ui";
import { CommentThread } from "@/features/projects/CommentThread";
import { PROJECT_TABS, type ProjectTab } from "@/features/projects/tabs";
import { type AppNotification, notificationsApi } from "@/lib/api";
import { commentTarget } from "@/lib/mentions";
import { permissions } from "@/lib/permissions";
import { notificationsQuery } from "@/lib/queries";
import { cn } from "@/lib/utils";

import { useCurrentOrg } from "../orgs/useCurrentOrg";

const PAGE = 30;

/** « À faire » : rappels et alertes de la personne dans cette organisation. */
export function NotificationsPage() {
  const { t } = useTranslation();
  const { orgId, org } = useCurrentOrg();
  const queryClient = useQueryClient();
  const [unread, setUnread] = useState(true);
  const [offset, setOffset] = useState(0);
  const { data, error, isPending } = useQuery(notificationsQuery(orgId, unread, offset));
  const refresh = () =>
    queryClient.invalidateQueries({ queryKey: ["orgs", orgId, "notifications"] });
  const readAll = useMutation({
    mutationFn: () => notificationsApi.readAll(orgId),
    onSuccess: refresh,
  });
  const run = useMutation({ mutationFn: () => notificationsApi.run(orgId), onSuccess: refresh });
  const read = useMutation({
    mutationFn: (id: string) => notificationsApi.read(orgId, id),
    onSuccess: refresh,
  });

  return (
    <>
      <PageHeader title={t("notifications.title")} description={t("notifications.intro")} />
      <Card>
        <div className="mb-4 flex flex-wrap items-center gap-2">
          <div role="group" aria-label={t("notifications.filter")} className="flex gap-1">
            {[true, false].map((value) => (
              <Button
                key={String(value)}
                size="sm"
                variant={unread === value ? "primary" : "ghost"}
                aria-pressed={unread === value}
                onClick={() => {
                  setUnread(value);
                  setOffset(0);
                }}
              >
                {value ? t("notifications.unread") : t("notifications.all")}
              </Button>
            ))}
          </div>
          <div className="ml-auto flex flex-wrap gap-2">
            {permissions.manageOrg(org?.role) && (
              <Button
                size="sm"
                variant="ghost"
                disabled={run.isPending}
                onClick={() => run.mutate()}
              >
                {t("notifications.runNow")}
              </Button>
            )}
            <Button
              size="sm"
              variant="ghost"
              disabled={readAll.isPending || !data?.unread}
              onClick={() => readAll.mutate()}
            >
              {t("notifications.readAll")}
            </Button>
          </div>
        </div>
        {run.isSuccess && (
          <p role="status" className="mb-3 text-sm text-emerald-700">
            {t("notifications.runDone", { count: run.data.created })}
          </p>
        )}
        <ErrorText error={error ?? readAll.error ?? run.error} />
        {isPending ? (
          <p className="text-sm text-slate-500">{t("common.loading")}</p>
        ) : data && data.items.length === 0 ? (
          <p className="text-sm text-slate-600">
            {unread ? t("notifications.emptyUnread") : t("notifications.empty")}
          </p>
        ) : (
          <ul className="divide-y divide-slate-100">
            {data?.items.map((n) => (
              <NotificationRow key={n.id} orgId={orgId} item={n} onRead={() => read.mutate(n.id)} />
            ))}
          </ul>
        )}
        {data && data.total > PAGE && (
          <Pager
            offset={offset}
            limit={PAGE}
            total={data.total}
            onChange={setOffset}
            labels={{
              range: t("common.pageRange", {
                from: offset + 1,
                to: Math.min(offset + PAGE, data.total),
                total: data.total,
              }),
              previous: t("common.previous"),
              next: t("common.next"),
            }}
          />
        )}
      </Card>
    </>
  );
}

function NotificationRow({
  orgId,
  item,
  onRead,
}: {
  orgId: string;
  item: AppNotification;
  onRead: () => void;
}) {
  const { t, i18n } = useTranslation();
  const [commenting, setCommenting] = useState(false);
  const target = commentTarget(item);
  const tab = PROJECT_TABS.includes(item.tab as ProjectTab) ? (item.tab as ProjectTab) : undefined;
  const date = new Date(item.created_at).toLocaleDateString(i18n.language, {
    dateStyle: "medium",
  });
  return (
    <li className="py-3">
      <div
        className={cn(
          "flex flex-col gap-2 sm:flex-row sm:items-start",
          item.read_at && !commenting && "opacity-70",
        )}
      >
        <div className="min-w-0 flex-1">
          <p className="text-sm text-slate-900">
            {item.urgent && (
              <span className="mr-2 rounded bg-red-50 px-1.5 py-0.5 text-[11px] font-semibold text-red-700 uppercase">
                {t("notifications.urgent")}
              </span>
            )}
            {!item.read_at && <span className="sr-only">{t("notifications.unreadItem")} </span>}
            {item.text}
          </p>
          <p className="mt-0.5 text-xs text-slate-500">{date}</p>
        </div>
        <div className="flex shrink-0 gap-2">
          {target && (
            <Button
              size="sm"
              variant="ghost"
              aria-expanded={commenting}
              onClick={() => setCommenting((v) => !v)}
            >
              {t("notifications.comment")}
            </Button>
          )}
          {item.project_id && tab && (
            <Link
              to="/orgs/$orgId/projects/$projectId"
              params={{ orgId, projectId: item.project_id }}
              search={
                !item.entity_id
                  ? { tab }
                  : tab === "tasks"
                    ? { tab, task: item.entity_id }
                    : tab === "schedule" &&
                        (item.kind.startsWith("activity_") || item.kind === "comment_added")
                      ? { tab, activity: item.entity_id }
                      : { tab }
              }
              onClick={() => !item.read_at && onRead()}
              className="rounded-md border border-slate-300 px-2.5 py-1 text-sm font-medium text-brand-800 hover:bg-brand-50"
            >
              {t("notifications.open")}
            </Link>
          )}
          {["chat_mention", "chat_reported"].includes(item.kind) && (
            <Link
              to="/orgs/$orgId/discussion"
              params={{ orgId }}
              onClick={() => !item.read_at && onRead()}
              className="rounded-md border border-slate-300 px-2.5 py-1 text-sm font-medium text-brand-800 hover:bg-brand-50"
            >
              {t("notifications.open")}
            </Link>
          )}
          {!item.read_at && (
            <Button size="sm" variant="ghost" onClick={onRead}>
              {t("notifications.markRead")}
            </Button>
          )}
        </div>
      </div>
      {commenting && target && item.project_id && (
        <div className="mt-3 rounded-lg border border-slate-200 p-3 sm:ml-4">
          <CommentThread orgId={orgId} projectId={item.project_id} target={target} />
        </div>
      )}
    </li>
  );
}
