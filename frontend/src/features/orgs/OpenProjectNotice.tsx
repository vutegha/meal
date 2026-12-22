import { Link } from "@tanstack/react-router";
import { useTranslation } from "react-i18next";

import { Icon } from "@/components/icons";
import { type OpenProject, setOpenProject } from "@/lib/openProject";

/** Bandeau des pages de l'espace quand un projet est ouvert : rappelle que la page ne montre
 * que ce projet, et permet de revenir à tous les projets. */
export function OpenProjectNotice({ orgId, project }: { orgId: string; project: OpenProject }) {
  const { t } = useTranslation();
  return (
    <div
      role="status"
      className="flex flex-wrap items-center gap-x-3 gap-y-2 rounded-xl border border-brand-100 bg-brand-50/60 px-4 py-2.5 text-sm text-brand-900"
    >
      <Icon name="folder" className="size-4 text-brand-700" />
      <span className="min-w-0 flex-1">
        {t("openProject.only")}{" "}
        <Link
          to="/orgs/$orgId/projects/$projectId"
          params={{ orgId, projectId: project.id }}
          search={{ tab: "dashboard" }}
          className="font-semibold underline-offset-2 hover:underline"
        >
          <span className="font-mono">{project.code}</span> · {project.title}
        </Link>
      </span>
      <button
        type="button"
        className="text-sm font-medium text-brand-700 hover:text-brand-900"
        onClick={() => setOpenProject(orgId, null)}
      >
        {t("openProject.showAll")}
      </button>
    </div>
  );
}

/** Rappel du projet ouvert dans le menu de l'espace, avec de quoi le fermer. */
export function OpenProjectBadge({ orgId, project }: { orgId: string; project: OpenProject }) {
  const { t } = useTranslation();
  return (
    <div className="rounded-xl border border-brand-100 bg-brand-50/60 px-3 py-2">
      <p className="text-[11px] font-semibold tracking-wider text-brand-700 uppercase">
        {t("openProject.label")}
      </p>
      <div className="mt-0.5 flex items-start gap-2">
        <Link
          to="/orgs/$orgId/projects/$projectId"
          params={{ orgId, projectId: project.id }}
          search={{ tab: "dashboard" }}
          className="min-w-0 flex-1 text-sm text-slate-800 hover:text-brand-800"
          title={project.title}
        >
          <span className="font-mono text-xs text-slate-600">{project.code}</span>
          <span className="block truncate font-medium">{project.title}</span>
        </Link>
        <button
          type="button"
          className="-mr-1 rounded p-1 text-slate-500 hover:bg-white hover:text-slate-800"
          aria-label={t("openProject.close")}
          title={t("openProject.close")}
          onClick={() => setOpenProject(orgId, null)}
        >
          <Icon name="close" className="size-3.5" />
        </button>
      </div>
    </div>
  );
}
