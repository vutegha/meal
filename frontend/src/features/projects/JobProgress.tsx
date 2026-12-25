import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";

import type { Job } from "@/lib/api";

import { progressOf } from "./progress";

// Au-delà, la personne est prévenue de la fin (voir LONG_JOB côté serveur) : elle peut partir.
const LEAVE_AFTER_SECONDS = 30;

function useNow(active: boolean): number {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    if (!active) return;
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, [active]);
  return now;
}

/**
 * Avancement d'une génération longue : temps écoulé, estimation tirée des tâches précédentes
 * de l'organisation et rappel que la personne peut quitter la page.
 */
export function JobProgress({
  label,
  job,
  className = "",
  stay = false,
}: {
  label: string;
  job: Job | undefined;
  className?: string;
  /** Le résultat s'affiche dans un formulaire en cours : ne pas inviter à quitter la page. */
  stay?: boolean;
}) {
  const { t } = useTranslation();
  const now = useNow(job !== undefined);
  const [shownAt] = useState(() => Date.now());

  const queued = job?.status === "queued";
  const startedAt = job?.started_at ?? job?.created_at;
  const since = startedAt ? Math.min(Date.parse(startedAt), shownAt) : shownAt;
  const elapsed = Math.max(0, Math.round((now - since) / 1000));
  const expected = job?.expected_seconds;
  const fraction = queued ? null : progressOf(elapsed, expected);

  const duration = (seconds: number) =>
    seconds >= 60
      ? t("job.minutes", { count: Math.ceil(seconds / 60) })
      : t("job.seconds", { count: Math.max(5, Math.ceil(seconds / 5) * 5) });

  let detail: string | null = null;
  if (queued) detail = t("job.queued");
  else if (expected && job) {
    const left = expected - elapsed;
    if (left > 10) detail = t("job.remaining", { time: duration(left) });
    else if (elapsed <= expected * 1.5) detail = t("job.almost");
    else detail = t("job.longer");
  } else if (job && elapsed >= 5) detail = t("job.elapsed", { time: duration(elapsed) });

  const long = (expected ?? 0) >= LEAVE_AFTER_SECONDS || elapsed >= LEAVE_AFTER_SECONDS;

  return (
    <div role="status" className={`space-y-1 text-sm text-slate-600 ${className}`}>
      <p>{label}</p>
      {job && (
        <div
          role="progressbar"
          aria-label={label}
          aria-valuemin={0}
          aria-valuemax={100}
          aria-valuenow={fraction === null ? undefined : Math.round(fraction * 100)}
          className="h-1.5 w-full max-w-md overflow-hidden rounded-full bg-slate-200"
        >
          <div
            className={`h-full rounded-full bg-brand-600 transition-[width] duration-1000 ${
              fraction === null ? "w-1/3 animate-pulse" : ""
            }`}
            style={fraction === null ? undefined : { width: `${fraction * 100}%` }}
          />
        </div>
      )}
      {detail && <p className="text-xs text-slate-500">{detail}</p>}
      {job && long && !stay && <p className="text-xs text-slate-500">{t("job.leave")}</p>}
    </div>
  );
}
