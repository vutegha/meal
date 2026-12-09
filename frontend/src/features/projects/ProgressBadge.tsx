import { useTranslation } from "react-i18next";

import type { ProgressStatus } from "@/lib/api";
import { formatNumber } from "@/lib/format";

const STATUS_STYLE: Record<ProgressStatus, string> = {
  on_track: "bg-emerald-100 text-emerald-800",
  watch: "bg-amber-100 text-amber-800",
  late: "bg-red-100 text-red-800",
  no_data: "bg-slate-100 text-slate-600",
  not_due: "bg-slate-100 text-slate-500",
};

/** Pastille « Sur la bonne voie / À surveiller / En retard » comparée à l'attendu à date. */
export function ProgressBadge({
  status,
  expected,
  unit,
}: {
  status: ProgressStatus;
  expected?: string | null;
  unit?: string;
}) {
  const { t, i18n } = useTranslation();
  const title =
    expected != null
      ? t("indicators.expectedToDate", {
          value: formatNumber(expected, i18n.language),
          unit: unit ?? "",
        })
      : undefined;
  return (
    <span
      title={title}
      className={`inline-block rounded px-1.5 py-0.5 text-xs font-medium ${STATUS_STYLE[status]}`}
    >
      {t(`indicators.status.${status}`)}
    </span>
  );
}
