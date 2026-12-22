import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { Icon } from "@/components/icons";
import { Button, ErrorText, PageHeader } from "@/components/ui";
import { download, type Timesheet, type TimesheetEntry, timesheetApi } from "@/lib/api";
import { formatDate } from "@/lib/format";
import { useOpenProject } from "@/lib/openProject";
import { timesheetQuery } from "@/lib/queries";
import { defaultMonth, monthKey } from "@/lib/timesheet";
import { initials } from "@/lib/schedule";

import { ProjectLogos } from "@/features/projects/ProjectLogos";

import { OpenProjectNotice } from "./OpenProjectNotice";
import { useCurrentOrg } from "./useCurrentOrg";

/** Les 12 derniers mois, le plus récent d'abord. */
function lastMonths(count = 12): string[] {
  const now = new Date();
  return Array.from({ length: count }, (_, i) =>
    monthKey(new Date(now.getFullYear(), now.getMonth() - i, 1)),
  );
}

function monthLabel(key: string, language: string): string {
  const [year, month] = key.split("-").map(Number);
  const text = new Intl.DateTimeFormat(language, { month: "long", year: "numeric" }).format(
    new Date(year, month - 1, 1),
  );
  return text.charAt(0).toUpperCase() + text.slice(1);
}

const selectClass = "h-9 rounded-lg border border-slate-200 bg-white px-2.5 text-sm shadow-sm";

/** Timesheet mensuel : ce que chaque agent a terminé dans le mois et le temps passé sur chaque
 * tâche avant sa clôture. Dans l'espace (`projectId` absent) ou dans l'onglet d'un projet. */
export function TimesheetPage({ projectId }: { projectId?: string }) {
  const { t, i18n } = useTranslation();
  const language = i18n.language;
  const { orgId, me, role } = useCurrentOrg();
  const [month, setMonth] = useState(defaultMonth);
  const [userId, setUserId] = useState("");
  // Dans l'espace, un projet ouvert limite le timesheet à ce projet.
  const open = useOpenProject(orgId);
  const scope = projectId ?? open?.id;
  const filter = { month, userId: userId || undefined, projectId: scope };
  const data = useQuery({ ...timesheetQuery(orgId, filter), placeholderData: keepPreviousData });
  const [exporting, setExporting] = useState<"xlsx" | "pdf" | null>(null);
  const [exportError, setExportError] = useState<unknown>(null);
  const people = data.data?.people ?? [];

  const exportAs = async (format: "xlsx" | "pdf") => {
    setExporting(format);
    setExportError(null);
    try {
      const who = userId ? `-${people.find((p) => p.user_id === userId)?.full_name ?? ""}` : "";
      await download(
        timesheetApi.exportPath(orgId, filter, format),
        `timesheet-${month}${who.replace(/\s+/g, "-").toLowerCase()}.${format}`,
      );
    } catch (e) {
      setExportError(e);
    } finally {
      setExporting(null);
    }
  };

  const header = (
    <PageHeader
      title={t(projectId ? "timesheet.projectTitle" : "timesheet.title")}
      description={
        <>
          <p>{t("timesheet.intro")}</p>
          {data.data && (
            <p className="mt-1.5 text-xs text-slate-500">
              {t("timesheet.period", {
                start: formatDate(data.data.period_start, language),
                end: formatDate(data.data.period_end, language),
                days: data.data.month_working_days,
              })}
            </p>
          )}
        </>
      }
    />
  );

  return (
    <div className="space-y-5">
      {header}
      {!projectId && open && <OpenProjectNotice orgId={orgId} project={open} />}
      <div className="flex flex-wrap items-center gap-2">
        <label className="inline-flex items-center gap-2 text-sm">
          <span className="text-slate-600">{t("timesheet.month")}</span>
          <select className={selectClass} value={month} onChange={(e) => setMonth(e.target.value)}>
            {lastMonths().map((m) => (
              <option key={m} value={m}>
                {monthLabel(m, language)}
              </option>
            ))}
          </select>
        </label>
        {people.length > 1 && (
          <label className="inline-flex items-center gap-2 text-sm">
            <span className="text-slate-600">{t("timesheet.person")}</span>
            <select
              className={selectClass}
              value={userId}
              onChange={(e) => setUserId(e.target.value)}
            >
              <option value="">{t("timesheet.everyone")}</option>
              {people.map((p) => (
                <option key={p.user_id} value={p.user_id}>
                  {p.full_name}
                </option>
              ))}
            </select>
          </label>
        )}
        <Button
          variant="outline"
          size="sm"
          disabled={exporting !== null}
          onClick={() => void exportAs("xlsx")}
        >
          <Icon name="download" className="size-3.5" />
          {exporting === "xlsx" ? t("timesheet.exporting") : "Excel"}
        </Button>
        <Button
          variant="outline"
          size="sm"
          disabled={exporting !== null}
          onClick={() => void exportAs("pdf")}
        >
          <Icon name="download" className="size-3.5" />
          {exporting === "pdf" ? t("timesheet.exporting") : "PDF"}
        </Button>
      </div>
      {projectId && (
        <ProjectLogos
          orgId={orgId}
          projectId={projectId}
          canEdit={role === "admin" || role === "project_manager" || role === "meal_officer"}
        />
      )}
      <ErrorText error={data.error ?? exportError} />
      {data.isPending && <p className="text-sm text-slate-500">{t("common.loading")}</p>}
      {data.data && data.data.sheets.length === 0 && (
        <p className="rounded-xl border border-dashed border-slate-300 bg-white p-6 text-center text-sm text-slate-500">
          {t("timesheet.empty")}
        </p>
      )}
      <ul className="space-y-5">
        {data.data?.sheets.map((sheet) => (
          <SheetCard
            key={sheet.user_id}
            orgId={orgId}
            sheet={sheet}
            own={sheet.user_id === me.id}
            showProject={!scope}
          />
        ))}
      </ul>
      <p className="text-xs text-slate-500">{t("timesheet.privacy")}</p>
    </div>
  );
}

