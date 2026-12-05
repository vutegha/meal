import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { useTranslation } from "react-i18next";

import { Button, Card, ErrorText } from "@/components/ui";
import { PROJECT_TABS, type ProjectTab } from "@/features/projects/tabs";
import { type DayItem, myDayApi, projectsApi, type TaskStatus } from "@/lib/api";
import { pageAccess } from "@/lib/access";
import { myDayQuery } from "@/lib/queries";
import { cn } from "@/lib/utils";

import { useCurrentOrg } from "./useCurrentOrg";

const GROUPS = ["overdue", "today", "soon"] as const;

/** Action rapide proposée sur la ligne, en plus du lien vers l'onglet du projet. */
const QUICK: Partial<Record<DayItem["kind"], TaskStatus>> = {
  activity_start: "in_progress",
  activity_finish: "done",
  activity_overdue: "done",
};

/** « Ma journée » : ce que Tracéo propose à la personne de faire, le plus pressant d'abord. */
export function MyDayPage() {
  const { t, i18n } = useTranslation();
  const { orgId, me, role } = useCurrentOrg();
  const queryClient = useQueryClient();
  const day = useQuery(myDayQuery(orgId));
  const refresh = () => queryClient.invalidateQueries({ queryKey: myDayQuery(orgId).queryKey });
  const snooze = useMutation({
    mutationFn: (key: string) => myDayApi.snooze(orgId, key),
    onSuccess: refresh,
  });
  const progress = useMutation({
    mutationFn: (item: DayItem) =>
      projectsApi.updateProgress(orgId, item.project_id, item.entity_id!, QUICK[item.kind]!),
    onSuccess: refresh,
  });
  const items = day.data?.items ?? [];
  const longDate = day.data
    ? new Date(`${day.data.today}T12:00:00`).toLocaleDateString(i18n.language, {
        weekday: "long",
        day: "numeric",
        month: "long",
      })
    : "";

  return (
    <>
      <Card>
        <p className="text-xs font-semibold tracking-wide text-brand-700 uppercase">{longDate}</p>
        <h1 className="mt-1 text-2xl font-bold tracking-tight text-slate-900">
          {t("myDay.title", { name: me.full_name.split(" ")[0] })}
        </h1>
        <p className="mt-1 max-w-2xl text-sm text-slate-600">
          {day.data && items.length > 0
            ? t("myDay.intro", { count: items.length })
            : t("myDay.introEmpty")}
        </p>
        {pageAccess("fieldHome", role) && (
          <Link
            to="/orgs/$orgId/saisies"
            params={{ orgId }}
            className="mt-3 inline-block rounded-md bg-brand-700 px-3 py-1.5 text-sm font-medium text-white hover:bg-brand-800"
          >
            {t("myDay.toFieldHome")}
          </Link>
        )}
      </Card>

      <ErrorText error={day.error ?? snooze.error ?? progress.error} />
      {day.isPending && <p className="text-sm text-slate-500">{t("common.loading")}</p>}
      {day.data && items.length === 0 && (
        <Card>
          <p className="text-sm text-slate-600">{t("myDay.empty")}</p>
        </Card>
      )}
      {GROUPS.map((group) => {
        const list = items.filter((i) => i.urgency === group);
        if (list.length === 0) return null;
        return (
          <Card key={group} title={t(`myDay.groups.${group}`, { count: list.length })}>
            <ul className="divide-y divide-slate-100">
              {list.map((item) => (
                <DayRow
                  key={item.key}
                  orgId={orgId}
                  item={item}
                  busy={snooze.isPending || progress.isPending}
                  onSnooze={() => snooze.mutate(item.key)}
                  onQuick={QUICK[item.kind] ? () => progress.mutate(item) : undefined}
                />
              ))}
            </ul>
          </Card>
        );
      })}
      {day.data && day.data.snoozed > 0 && (
        <p className="text-xs text-slate-500">
          {t("myDay.snoozedCount", { count: day.data.snoozed })}
        </p>
      )}
    </>
  );
}

function DayRow({
  orgId,
  item,
  busy,
  onSnooze,
  onQuick,
}: {
  orgId: string;
  item: DayItem;
  busy: boolean;
  onSnooze: () => void;
  onQuick?: () => void;
}) {
  const { t, i18n } = useTranslation();
  const tab = PROJECT_TABS.includes(item.tab as ProjectTab) ? (item.tab as ProjectTab) : undefined;
  const date = item.due
    ? new Date(`${item.due}T12:00:00`).toLocaleDateString(i18n.language, { dateStyle: "medium" })
    : "";
  return (
    <li className="flex flex-col gap-2 py-3 sm:flex-row sm:items-center">
      <div className="min-w-0 flex-1">
        <p className="text-sm text-slate-900">
          {t(`myDay.kinds.${item.kind}`, { label: item.label, date })}
        </p>
        <p className="mt-0.5 text-xs text-slate-500">
          <span className="font-mono">{item.project_code}</span> · {item.project_title}
        </p>
      </div>
      <div className="flex shrink-0 flex-wrap gap-2">
        {onQuick && (
          <Button size="sm" disabled={busy} onClick={onQuick}>
            {t(`myDay.quick.${item.kind}`)}
          </Button>
        )}
        {tab && (
          <Link
            to="/orgs/$orgId/projects/$projectId"
            params={{ orgId, projectId: item.project_id }}
            search={{ tab }}
            className={cn(
              "rounded-md border border-slate-300 px-2.5 py-1 text-sm font-medium text-brand-800 hover:bg-brand-50",
            )}
          >
            {t("myDay.open")}
          </Link>
        )}
        <Button size="sm" variant="ghost" disabled={busy} onClick={onSnooze}>
          {t("myDay.snooze")}
        </Button>
      </div>
    </li>
  );
}
