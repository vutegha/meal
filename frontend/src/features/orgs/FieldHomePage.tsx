import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";

import { Card, ErrorText } from "@/components/ui";
import type { ProjectTab } from "@/features/projects/tabs";
import { StatusBadge } from "@/features/projects/StatusBadge";
import { tabAccess } from "@/lib/access";
import { hasFeature } from "@/lib/billing";
import { countPending } from "@/lib/outbox";
import { useOpenProject } from "@/lib/openProject";
import { projectsQuery } from "@/lib/queries";
import { useOnline } from "@/lib/useOnline";

import { useCurrentOrg } from "./useCurrentOrg";
import { OpenProjectNotice } from "./OpenProjectNotice";

/** Raccourcis de saisie proposés pour chaque projet, dans l'ordre d'usage sur le terrain. */
const SHORTCUTS: ProjectTab[] = ["execution", "forms", "indicators", "feedback"];

/** Accueil de l'agent de terrain : ses projets et, pour chacun, ce qu'il peut saisir. */
export function FieldHomePage() {
  const { t } = useTranslation();
  const { orgId, org, me, role } = useCurrentOrg();
  const online = useOnline();
  const projects = useQuery(projectsQuery(orgId));
  const [pending, setPending] = useState<number | null>(null);

  useEffect(() => {
    let alive = true;
    const refresh = () =>
      countPending()
        .then((n) => alive && setPending(n))
        .catch(() => alive && setPending(null));
    void refresh();
    const timer = window.setInterval(refresh, 5000);
    return () => {
      alive = false;
      window.clearInterval(timer);
    };
  }, []);

  const shortcuts = SHORTCUTS.filter(
    (tab) => tabAccess(tab, role) && (tab !== "forms" || hasFeature(org, "forms")),
  );
  const open = useOpenProject(orgId);
  const active = (projects.data ?? []).filter(
    (p) => p.status !== "closed" && (!open || p.id === open.id),
  );

  return (
    <>
      <Card>
        <p className="text-xs font-semibold tracking-wide text-brand-700 uppercase">
          {t("fieldHome.eyebrow")}
        </p>
        <h1 className="mt-1 text-2xl font-bold tracking-tight text-slate-900">
          {t("fieldHome.title", { name: me.full_name.split(" ")[0] })}
        </h1>
        <p className="mt-1 max-w-2xl text-sm text-slate-600">{t("fieldHome.intro")}</p>
        <div className="mt-4 flex flex-wrap gap-3 text-sm">
          <span
            role="status"
            className={`rounded-md px-3 py-1.5 font-medium ${
              pending ? "bg-amber-50 text-amber-800" : "bg-brand-50 text-brand-800"
            }`}
          >
            {pending === null
              ? t("fieldHome.pendingUnknown")
              : pending === 0
                ? t("fieldHome.allSent")
                : t(online ? "fieldHome.pendingOnline" : "fieldHome.pendingOffline", {
                    count: pending,
                  })}
          </span>
        </div>
      </Card>

      {open && <OpenProjectNotice orgId={orgId} project={open} />}
      <ErrorText error={projects.error} />
      {projects.isPending && <p className="text-sm text-slate-500">{t("common.loading")}</p>}
      {projects.data && active.length === 0 && (
        <Card>
          <p className="text-sm text-slate-600">{t("fieldHome.noProject")}</p>
        </Card>
      )}
      <ul className="grid gap-4 sm:grid-cols-2">
        {active.map((p) => (
          <li key={p.id} className="rounded-xl border border-slate-200 bg-white p-4">
            <div className="flex items-start justify-between gap-2">
              <div className="min-w-0">
                <p className="font-mono text-xs text-slate-500">{p.code}</p>
                <Link
                  to="/orgs/$orgId/projects/$projectId"
                  params={{ orgId, projectId: p.id }}
                  search={{ tab: "dashboard" }}
                  className="font-display font-semibold text-slate-900 hover:text-brand-700"
                >
                  {p.title}
                </Link>
              </div>
              <StatusBadge status={p.status} />
            </div>
            <div className="mt-3 flex flex-wrap gap-2">
              {shortcuts.map((tab) => (
                <Link
                  key={tab}
                  to="/orgs/$orgId/projects/$projectId"
                  params={{ orgId, projectId: p.id }}
                  search={{ tab }}
                  className="rounded-md bg-brand-700 px-3 py-1.5 text-sm font-medium text-white hover:bg-brand-800"
                >
                  {t(`fieldHome.shortcuts.${tab}`)}
                </Link>
              ))}
            </div>
          </li>
        ))}
      </ul>
    </>
  );
}
