import { useTranslation } from "react-i18next";

import type { ProjectStatus } from "@/lib/api";
import { cn } from "@/lib/utils";

const styles: Record<ProjectStatus, { badge: string; dot: string }> = {
  draft: { badge: "bg-slate-50 text-slate-700 ring-slate-200", dot: "bg-slate-400" },
  active: { badge: "bg-brand-50 text-brand-800 ring-brand-200/70", dot: "bg-brand-500" },
  closed: { badge: "bg-slate-100 text-slate-600 ring-slate-200", dot: "bg-slate-500" },
};

export function StatusBadge({ status }: { status: ProjectStatus }) {
  const { t } = useTranslation();
  return (
    <span
      className={cn(
        "inline-flex shrink-0 items-center gap-1.5 rounded-full px-2 py-0.5 text-xs font-medium ring-1 ring-inset",
        styles[status].badge,
      )}
    >
      <span aria-hidden="true" className={cn("size-1.5 rounded-full", styles[status].dot)} />
      {t(`projects.status.${status}`)}
    </span>
  );
}
