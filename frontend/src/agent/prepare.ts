import type { QueryClient } from "@tanstack/react-query";

import { tabAccess } from "@/lib/access";
import {
  ApiError,
  type CollectionForm,
  type Indicator,
  type LogframeNode,
  type ProjectTask,
  type Role,
} from "@/lib/api";
import { flattenTree } from "@/lib/format";
import {
  commentsQuery,
  executionsQuery,
  executionsSummaryQuery,
  formQuery,
  formsQuery,
  indicatorsQuery,
  logframeQuery,
  myActivitiesQuery,
  myDayQuery,
  myTasksQuery,
  peopleQuery,
  projectQuery,
  projectsQuery,
  recordingsQuery,
  tasksQuery,
  teamQuery,
} from "@/lib/queries";
import { tokenStore } from "@/lib/tokens";

import { cacheDb, downloading, type PreparedProject } from "./offlineCache";
import { AGENT_TABS } from "./tabs";

export const isActivity = (node: LogframeNode) =>
  node.level === "activity" || node.level === "sub_activity";

/** Lectures en même temps : assez pour aller vite, pas assez pour étouffer un réseau faible. */
const PARALLEL = 4;

export const preparedKey = (projectId: string) => `${tokenStore.userId() ?? ""}|${projectId}`;

/**
 * Télécharge ce que les écrans de l'agent lisent pour un projet : fiches, équipe, tâches,
 * formulaires, indicateurs et commentaires de ses tâches et activités. `onProgress` reçoit le
 * nombre de lectures faites et prévues.
 */
export async function prepareProject(
  queryClient: QueryClient,
  {
    orgId,
    projectId,
    userId,
    role,
    withForms,
  }: {
    orgId: string;
    projectId: string;
    userId: string;
    role: Role | undefined;
    withForms: boolean;
  },
  onProgress: (done: number, total: number) => void,
): Promise<PreparedProject> {
  let done = 0;
  let total = 0;
  type Read = () => Promise<unknown>;
  // Une partie que le rôle ne peut pas lire ne bloque pas le reste ; une coupure, si.
  const run = async (reads: Read[]) => {
    total += reads.length;
    onProgress(done, total);
    const queue = [...reads];
    await Promise.all(
      Array.from({ length: PARALLEL }, async () => {
        for (let read = queue.shift(); read; read = queue.shift()) {
          try {
            await read();
          } catch (error) {
            if (!(error instanceof ApiError) || ![403, 404].includes(error.status)) throw error;
          }
          done += 1;
          onProgress(done, total);
        }
      }),
    );
  };
  // `never` : chaque requête a son propre type, seule la lecture compte ici.
  const read =
    (query: unknown): Read =>
    () =>
      queryClient.fetchQuery({ ...(query as object), staleTime: 0, retry: 1 } as never);

  return downloading(async () => {
    const tabs = AGENT_TABS.filter((tab) => tabAccess(tab, role) && (tab !== "forms" || withForms));
    await run([
      read(projectsQuery(orgId)),
      read(myDayQuery(orgId)),
      read(myTasksQuery(orgId)),
      read(myActivitiesQuery(orgId)),
      read(projectQuery(orgId, projectId)),
      read(logframeQuery(orgId, projectId)),
      read(teamQuery(orgId, projectId)),
      read(peopleQuery(orgId, projectId)),
      ...(tabs.includes("tasks") ? [read(tasksQuery(orgId, projectId))] : []),
      ...(tabs.includes("indicators") ? [read(indicatorsQuery(orgId, projectId))] : []),
      ...(tabs.includes("execution")
        ? [
            read(executionsQuery(orgId, projectId, { offset: 0, q: "" })),
            read(executionsSummaryQuery(orgId, projectId)),
          ]
        : []),
      ...(tabs.includes("forms") ? [read(formsQuery(orgId, projectId))] : []),
    ]);
    const known = <T>(query: { queryKey: readonly unknown[] }) =>
      queryClient.getQueryData<T>(query.queryKey);
    const activities = flattenTree(
      known<LogframeNode[]>(logframeQuery(orgId, projectId)) ?? [],
    ).filter(isActivity);
    const tasks = (known<ProjectTask[]>(tasksQuery(orgId, projectId)) ?? []).filter(
      (task) => !task.done_at,
    );
    const forms = (known<CollectionForm[]>(formsQuery(orgId, projectId)) ?? []).filter(
      (form) => form.status === "published",
    );
    await run([
      ...forms.map((form) => read(formQuery(orgId, projectId, form.id))),
      ...activities
        .filter((a) => a.responsible_id === userId)
        .flatMap((a) => [
          read(commentsQuery(orgId, projectId, { activity_id: a.id })),
          read(recordingsQuery(orgId, projectId, a.id)),
        ]),
      ...tasks
        .filter((task) => task.assignee_id === userId || task.comments > 0)
        .map((task) => read(commentsQuery(orgId, projectId, { task_id: task.id }))),
    ]);
    const prepared: PreparedProject = {
      key: preparedKey(projectId),
      userId: tokenStore.userId() ?? "",
      projectId,
      at: Date.now(),
      activities: activities.length,
      forms: forms.length,
      tasks: tasks.length,
      indicators: known<Indicator[]>(indicatorsQuery(orgId, projectId))?.length ?? 0,
    };
    await cacheDb.prepared.put(prepared);
    return prepared;
  });
}
