import { useMutation } from "@tanstack/react-query";
import { useNavigate } from "@tanstack/react-router";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { Badge, Button, Card, ErrorText, Field, Select } from "@/components/ui";
import { useCurrentOrg } from "@/features/orgs/useCurrentOrg";
import {
  PERIODIC_KINDS,
  type Periodic,
  type PeriodicKind,
  type PeriodicSummary,
  periodicApi,
  type Project,
  projectsApi,
  type ReportingDeadline,
} from "@/lib/api";
import { can, permissions } from "@/lib/permissions";
import { deadlineState } from "@/lib/reporting";

import { useInvalidateProject } from "./useInvalidateProject";

const canCheck = can("admin", "meal_officer");

/** Étapes du rapport après la rédaction : revue technique MEAL, approbation, envoi au bailleur,
 * retour du bailleur. */
export function CircuitCard({ project, doc }: { project: Project; doc: Periodic }) {
  const { t, i18n } = useTranslation();
  const { orgId, role } = useCurrentOrg();
  const invalidate = useInvalidateProject(orgId, project.id);
  const [to, setTo] = useState(project.donor);
  const [note, setNote] = useState("");
  const [feedback, setFeedback] = useState(doc.donor_feedback ?? "");
  const dates = new Intl.DateTimeFormat(i18n.language, { dateStyle: "medium" });
  const check = useMutation({
    mutationFn: () => periodicApi.check(orgId, project.id, doc.id),
    onSuccess: invalidate,
  });
  const send = useMutation({
    mutationFn: () => periodicApi.send(orgId, project.id, doc.id, { to, note }),
    onSuccess: invalidate,
  });
  const answer = useMutation({
    mutationFn: () => periodicApi.feedback(orgId, project.id, doc.id, feedback),
    onSuccess: invalidate,
  });
  const reviewed = !!doc.reviewed_at;
  const sent = !!doc.sent_at;

  return (
    <Card title={t("periodic.circuit.title")}>
      <ol className="space-y-4 text-sm">
        <li>
          <div className="flex flex-wrap items-center gap-2">
            <span className="font-medium text-slate-900">1. {t("periodic.circuit.review")}</span>
            {reviewed ? (
              <Badge tone="success">
                {t("periodic.circuit.reviewedOn", {
                  date: dates.format(new Date(doc.reviewed_at!)),
                })}
              </Badge>
            ) : (
              <Badge>{t("periodic.circuit.notReviewed")}</Badge>
            )}
          </div>
          <p className="mt-1 text-xs text-slate-500">{t("periodic.circuit.reviewHint")}</p>
          {!reviewed && doc.status === "submitted" && canCheck(role) && (
            <Button
              className="mt-2"
              variant="ghost"
              onClick={() => check.mutate()}
              disabled={check.isPending}
            >
              ✓ {t("periodic.circuit.check")}
            </Button>
          )}
          <ErrorText error={check.error} />
        </li>
        <li>
          <div className="flex flex-wrap items-center gap-2">
            <span className="font-medium text-slate-900">2. {t("periodic.circuit.approval")}</span>
            {doc.status === "approved" && doc.approved_at ? (
              <Badge tone="success">
                {t("periodic.circuit.approvedOn", {
                  date: dates.format(new Date(doc.approved_at)),
                })}
              </Badge>
            ) : (
              <Badge>{t(`tor.status.${doc.status}`)}</Badge>
            )}
          </div>
        </li>
        <li>
          <div className="flex flex-wrap items-center gap-2">
            <span className="font-medium text-slate-900">3. {t("periodic.circuit.send")}</span>
            {sent ? (
              <Badge tone="brand">
                {t("periodic.circuit.sentOn", {
                  date: dates.format(new Date(doc.sent_at!)),
                  version: doc.sent_version,
                })}
              </Badge>
            ) : (
              <Badge>{t("periodic.circuit.notSent")}</Badge>
            )}
          </div>
          {sent && (doc.sent_to || doc.sent_note) && (
            <p className="mt-1 text-xs text-slate-600">
              {[doc.sent_to, doc.sent_note].filter(Boolean).join(" · ")}
            </p>
          )}
          {!sent && doc.status === "approved" && permissions.manageProjects(role) && (
            <form
              className="mt-2 grid gap-2 sm:grid-cols-2"
              onSubmit={(event) => {
                event.preventDefault();
                send.mutate();
              }}
            >
              <Field
                label={t("periodic.circuit.to")}
                value={to}
                maxLength={300}
                onChange={(e) => setTo(e.target.value)}
              />
              <Field
                label={t("periodic.circuit.note")}
                value={note}
                maxLength={2000}
                placeholder={t("periodic.circuit.notePlaceholder")}
                onChange={(e) => setNote(e.target.value)}
              />
              <div className="sm:col-span-2">
                <Button type="submit" disabled={send.isPending}>
                  {t("periodic.circuit.markSent")}
                </Button>
              </div>
            </form>
          )}
          <ErrorText error={send.error} />
        </li>
        {sent && (
          <li>
            <span className="font-medium text-slate-900">4. {t("periodic.circuit.feedback")}</span>
            {doc.donor_feedback_at && (
              <span className="ml-2 text-xs text-slate-500">
                {dates.format(new Date(doc.donor_feedback_at))}
              </span>
            )}
            {permissions.plan(role) ? (
              <form
                className="mt-2 space-y-2"
                onSubmit={(event) => {
                  event.preventDefault();
                  answer.mutate();
                }}
              >
                <label className="block">
                  <span className="sr-only">{t("periodic.circuit.feedback")}</span>
                  <textarea
                    className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
                    rows={3}
                    maxLength={4000}
                    placeholder={t("periodic.circuit.feedbackPlaceholder")}
                    value={feedback}
                    onChange={(e) => setFeedback(e.target.value)}
                  />
                </label>
                <Button
                  type="submit"
                  variant="ghost"
                  disabled={answer.isPending || !feedback.trim()}
                >
                  {t("periodic.circuit.saveFeedback")}
                </Button>
              </form>
            ) : (
              doc.donor_feedback && (
                <p className="mt-1 whitespace-pre-line text-slate-700">{doc.donor_feedback}</p>
              )
            )}
            <ErrorText error={answer.error} />
          </li>
        )}
      </ol>
    </Card>
  );
}

