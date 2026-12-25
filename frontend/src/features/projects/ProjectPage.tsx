import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate, useParams, useSearch } from "@tanstack/react-router";
import { lazy, Suspense, useEffect, useState } from "react";
import { useTranslation } from "react-i18next";

import { Icon } from "@/components/icons";
import { Button, Card, ErrorText } from "@/components/ui";
import { Button as BaseButton } from "@/components/ui/button";
import { controlClass } from "@/components/ui/input";
import { download, projectsApi } from "@/lib/api";
import { FeatureGate } from "@/features/orgs/FeatureGate";
import { NotForRole } from "@/features/orgs/RoleGate";
import { useCurrentOrg } from "@/features/orgs/useCurrentOrg";
import { tabAccess } from "@/lib/access";
import { hasFeature } from "@/lib/billing";
import { setOpenProject } from "@/lib/openProject";
import { permissions } from "@/lib/permissions";
import { projectKey, projectQuery } from "@/lib/queries";

import { type ProjectDates, ProjectDatesFields } from "./ProjectDatesFields";
import { ProjectLogos } from "./ProjectLogos";
import { ProjectTeam } from "./ProjectTeam";
import { StatusBadge } from "./StatusBadge";
import { type ProjectTab, TAB_FEATURES, TAB_GROUPS } from "./tabs";

// Onglets chargés à la demande : ouvrir un projet ne télécharge que l'onglet affiché.
const BudgetTab = lazy(() => import("./BudgetTab").then((m) => ({ default: m.BudgetTab })));
const DashboardTab = lazy(() =>
  import("./DashboardTab").then((m) => ({ default: m.DashboardTab })),
);
const DocumentsTab = lazy(() =>
  import("./DocumentsTab").then((m) => ({ default: m.DocumentsTab })),
);
const ExecutionTab = lazy(() =>
  import("./ExecutionTab").then((m) => ({ default: m.ExecutionTab })),
);
const FeedbackTab = lazy(() => import("./FeedbackTab").then((m) => ({ default: m.FeedbackTab })));
const FormsTab = lazy(() => import("./FormsTab").then((m) => ({ default: m.FormsTab })));
const MapsTab = lazy(() => import("./MapsTab").then((m) => ({ default: m.MapsTab })));
const IndicatorsTab = lazy(() =>
  import("./IndicatorsTab").then((m) => ({ default: m.IndicatorsTab })),
);
const LessonsTab = lazy(() => import("./LessonsTab").then((m) => ({ default: m.LessonsTab })));
const LogframeTab = lazy(() => import("./LogframeTab").then((m) => ({ default: m.LogframeTab })));
const MealPlanTab = lazy(() => import("./MealPlanTab").then((m) => ({ default: m.MealPlanTab })));
const PeriodicTab = lazy(() => import("./PeriodicTab").then((m) => ({ default: m.PeriodicTab })));
const ScheduleTab = lazy(() => import("./ScheduleTab").then((m) => ({ default: m.ScheduleTab })));
const TimesheetPage = lazy(() =>
  import("@/features/orgs/TimesheetPage").then((m) => ({ default: m.TimesheetPage })),
);
const TasksTab = lazy(() => import("./TasksTab").then((m) => ({ default: m.TasksTab })));
const TorTab = lazy(() => import("./TorTab").then((m) => ({ default: m.TorTab })));

