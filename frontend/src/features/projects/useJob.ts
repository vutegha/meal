import { useQuery } from "@tanstack/react-query";
import { useRef, useState } from "react";

import { aiApi, type Job } from "@/lib/api";

/** Suit une tâche longue (IA) jusqu'à sa fin, puis appelle onSucceeded. */
export function useJob(orgId: string, onSucceeded: (job: Job) => Promise<unknown> | void) {
  const [jobId, setJobId] = useState<string | null>(null);
  // Une seule fois par tâche : une relecture (retour sur l'onglet) ne doit pas ramener une
  // proposition écartée ni effacer des corrections.
  const received = useRef<string | null>(null);
  const query = useQuery({
    queryKey: ["orgs", orgId, "jobs", jobId],
    queryFn: async () => {
      const job = await aiApi.job(orgId, jobId!);
      if (job.status === "succeeded" && received.current !== job.id) {
        await onSucceeded(job);
        received.current = job.id;
      }
      return job;
    },
    enabled: jobId !== null,
    refetchInterval: (q) => {
      const status = q.state.data?.status;
      return status === "succeeded" || status === "failed" ? false : 2000;
    },
  });
  const status = query.data?.status;
  return {
    start: (job: Job) => setJobId(job.id),
    running: jobId !== null && status !== "succeeded" && status !== "failed",
    /** Dernier état connu de la tâche (absent avant le premier relevé). */
    job: jobId !== null ? query.data : undefined,
    error: status === "failed" ? query.data?.error : (query.error ?? null),
  };
}
