import { useQuery, useQueryClient } from "@tanstack/react-query";
import { liveQuery } from "dexie";
import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";

import { Icon } from "@/components/icons";
import { Button, Card, ErrorText, PageHeader } from "@/components/ui";
import { useCurrentOrg } from "@/features/orgs/useCurrentOrg";
import type { Project } from "@/lib/api";
import { hasFeature } from "@/lib/billing";
import { projectsQuery } from "@/lib/queries";
import { useOnline } from "@/lib/useOnline";

import { cacheDb, type PreparedProject } from "./offlineCache";
import { preparedKey, prepareProject } from "./prepare";

/** Au-delà d'un jour, on propose de mettre à jour avant de repartir. */
const FRESH_MS = 24 * 3600 * 1000;

function usePrepared(): Map<string, PreparedProject> {
  const [prepared, setPrepared] = useState(new Map<string, PreparedProject>());
  useEffect(() => {
    const subscription = liveQuery(() => cacheDb.prepared.toArray()).subscribe({
      next: (rows) => setPrepared(new Map(rows.map((row) => [row.key, row]))),
      error: () => undefined,
    });
    return () => subscription.unsubscribe();
  }, []);
  return prepared;
}

/** « Préparer ma sortie » : tout télécharger avant de quitter le réseau, et voir que c'est prêt. */
export function PreparePage() {
  const { t } = useTranslation();
  const { orgId } = useCurrentOrg();
  const online = useOnline();
  const projects = useQuery(projectsQuery(orgId));
  const prepared = usePrepared();
  const active = (projects.data ?? []).filter((p) => p.status !== "closed");
  return (
    <>
      <PageHeader title={t("agent.prepare.title")} description={t("agent.prepare.intro")} />
      {!online && (
        <p role="status" className="rounded-lg bg-mango-50 px-3 py-2 text-sm text-mango-700">
          {t("agent.prepare.offline")}
        </p>
      )}
      <ErrorText error={projects.error} />
      {projects.isPending && <p className="text-sm text-slate-500">{t("common.loading")}</p>}
      <ul className="space-y-4">
        {active.map((project) => (
          <PrepareRow
            key={project.id}
            orgId={orgId}
            project={project}
            online={online}
            prepared={prepared.get(preparedKey(project.id))}
          />
        ))}
      </ul>
    </>
  );
}

function PrepareRow({
  orgId,
  project,
  online,
  prepared,
}: {
  orgId: string;
  project: Project;
  online: boolean;
  prepared: PreparedProject | undefined;
}) {
  const { t, i18n } = useTranslation();
  const { org, me, role } = useCurrentOrg();
  const queryClient = useQueryClient();
  const [progress, setProgress] = useState<{ done: number; total: number } | null>(null);
  const [failed, setFailed] = useState(false);
  // Âge calculé à l'ouverture de l'écran : pas besoin de le suivre à la minute.
  const [now] = useState(Date.now);
  const fresh = !!prepared && now - prepared.at < FRESH_MS;

  const start = async () => {
    setFailed(false);
    setProgress({ done: 0, total: 1 });
    // Demande au téléphone de ne pas effacer ces données quand la place manque.
    void navigator.storage?.persist?.();
    try {
      await prepareProject(
        queryClient,
        {
          orgId,
          projectId: project.id,
          userId: me.id,
          role: role ?? undefined,
          withForms: hasFeature(org, "forms"),
        },
        (done, total) => setProgress({ done, total }),
      );
    } catch {
      setFailed(true);
    } finally {
      setProgress(null);
    }
  };

  return (
    <li>
      <Card>
        <p className="font-mono text-xs text-slate-500">{project.code}</p>
        <h2 className="font-display font-semibold text-slate-900">{project.title}</h2>
        {prepared ? (
          <div className="mt-2 flex gap-2 text-sm">
            <Icon
              name={fresh ? "check" : "clock"}
              className={`mt-0.5 size-4 shrink-0 ${fresh ? "text-brand-700" : "text-mango-700"}`}
            />
            <div>
              <p className={fresh ? "font-medium text-brand-800" : "font-medium text-mango-700"}>
                {t(fresh ? "agent.prepare.ready" : "agent.prepare.old", {
                  date: new Date(prepared.at).toLocaleString(i18n.language, {
                    dateStyle: "medium",
                    timeStyle: "short",
                  }),
                })}
              </p>
              <p className="mt-0.5 text-xs text-slate-600">
                {[
                  t("agent.prepare.activities", { count: prepared.activities }),
                  t("agent.prepare.forms", { count: prepared.forms }),
                  t("agent.prepare.tasks", { count: prepared.tasks }),
                  t("agent.prepare.indicators", { count: prepared.indicators }),
                ].join(" · ")}
              </p>
            </div>
          </div>
        ) : (
          <p className="mt-2 text-sm text-slate-600">{t("agent.prepare.never")}</p>
        )}
        {progress && (
          <div className="mt-3" role="status">
            <div className="h-1.5 overflow-hidden rounded-full bg-slate-100" aria-hidden="true">
              <div
                className="h-full rounded-full bg-brand-600 transition-[width]"
                style={{ width: `${(progress.done / progress.total) * 100}%` }}
              />
            </div>
            <p className="mt-1 text-xs text-slate-600">{t("agent.prepare.progress", progress)}</p>
          </div>
        )}
        {failed && (
          <p role="alert" className="mt-2 text-sm text-red-700">
            {t("agent.prepare.failed")}
          </p>
        )}
        <Button
          className="mt-3"
          variant={fresh ? "outline" : "primary"}
          disabled={!online || !!progress}
          onClick={() => void start()}
        >
          <Icon name="download" />
          {t(prepared ? "agent.prepare.update" : "agent.prepare.download")}
        </Button>
      </Card>
    </li>
  );
}
