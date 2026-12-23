import { useQuery } from "@tanstack/react-query";
import { Link, useParams, useSearch } from "@tanstack/react-router";
import { lazy, Suspense } from "react";
import { useTranslation } from "react-i18next";

import { Icon } from "@/components/icons";
import { ErrorText } from "@/components/ui";
import { FeatureGate } from "@/features/orgs/FeatureGate";
import { useCurrentOrg } from "@/features/orgs/useCurrentOrg";
import { tabAccess } from "@/lib/access";
import { projectQuery } from "@/lib/queries";

import { isAgentTab } from "./tabs";
import { WebOnly } from "./WebOnly";

const ExecutionTab = lazy(() =>
  import("@/features/projects/ExecutionTab").then((m) => ({ default: m.ExecutionTab })),
);
const FeedbackTab = lazy(() =>
  import("@/features/projects/FeedbackTab").then((m) => ({ default: m.FeedbackTab })),
);
const FormsTab = lazy(() =>
  import("@/features/projects/FormsTab").then((m) => ({ default: m.FormsTab })),
);
const IndicatorsTab = lazy(() =>
  import("@/features/projects/IndicatorsTab").then((m) => ({ default: m.IndicatorsTab })),
);
const ScheduleTab = lazy(() =>
  import("@/features/projects/ScheduleTab").then((m) => ({ default: m.ScheduleTab })),
);
const TasksTab = lazy(() =>
  import("@/features/projects/TasksTab").then((m) => ({ default: m.TasksTab })),
);

/** Un écran d'un projet : une seule tâche à la fois, sans le menu complet du site. */
export function AgentProjectPage() {
  const { t } = useTranslation();
  const { orgId, projectId } = useParams({ from: "/orgs/$orgId/projects/$projectId" });
  const { tab } = useSearch({ from: "/orgs/$orgId/projects/$projectId" });
  const { role } = useCurrentOrg();
  const project = useQuery(projectQuery(orgId, projectId));

  if (project.isPending) return <p className="text-sm text-slate-500">{t("common.loading")}</p>;
  if (!project.data) return <ErrorText error={project.error} />;
  const p = project.data;
  const shown = isAgentTab(tab) && !!tabAccess(tab, role);

  return (
    <>
      <div>
        <Link
          to="/orgs/$orgId/saisies"
          params={{ orgId }}
          className="-ml-1 inline-flex min-h-11 items-center gap-1 pr-3 text-sm font-medium text-slate-600"
        >
          <Icon name="chevronRight" className="size-4 rotate-180" />
          {t("agent.capture.title")}
        </Link>
        <p className="font-mono text-xs text-slate-500">{p.code}</p>
        <h1 className="text-xl font-bold tracking-tight text-slate-900">
          {shown ? t(`agent.tabs.${tab}`) : p.title}
        </h1>
        {shown && <p className="mt-0.5 text-sm text-slate-600">{p.title}</p>}
      </div>
      <Suspense fallback={<p className="text-sm text-slate-500">{t("common.loading")}</p>}>
        {!shown && <WebOnly />}
        {shown && tab === "execution" && <ExecutionTab orgId={orgId} project={p} />}
        {shown && tab === "forms" && (
          <FeatureGate feature="forms">
            <FormsTab orgId={orgId} projectId={projectId} />
          </FeatureGate>
        )}
        {shown && tab === "indicators" && <IndicatorsTab orgId={orgId} projectId={projectId} />}
        {shown && tab === "feedback" && <FeedbackTab orgId={orgId} projectId={projectId} />}
        {shown && tab === "schedule" && <ScheduleTab orgId={orgId} project={p} />}
        {shown && tab === "tasks" && <TasksTab orgId={orgId} project={p} />}
      </Suspense>
    </>
  );
}
