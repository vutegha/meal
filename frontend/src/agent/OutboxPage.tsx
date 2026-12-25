import { useQuery, useQueryClient } from "@tanstack/react-query";
import { lazy, Suspense, useState } from "react";
import { useTranslation } from "react-i18next";

import { Icon, type IconName } from "@/components/icons";
import { Badge, Button, Card, PageHeader } from "@/components/ui";
import { useCurrentOrg } from "@/features/orgs/useCurrentOrg";
import {
  discard,
  type OutboxKind,
  type OutboxItem,
  retry,
  syncOutbox,
  useOutbox,
} from "@/lib/outbox";
import { projectsQuery } from "@/lib/queries";
import { useOnline } from "@/lib/useOnline";

const CorrectEntry = lazy(() =>
  import("./CorrectEntry").then((m) => ({ default: m.CorrectEntry })),
);

/** Un avancement se choisit à nouveau sur la fiche de l'activité ; une pièce refusée se remplace. */
const canCorrect = (item: OutboxItem) =>
  !["progress", "evidence", "recordings"].includes(item.kind);

const ICONS: Record<OutboxKind, IconName> = {
  executions: "play",
  evidence: "folder",
  feedback: "comment",
  submissions: "clipboard",
  comment: "comment",
  task: "check",
  progress: "calendar",
  value: "chart",
  attendance: "users",
  recordings: "mic",
};

/** « Envois » : ce qui attend le réseau et ce que le serveur a refusé, tous projets confondus. */
export function OutboxPage() {
  const { t, i18n } = useTranslation();
  const { orgId } = useCurrentOrg();
  const online = useOnline();
  const queryClient = useQueryClient();
  const items = useOutbox();
  const projects = useQuery(projectsQuery(orgId));
  const [sending, setSending] = useState(false);
  const [correcting, setCorrecting] = useState<OutboxItem | null>(null);
  const codes = new Map((projects.data ?? []).map((p) => [p.id, p.code]));
  const refused = (items ?? []).filter((i) => i.error);
  const waiting = (items ?? []).filter((i) => !i.error);
  const date = (value: number) =>
    new Date(value).toLocaleString(i18n.language, { dateStyle: "medium", timeStyle: "short" });

  const send = async () => {
    setSending(true);
    try {
      const result = await syncOutbox();
      if (result.sent) await queryClient.invalidateQueries({ queryKey: ["orgs"] });
    } finally {
      setSending(false);
    }
  };

  const row = (item: OutboxItem) => (
    <li key={item.id} className="flex gap-3 py-3">
      <Icon name={ICONS[item.kind]} className="mt-0.5 size-5 shrink-0 text-slate-400" />
      <div className="min-w-0 flex-1">
        <p className="text-sm font-medium text-slate-900">
          {t(`agent.outbox.kinds.${item.kind}`)}
          {item.label && <span className="font-normal text-slate-600"> · {item.label}</span>}
        </p>
        <p className="mt-0.5 text-xs text-slate-500">
          {codes.get(item.projectId) && (
            <span className="font-mono">{codes.get(item.projectId)} · </span>
          )}
          {date(item.createdAt)}
        </p>
        {item.error && (
          <>
            <p className="mt-1 text-sm text-red-700">{item.error}</p>
            <div className="mt-2 flex flex-wrap gap-2">
              {canCorrect(item) && (
                <Button size="sm" onClick={() => setCorrecting(item)}>
                  <Icon name="pen" className="size-3.5" />
                  {t("agent.outbox.correct")}
                </Button>
              )}
              <Button
                size="sm"
                variant="outline"
                onClick={async () => {
                  await retry(item.table, item.id);
                  await send();
                }}
              >
                {t("agent.outbox.retry")}
              </Button>
              <Button
                size="sm"
                variant="ghost"
                onClick={() => {
                  if (window.confirm(t("agent.outbox.discardConfirm")))
                    void discard(item.table, item.id);
                }}
              >
                {t("execution.discard")}
              </Button>
            </div>
          </>
        )}
      </div>
      {!item.error && (
        <Badge className="h-fit shrink-0 whitespace-nowrap">{t("agent.outbox.waiting")}</Badge>
      )}
    </li>
  );

  if (correcting)
    return (
      <>
        <PageHeader
          title={t("agent.outbox.correctTitle")}
          description={t(`agent.outbox.kinds.${correcting.kind}`)}
        />
        {correcting.error && (
          <p role="alert" className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-800">
            {correcting.error}
          </p>
        )}
        <Card>
          <Suspense fallback={<p className="text-sm text-slate-500">{t("common.loading")}</p>}>
            <CorrectEntry item={correcting} onDone={() => setCorrecting(null)} />
          </Suspense>
        </Card>
      </>
    );

  return (
    <>
      <PageHeader title={t("agent.nav.outbox")} description={t("agent.outbox.intro")} />
      {items === null && <p className="text-sm text-slate-500">{t("common.loading")}</p>}
      {items?.length === 0 && (
        <Card>
          <div className="flex items-center gap-3">
            <Icon name="check" className="size-6 text-brand-700" />
            <p className="text-sm text-slate-700">{t("fieldHome.allSent")}</p>
          </div>
        </Card>
      )}
      {refused.length > 0 && (
        <Card title={t("agent.outbox.refused", { count: refused.length })}>
          <ul className="-my-1 divide-y divide-slate-100">{refused.map(row)}</ul>
        </Card>
      )}
      {waiting.length > 0 && (
        <Card title={t("agent.outbox.pending", { count: waiting.length })}>
          <ul className="-my-1 divide-y divide-slate-100">{waiting.map(row)}</ul>
          <div className="mt-4">
            {online ? (
              <Button onClick={() => void send()} disabled={sending}>
                {t(sending ? "agent.outbox.sending" : "execution.syncNow")}
              </Button>
            ) : (
              <p className="text-sm text-mango-700">{t("agent.outbox.offline")}</p>
            )}
          </div>
        </Card>
      )}
    </>
  );
}