export function ProjectPage() {
  const { t, i18n } = useTranslation();
  const navigate = useNavigate();
  const { orgId, projectId } = useParams({ from: "/orgs/$orgId/projects/$projectId" });
  const { tab } = useSearch({ from: "/orgs/$orgId/projects/$projectId" });
  const project = useQuery(projectQuery(orgId, projectId));
  const projectCode = project.data?.code;
  const projectTitle = project.data?.title;
  useEffect(() => {
    if (projectCode) document.title = `${projectCode} · Trasséo`;
  }, [projectCode]);
  // Le projet ouvert devient le contexte des pages de l'espace (sauf le tableau de bord).
  useEffect(() => {
    if (projectCode !== undefined && projectTitle !== undefined)
      setOpenProject(orgId, { id: projectId, code: projectCode, title: projectTitle });
  }, [orgId, projectId, projectCode, projectTitle]);
  const { org, role } = useCurrentOrg();
  const queryClient = useQueryClient();
  // Un projet ne se supprime pas : il s'archive (lecture seule) et se désarchive.
  const archive = useMutation({
    mutationFn: (archived: boolean) =>
      archived ? projectsApi.unarchive(orgId, projectId) : projectsApi.archive(orgId, projectId),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["orgs", orgId, "projects"] }),
  });
  // Début, durée et fin : la fin se recalcule depuis la durée (formulaire sous l'en-tête).
  const [dates, setDates] = useState<ProjectDates | null>(null);
  const saveDates = useMutation({
    mutationFn: (body: ProjectDates) =>
      projectsApi.update(orgId, projectId, {
        start_date: body.start_date || null,
        end_date: body.end_date || null,
      }),
    onSuccess: async (updated) => {
      queryClient.setQueryData(projectKey(orgId, projectId), updated);
      setDates(null);
      await queryClient.invalidateQueries({ queryKey: ["orgs", orgId, "projects"] });
    },
  });
  const locked = (key: keyof typeof TAB_FEATURES) => {
    const feature = TAB_FEATURES[key];
    return !!feature && !!org && !hasFeature(org, feature);
  };
  const exportFile = useMutation({
    mutationFn: (format: "xlsx" | "pdf" | "docx") =>
      download(
        format === "xlsx"
          ? projectsApi.exportPath(orgId, projectId)
          : projectsApi.documentPath(orgId, projectId, format),
        `cadre-logique-${project.data?.code ?? "projet"}.${format}`,
      ),
  });

  if (project.isPending) return <p className="text-sm text-slate-500">{t("common.loading")}</p>;
  if (!project.data) return <ErrorText error={project.error} />;
  const p = project.data;
  // Les exports du cadre logique et du budget ne concernent que ceux qui consultent la planification.
  const exportable = !!tabAccess("logframe", role) || permissions.editBudget(role);
  const dateFormat = new Intl.DateTimeFormat(i18n.language, { dateStyle: "medium" });

  const archivedNotice = p.archived_at && (
    <p
      role="status"
      className="rounded-md bg-amber-50 px-3 py-2 text-sm text-amber-900 ring-1 ring-amber-200"
    >
      {t("projects.archivedNotice", { date: dateFormat.format(new Date(p.archived_at)) })}
    </p>
  );

  return (
    <>
      {tab === "dashboard" ? (
        <Link
          to="/orgs/$orgId"
          params={{ orgId }}
          search={{ projets: true }}
          className="inline-flex items-center gap-1 text-sm font-medium text-slate-500 hover:text-brand-700"
        >
          <Icon name="chevronRight" className="size-3.5 rotate-180" />
          {t("projects.back")}
        </Link>
      ) : (
        <Link
          to="/orgs/$orgId/projects/$projectId"
          params={{ orgId, projectId }}
          search={{ tab: "dashboard" }}
          className="inline-flex items-center gap-1 text-sm font-medium text-slate-500 hover:text-brand-700"
        >
          <Icon name="chevronRight" className="size-3.5 rotate-180" />
          <span className="font-mono">{p.code}</span> · {p.title}
        </Link>
      )}
      {/* La fiche du projet et ses réglages n'existent que sur la page du projet. */}
      {tab !== "dashboard" ? (
        <>
          <h1 className="sr-only">{p.title}</h1>
          {archivedNotice}
        </>
      ) : (
        <Card>
          <div className="flex flex-wrap items-start gap-3">
            <div className="min-w-0 basis-full sm:basis-auto sm:flex-1">
              <p className="font-mono text-xs text-slate-500">{p.code}</p>
              <h1 className="text-2xl font-bold tracking-tight text-slate-900">{p.title}</h1>
              <p className="mt-1 text-sm text-slate-600">
                {[
                  p.donor,
                  p.currency,
                  p.start_date && p.end_date
                    ? `${dateFormat.format(new Date(p.start_date))} – ${dateFormat.format(new Date(p.end_date))}`
                    : null,
                  p.zones.join(", "),
                ]
                  .filter(Boolean)
                  .join(" · ")}
              </p>
            </div>
            <StatusBadge status={p.status} />
            {permissions.manageProjects(role) && !p.archived_at && (
              <BaseButton
                variant="outline"
                size="sm"
                aria-expanded={!!dates}
                onClick={() =>
                  setDates(
                    dates ? null : { start_date: p.start_date ?? "", end_date: p.end_date ?? "" },
                  )
                }
              >
                <Icon name="calendar" className="size-3.5" />
                {t("projects.editDates")}
              </BaseButton>
            )}
            {permissions.manageProjects(role) && (
              <BaseButton
                variant="outline"
                size="sm"
                disabled={archive.isPending}
                onClick={() => {
                  if (p.archived_at || window.confirm(t("projects.archiveConfirm")))
                    archive.mutate(!!p.archived_at);
                }}
              >
                <Icon name="folder" className="size-3.5" />
                {t(p.archived_at ? "projects.unarchive" : "projects.archive")}
              </BaseButton>
            )}
            {exportable && (
              <div className="flex flex-wrap gap-2">
                <BaseButton
                  variant="outline"
                  size="sm"
                  onClick={() => exportFile.mutate("xlsx")}
                  disabled={exportFile.isPending}
                >
                  <Icon name="download" className="size-3.5" />
                  {t("projects.export")}
                </BaseButton>
                <BaseButton
                  variant="outline"
                  size="sm"
                  onClick={() => exportFile.mutate("pdf")}
                  disabled={exportFile.isPending}
                >
                  <Icon name="download" className="size-3.5" />
                  PDF
                </BaseButton>
                <BaseButton
                  variant="outline"
                  size="sm"
                  onClick={() => exportFile.mutate("docx")}
                  disabled={exportFile.isPending}
                >
                  <Icon name="download" className="size-3.5" />
                  Word
                </BaseButton>
              </div>
            )}
          </div>
          {dates && (
            <form
              className="mt-4 space-y-3 border-t border-slate-200 pt-4"
              onSubmit={(event) => {
                event.preventDefault();
                saveDates.mutate(dates);
              }}
            >
              <ProjectDatesFields value={dates} onChange={setDates} />
              <div className="flex gap-2">
                <Button type="submit" disabled={saveDates.isPending}>
                  {t("common.save")}
                </Button>
                <Button type="button" variant="ghost" onClick={() => setDates(null)}>
                  {t("common.cancel")}
                </Button>
              </div>
              <ErrorText error={saveDates.error} />
            </form>
          )}
          {archivedNotice}
          <ErrorText error={exportFile.error ?? archive.error} />
        </Card>
      )}

      <div className="flex flex-col gap-4 md:flex-row md:items-start md:gap-6">
        {/* Téléphone : une liste déroulante groupée plutôt qu'une bande d'onglets qui défile
            hors de l'écran (plus de dix onglets, la plupart invisibles). */}
        <select
          aria-label={p.title}
          className={`${controlClass} font-medium md:hidden`}
          value={tab}
          onChange={(e) => navigate({ to: ".", search: { tab: e.target.value as ProjectTab } })}
        >
          {TAB_GROUPS.map((group) => {
            const tabs = group.tabs.filter((key) => tabAccess(key, role));
            if (tabs.length === 0) return null;
            return (
              <optgroup key={group.key} label={t(`projects.tabGroups.${group.key}`)}>
                {tabs.map((key) => (
                  <option key={key} value={key}>
                    {t(`projects.tabs.${key}`)}
                    {locked(key) ? " 🔒" : ""}
                  </option>
                ))}
              </optgroup>
            );
          })}
        </select>
        <nav
          className="hidden md:sticky md:top-4 md:mx-0 md:w-56 md:shrink-0 md:overflow-visible md:block md:px-0"
          aria-label={p.title}
        >
          <div className="flex gap-1 whitespace-nowrap md:flex-col md:gap-4 md:whitespace-normal md:rounded-xl md:border md:border-slate-200/80 md:bg-white md:p-2 md:shadow-[0_1px_2px_rgba(23,36,42,0.04)]">
            {TAB_GROUPS.map((group) => ({
              ...group,
              tabs: group.tabs.filter((key) => tabAccess(key, role)),
            }))
              .filter((group) => group.tabs.length > 0)
              .map((group) => (
                <div key={group.key} className="flex gap-1 md:flex-col md:gap-0.5">
                  <p className="hidden px-3 pt-1 pb-1 text-[11px] font-semibold tracking-wide text-slate-400 uppercase md:block">
                    {t(`projects.tabGroups.${group.key}`)}
                  </p>
                  {group.tabs.map((key) => (
                    <button
                      key={key}
                      onClick={() => navigate({ to: ".", search: { tab: key } })}
                      aria-current={tab === key ? "page" : undefined}
                      className={`rounded-lg px-3 py-2 text-left text-sm font-medium transition-colors ${
                        tab === key
                          ? "bg-brand-50 text-brand-800 ring-1 ring-brand-100"
                          : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"
                      }`}
                    >
                      {t(`projects.tabs.${key}`)}
                      {tabAccess(key, role) === "entry" && (
                        <span className="ml-1.5 text-[10px] font-semibold tracking-wide text-mango-700 uppercase">
                          {t("access.entry")}
                        </span>
                      )}
                      {locked(key) && (
                        <span className="ml-1.5 text-xs" title={t("billing.locked.tab")}>
                          🔒
                        </span>
                      )}
                    </button>
                  ))}
                </div>
              ))}
          </div>
        </nav>

        <div className="min-w-0 flex-1 space-y-6">
          <Suspense fallback={<p className="text-sm text-slate-500">{t("common.loading")}</p>}>
            {!tabAccess(tab, role) ? (
              <NotForRole orgId={orgId} />
            ) : (
              <>
                {tab === "dashboard" && (
                  <>
                    <DashboardTab orgId={orgId} project={p} />
                    <ProjectTeam orgId={orgId} projectId={projectId} />
                    <ProjectLogos
                      orgId={orgId}
                      projectId={projectId}
                      canEdit={permissions.plan(role)}
                    />
                  </>
                )}
                {tab === "tasks" && <TasksTab orgId={orgId} project={p} />}
                {tab === "timesheet" && <TimesheetPage projectId={projectId} />}
                {tab === "logframe" && <LogframeTab orgId={orgId} projectId={projectId} />}
                {tab === "schedule" && <ScheduleTab orgId={orgId} project={p} />}
                {tab === "mealPlan" && <MealPlanTab orgId={orgId} project={p} />}
                {tab === "budget" && <BudgetTab orgId={orgId} project={p} />}
                {tab === "indicators" && <IndicatorsTab orgId={orgId} projectId={projectId} />}
                {tab === "tor" && <TorTab orgId={orgId} project={p} />}
                {tab === "execution" && <ExecutionTab orgId={orgId} project={p} />}
                {tab === "forms" && (
                  <FeatureGate feature="forms">
                    <FormsTab orgId={orgId} projectId={projectId} />
                  </FeatureGate>
                )}
                {tab === "maps" && (
                  <FeatureGate feature="forms">
                    <MapsTab orgId={orgId} project={p} />
                  </FeatureGate>
                )}
                {tab === "reports" && (
                  <FeatureGate feature="periodic_reports">
                    <PeriodicTab project={p} />
                  </FeatureGate>
                )}
                {tab === "feedback" && <FeedbackTab orgId={orgId} projectId={projectId} />}
                {tab === "lessons" && <LessonsTab orgId={orgId} projectId={projectId} />}
                {tab === "documents" && <DocumentsTab orgId={orgId} project={p} />}
              </>
            )}
          </Suspense>
        </div>
      </div>
    </>
  );
}