function hoursText(value: number, language: string) {
  return value.toLocaleString(language, { maximumFractionDigits: 2 });
}

function SheetCard({
  orgId,
  sheet,
  own,
  showProject,
}: {
  orgId: string;
  sheet: Timesheet;
  own: boolean;
  showProject: boolean;
}) {
  const { t, i18n } = useTranslation();
  const language = i18n.language;
  const date = (value: string | null) => (value ? formatDate(value, language) : "—");
  return (
    <li className="rounded-xl border border-slate-200/80 bg-white p-5 shadow-[0_1px_2px_rgba(23,36,42,0.04),0_1px_3px_rgba(23,36,42,0.06)]">
      <div className="flex flex-wrap items-center gap-3">
        <span className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-brand-50 text-xs font-semibold text-brand-800">
          {initials(sheet.full_name)}
        </span>
        <div className="min-w-0 flex-1">
          <Link
            to="/orgs/$orgId/people/$userId"
            params={{ orgId, userId: sheet.user_id }}
            className="block truncate font-semibold text-slate-900 hover:text-brand-700 hover:underline"
          >
            {sheet.full_name}
          </Link>
          <p className="text-xs text-slate-500">{sheet.job_title || t(`roles.${sheet.role}`)}</p>
        </div>
        <dl className="flex flex-wrap gap-2 text-xs">
          <Stat label={t("timesheet.closedCount")} value={String(sheet.closed.length)} />
          <Stat
            label={t("timesheet.hoursDeclared")}
            value={t("timesheet.hoursValue", { hours: hoursText(sheet.hours_declared, language) })}
          />
          <Stat
            label={t("timesheet.duration")}
            value={t("timesheet.daysValue", { count: sheet.working_days })}
          />
          {sheet.still_open.length > 0 && (
            <Stat label={t("timesheet.openCount")} value={String(sheet.still_open.length)} />
          )}
        </dl>
      </div>
      {sheet.missing_hours > 0 && (
        <p className="mt-3 rounded-md bg-mango-50 px-3 py-2 text-xs text-mango-700">
          {t(own ? "timesheet.missingOwn" : "timesheet.missing", { count: sheet.missing_hours })}
        </p>
      )}
      {sheet.closed.length > 0 ? (
        <div className="mt-4 overflow-x-auto">
          <table className="w-full min-w-[640px] text-left text-sm">
            <thead className="text-xs text-slate-500">
              <tr className="border-b border-slate-200">
                {showProject && <th className="py-2 pr-3 font-medium">{t("timesheet.project")}</th>}
                <th className="py-2 pr-3 font-medium">{t("timesheet.task")}</th>
                <th className="py-2 pr-3 font-medium">{t("timesheet.periodCol")}</th>
                <th className="py-2 pr-3 text-right font-medium">{t("timesheet.days")}</th>
                <th className="py-2 pr-3 text-right font-medium">{t("timesheet.hours")}</th>
                <th className="py-2 font-medium">{t("timesheet.result")}</th>
              </tr>
            </thead>
            <tbody>
              {sheet.closed.map((e, i) => (
                <tr key={i} className="border-b border-slate-100 align-top last:border-0">
                  {showProject && (
                    <td className="py-2 pr-3 font-medium whitespace-nowrap text-slate-700">
                      {e.project_code}
                    </td>
                  )}
                  <td className="py-2 pr-3">
                    <EntryTitle entry={e} />
                  </td>
                  <td className="py-2 pr-3 whitespace-nowrap text-slate-600">
                    {date(e.started_on)} → {date(e.closed_on)}
                  </td>
                  <td className="py-2 pr-3 text-right tabular-nums">{e.working_days}</td>
                  <td className="py-2 pr-3 text-right tabular-nums">
                    {e.hours != null ? (
                      hoursText(e.hours, language)
                    ) : (
                      <span className="text-xs text-mango-700">{t("timesheet.notDeclared")}</span>
                    )}
                  </td>
                  <td className="py-2 text-slate-700">{e.result || "—"}</td>
                </tr>
              ))}
            </tbody>
            <tfoot>
              <tr className="border-t border-slate-300 font-semibold">
                {showProject && <td className="py-2 pr-3" />}
                <td className="py-2 pr-3">{t("timesheet.total")}</td>
                <td />
                <td className="py-2 pr-3 text-right tabular-nums">{sheet.working_days}</td>
                <td className="py-2 pr-3 text-right tabular-nums">
                  {hoursText(sheet.hours_declared, language)}
                </td>
                <td />
              </tr>
            </tfoot>
          </table>
        </div>
      ) : (
        <p className="mt-3 text-sm text-slate-500">{t("timesheet.nothingClosed")}</p>
      )}
      {sheet.still_open.length > 0 && (
        <details className="mt-3 text-sm">
          <summary className="cursor-pointer text-xs font-medium text-slate-600">
            {t("timesheet.stillOpen", { count: sheet.still_open.length })}
          </summary>
          <ul className="mt-2 space-y-1">
            {sheet.still_open.map((e, i) => (
              <li key={i} className="text-slate-700">
                {showProject && <span className="font-medium">{e.project_code} · </span>}
                <EntryTitle entry={e} inline />
                <span className="text-xs text-slate-500">
                  {" "}
                  · {t("timesheet.since", { date: date(e.started_on) })}
                  {e.due_on && ` · ${t("timesheet.due", { date: date(e.due_on) })}`}
                </span>
              </li>
            ))}
          </ul>
        </details>
      )}
    </li>
  );
}

function EntryTitle({ entry, inline }: { entry: TimesheetEntry; inline?: boolean }) {
  const { t } = useTranslation();
  const badge = (
    <span
      className={
        entry.kind === "activity"
          ? "mr-1.5 rounded bg-brand-50 px-1.5 py-0.5 text-[11px] font-medium text-brand-800"
          : "mr-1.5 rounded bg-slate-100 px-1.5 py-0.5 text-[11px] font-medium text-slate-700"
      }
    >
      {t(entry.kind === "activity" ? "timesheet.activity" : "timesheet.taskKind")}
    </span>
  );
  if (inline)
    return (
      <>
        {badge}
        {entry.title}
      </>
    );
  return (
    <div>
      {badge}
      <span className="text-slate-900">{entry.title}</span>
      {entry.activity_label && (
        <p className="mt-0.5 text-xs text-slate-500">{entry.activity_label}</p>
      )}
    </div>
  );
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-lg bg-slate-50 px-2.5 py-1.5">
      <dt className="text-[11px] text-slate-500">{label}</dt>
      <dd className="font-semibold text-slate-900">{value}</dd>
    </div>
  );
}