/** Petites étiquettes de la liste : vérifié, envoyé au bailleur. */
export function CircuitBadges({ report }: { report: PeriodicSummary }) {
  const { t } = useTranslation();
  return (
    <>
      {report.reviewed_at && <Badge tone="success">{t("periodic.circuit.reviewed")}</Badge>}
      {report.sent_at && <Badge tone="brand">{t("periodic.circuit.sent")}</Badge>}
    </>
  );
}

const STATE_TONE = {
  sent: "success",
  late: "danger",
  soon: "warning",
  upcoming: "neutral",
} as const;

const emptyDeadline = (): ReportingDeadline => ({
  kind: "quarterly",
  period_start: "",
  period_end: "",
  due_date: "",
  label: "",
});

/** Calendrier des rapports dus au bailleur : Trasséo prépare le brouillon 14 jours avant et
 * rappelle l'échéance à l'équipe de suivi. */
export function DeadlinesCard({
  project,
  reports,
}: {
  project: Project;
  reports: PeriodicSummary[];
}) {
  const { t, i18n } = useTranslation();
  const { orgId, role } = useCurrentOrg();
  const navigate = useNavigate();
  const invalidate = useInvalidateProject(orgId, project.id);
  const schedule = project.reporting_schedule ?? [];
  const [rows, setRows] = useState<ReportingDeadline[]>(schedule);
  const [editing, setEditing] = useState(false);
  const save = useMutation({
    mutationFn: () => projectsApi.setReportingSchedule(orgId, project.id, rows),
    onSuccess: async () => {
      await invalidate();
      setEditing(false);
    },
  });
  const update = (index: number, patch: Partial<ReportingDeadline>) =>
    setRows(rows.map((r, i) => (i === index ? { ...r, ...patch } : r)));
  const dates = new Intl.DateTimeFormat(i18n.language, { dateStyle: "medium" });
  const today = new Date().toISOString().slice(0, 10);
  const canEdit = permissions.plan(role);
  if (!schedule.length && !canEdit) return null;

  return (
    <Card title={t("periodic.deadlines.title")}>
      <p className="mb-3 text-sm text-slate-600">{t("periodic.deadlines.intro")}</p>
      {editing ? (
        <form
          className="space-y-3"
          onSubmit={(event) => {
            event.preventDefault();
            save.mutate();
          }}
        >
          {rows.map((row, index) => (
            <fieldset
              key={index}
              className="grid gap-2 rounded-md border border-slate-200 p-3 sm:grid-cols-6"
            >
              <legend className="sr-only">{t("periodic.deadlines.row", { n: index + 1 })}</legend>
              <Select
                label={t("periodic.kind")}
                value={row.kind}
                onChange={(e) => update(index, { kind: e.target.value as PeriodicKind })}
              >
                {PERIODIC_KINDS.map((value) => (
                  <option key={value} value={value}>
                    {t(`periodic.kinds.${value}`)}
                  </option>
                ))}
              </Select>
              <Field
                label={t("periodic.start")}
                type="date"
                required
                value={row.period_start}
                onChange={(e) => update(index, { period_start: e.target.value })}
              />
              <Field
                label={t("periodic.end")}
                type="date"
                required
                min={row.period_start}
                value={row.period_end}
                onChange={(e) => update(index, { period_end: e.target.value })}
              />
              <Field
                label={t("periodic.deadlines.due")}
                type="date"
                required
                min={row.period_start}
                value={row.due_date}
                onChange={(e) => update(index, { due_date: e.target.value })}
              />
              <Field
                label={t("periodic.deadlines.label")}
                value={row.label}
                maxLength={200}
                placeholder={t("periodic.deadlines.labelPlaceholder")}
                onChange={(e) => update(index, { label: e.target.value })}
              />
              <div className="flex items-end">
                <Button
                  type="button"
                  variant="ghost"
                  onClick={() => setRows(rows.filter((_, i) => i !== index))}
                >
                  {t("common.remove")}
                </Button>
              </div>
            </fieldset>
          ))}
          <Button type="button" variant="ghost" onClick={() => setRows([...rows, emptyDeadline()])}>
            + {t("periodic.deadlines.add")}
          </Button>
          <ErrorText error={save.error} />
          <div className="flex gap-2">
            <Button type="submit" disabled={save.isPending}>
              {t("common.save")}
            </Button>
            <Button
              type="button"
              variant="ghost"
              onClick={() => {
                setRows(schedule);
                setEditing(false);
              }}
            >
              {t("common.cancel")}
            </Button>
          </div>
        </form>
      ) : (
        <>
          {schedule.length ? (
            <ul className="divide-y divide-slate-100">
              {schedule.map((deadline) => {
                const { state, report } = deadlineState(deadline, reports, today);
                return (
                  <li
                    key={`${deadline.kind}-${deadline.period_start}-${deadline.period_end}`}
                    className="flex flex-wrap items-center gap-x-3 gap-y-1 py-2 text-sm"
                  >
                    <span className="min-w-0 flex-1">
                      {deadline.label || t(`periodic.kinds.${deadline.kind}`)}
                      <span className="ml-2 text-xs text-slate-500">
                        {dates.format(new Date(deadline.period_start))} –{" "}
                        {dates.format(new Date(deadline.period_end))}
                      </span>
                    </span>
                    <span className="text-xs text-slate-600">
                      {t("periodic.deadlines.dueOn", {
                        date: dates.format(new Date(deadline.due_date)),
                      })}
                    </span>
                    <Badge tone={STATE_TONE[state]}>
                      {t(`periodic.deadlines.states.${state}`)}
                    </Badge>
                    {report && (
                      <Button
                        variant="ghost"
                        onClick={() =>
                          navigate({ to: ".", search: { tab: "reports", periodic: report.id } })
                        }
                      >
                        {t("periodic.deadlines.open")}
                      </Button>
                    )}
                  </li>
                );
              })}
            </ul>
          ) : (
            <p className="text-sm text-slate-500">{t("periodic.deadlines.empty")}</p>
          )}
          {canEdit && (
            <Button
              className="mt-3"
              variant="ghost"
              onClick={() => {
                setRows(schedule.length ? schedule : [emptyDeadline()]);
                setEditing(true);
              }}
            >
              {t("periodic.deadlines.edit")}
            </Button>
          )}
        </>
      )}
    </Card>
  );
}
