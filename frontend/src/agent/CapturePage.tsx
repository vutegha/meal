import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { useTranslation } from "react-i18next";

import { Icon } from "@/components/icons";
import { Card, ErrorText, PageHeader } from "@/components/ui";
import { useCurrentOrg } from "@/features/orgs/useCurrentOrg";
import { tabAccess } from "@/lib/access";
import { hasFeature } from "@/lib/billing";
import { canWriteTasks } from "@/lib/mentions";
import { projectsQuery } from "@/lib/queries";

import { AGENT_TABS, CAPTURE_TABS, TAB_ICONS } from "./tabs";

/** Écran propre à l'application, absent des adresses du site. */
const PREPARE: string = "/orgs/$orgId/preparer";

/** « Saisir » : un projet, puis ce que l'agent y enregistre. */
export function CapturePage() {
  const { t } = useTranslation();
  const { orgId, org, role } = useCurrentOrg();
  const projects = useQuery(projectsQuery(orgId));
  const active = (projects.data ?? []).filter((p) => p.status !== "closed");
  const allowed = AGENT_TABS.filter(
    (tab) => tabAccess(tab, role) && (tab !== "forms" || hasFeature(org, "forms")),
  );
  const capture = allowed.filter((tab) => CAPTURE_TABS.includes(tab));
  const consult = allowed.filter((tab) => !CAPTURE_TABS.includes(tab));

  return (
    <>
      <PageHeader title={t("agent.capture.title")} description={t("agent.capture.intro")} />
      {active.length > 0 && (
        <Link
          to={PREPARE}
          params={{ orgId }}
          className="flex min-h-14 items-center gap-3 rounded-xl border border-mango-100 bg-mango-50 px-4 py-3 active:bg-mango-100"
        >
          <Icon name="download" className="size-5 shrink-0 text-mango-700" />
          <span className="min-w-0 flex-1">
            <span className="block text-sm font-semibold text-slate-900">
              {t("agent.prepare.title")}
            </span>
            <span className="block text-xs text-slate-600">{t("agent.prepare.short")}</span>
          </span>
          <Icon name="chevronRight" className="size-4 shrink-0 text-slate-400" />
        </Link>
      )}
      <ErrorText error={projects.error} />
      {projects.isPending && <p className="text-sm text-slate-500">{t("common.loading")}</p>}
      {projects.data && active.length === 0 && (
        <Card>
          <p className="text-sm text-slate-600">{t("fieldHome.noProject")}</p>
        </Card>
      )}
      <ul className="space-y-4">
        {active.map((project) => (
          <li
            key={project.id}
            className="overflow-hidden rounded-xl border border-slate-200/80 bg-white"
          >
            <div className="px-4 pt-4">
              <p className="font-mono text-xs text-slate-500">{project.code}</p>
              <h2 className="font-display font-semibold text-slate-900">{project.title}</h2>
            </div>
            <div className="grid grid-cols-2 gap-2 p-4">
              {capture.map((tab) => (
                <Link
                  key={tab}
                  to="/orgs/$orgId/projects/$projectId"
                  params={{ orgId, projectId: project.id }}
                  search={{ tab }}
                  className="flex min-h-14 items-center gap-2.5 rounded-lg bg-brand-50 px-3 py-2 text-sm font-medium text-brand-800 active:bg-brand-100"
                >
                  <Icon name={TAB_ICONS[tab]} className="size-5 shrink-0 text-brand-700" />
                  {t(`agent.tabs.${tab}`)}
                </Link>
              ))}
              {canWriteTasks(role) && (
                <Link
                  to="/orgs/$orgId/projects/$projectId"
                  params={{ orgId, projectId: project.id }}
                  search={{ tab: "schedule" }}
                  className="flex min-h-14 items-center gap-2.5 rounded-lg bg-brand-50 px-3 py-2 text-sm font-medium text-brand-800 active:bg-brand-100"
                >
                  <Icon name="mic" className="size-5 shrink-0 text-brand-700" />
                  {t("agent.capture.record")}
                </Link>
              )}
            </div>
            <div className="flex border-t border-slate-100 text-sm">
              {consult.map((tab) => (
                <Link
                  key={tab}
                  to="/orgs/$orgId/projects/$projectId"
                  params={{ orgId, projectId: project.id }}
                  search={{ tab }}
                  className="flex min-h-11 flex-1 items-center justify-center gap-1.5 text-slate-600 active:bg-slate-50"
                >
                  <Icon name={TAB_ICONS[tab]} className="size-4 text-slate-400" />
                  {t(`agent.tabs.${tab}`)}
                </Link>
              ))}
            </div>
          </li>
        ))}
      </ul>
    </>
  );
}
