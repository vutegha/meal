import type { PeriodicSummary, ReportingDeadline } from "./api";

/** État d'une échéance bailleur : envoyée, en retard, dans les 14 jours, à venir. */
export type DeadlineState = "sent" | "late" | "soon" | "upcoming";

export function deadlineState(
  deadline: ReportingDeadline,
  reports: PeriodicSummary[],
  today: string,
): { state: DeadlineState; report?: PeriodicSummary } {
  const report = reports.find(
    (r) =>
      r.kind === deadline.kind &&
      r.period_start === deadline.period_start &&
      r.period_end === deadline.period_end,
  );
  if (report?.sent_at) return { state: "sent", report };
  if (deadline.due_date < today) return { state: "late", report };
  const days = (Date.parse(deadline.due_date) - Date.parse(today)) / 86_400_000;
  return { state: days <= 14 ? "soon" : "upcoming", report };
}
