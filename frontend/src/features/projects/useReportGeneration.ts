import { useMutation, useQueryClient } from "@tanstack/react-query";

import { reportsApi } from "@/lib/api";

import { useJob } from "./useJob";

/** Rédaction du rapport narratif par Trasséo, lancée depuis la liste des documents ou le
 * rapport lui-même. */
export function useReportGeneration(orgId: string, projectId: string, executionId: string) {
  const queryClient = useQueryClient();
  const job = useJob(orgId, () =>
    queryClient.invalidateQueries({ queryKey: ["orgs", orgId, "projects", projectId] }),
  );
  const generate = useMutation({
    mutationFn: () => reportsApi.generate(orgId, projectId, executionId),
    onSuccess: job.start,
  });
  return {
    start: () => generate.mutate(),
    busy: generate.isPending || job.running,
    job: job.job,
    error: generate.error ?? job.error,
  };
}

export type ReportGeneration = ReturnType<typeof useReportGeneration>;
