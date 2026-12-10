import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { Button, Card, ErrorText, Select } from "@/components/ui";
import { usageReportQuery, type UsageReport } from "@/lib/showcase";

const PERIODS = [3, 6, 12, 24] as const;

type Figure = { key: string; value: string };

function figures(report: UsageReport, days: (n: number | null | undefined) => string): Figure[] {
  return [
    { key: "activeProjects", value: String(report.active_projects) },
    { key: "indicatorValues", value: String(report.indicator_values) },
    { key: "formSubmissions", value: String(report.form_submissions) },
    { key: "tasksDone", value: String(report.tasks_done) },
    { key: "reportsApproved", value: String(report.reports_approved) },
    { key: "daysToApproval", value: days(report.days_period_end_to_approval) },
    { key: "daysToSent", value: days(report.days_period_end_to_sent) },
    { key: "feedbackReceived", value: String(report.feedback_received) },
    {
      key: "feedbackAnswered",
      value:
        report.feedback_answered_percent == null ? "—" : `${report.feedback_answered_percent} %`,
    },
    { key: "daysToResponse", value: days(report.days_to_feedback_response) },
    { key: "proposals", value: String(report.trasseo_proposals) },
  ];
}

/** Bilan d'utilisation de l'espace (administrateur) : ce que l'équipe a fait dans Trasséo sur
 * la période, mesuré dans ses données. L'administrateur peut le copier pour son rapport annuel
 * ou pour une étude de cas ; rien n'est transmis sans lui. */
export function UsageReportCard({ orgId }: { orgId: string }) {
  const { t, i18n } = useTranslation();
  const [months, setMonths] = useState<number>(12);
  const [copied, setCopied] = useState(false);
  const { data, error } = useQuery(usageReportQuery(orgId, months));
  const days = (n: number | null | undefined) =>
    n == null ? "—" : t("orgUsage.days", { count: n });
  const date = (value: string) =>
    new Intl.DateTimeFormat(i18n.language, { dateStyle: "medium" }).format(new Date(value));
  const rows = data ? figures(data, days) : [];

  const copy = async () => {
    if (!data) return;
    const lines = [
      t("orgUsage.copyTitle", { since: date(data.since), until: date(data.until) }),
      ...rows.map((row) => `- ${t(`orgUsage.figures.${row.key}`)} : ${row.value}`),
    ];
    await navigator.clipboard.writeText(lines.join("\n"));
    setCopied(true);
  };

  return (
    <Card>
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold text-slate-900">{t("orgUsage.title")}</h2>
          <p className="text-sm text-slate-600">{t("orgUsage.intro")}</p>
        </div>
        <div className="flex items-end gap-2">
          <div className="w-40">
            <Select
              label={t("orgUsage.period")}
              value={months}
              onChange={(e) => {
                setMonths(Number(e.target.value));
                setCopied(false);
              }}
            >
              {PERIODS.map((n) => (
                <option key={n} value={n}>
                  {t("orgUsage.months", { count: n })}
                </option>
              ))}
            </Select>
          </div>
          <Button type="button" variant="outline" disabled={!data} onClick={() => void copy()}>
            {copied ? t("orgUsage.copied") : t("orgUsage.copy")}
          </Button>
        </div>
      </div>
      <ErrorText error={error} />
      {data && (
        <dl className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {rows.map((row) => (
            <div key={row.key} className="rounded-lg border border-slate-200 bg-slate-50 p-3">
              <dt className="text-xs text-slate-600">{t(`orgUsage.figures.${row.key}`)}</dt>
              <dd className="mt-1 text-xl font-semibold text-slate-900">{row.value}</dd>
            </div>
          ))}
        </dl>
      )}
      <p className="mt-3 text-xs text-slate-500">{t("orgUsage.note")}</p>
    </Card>
  );
}
