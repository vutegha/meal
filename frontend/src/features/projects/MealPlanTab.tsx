import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "@tanstack/react-router";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { LazyRichEditor as RichEditor } from "@/components/LazyRichEditor";
import { Markdown } from "@/components/Markdown";
import { Icon } from "@/components/icons";
import { Badge, Button, Card, ErrorText } from "@/components/ui";
import { controlClass } from "@/components/ui/input";
import { useCurrentOrg } from "@/features/orgs/useCurrentOrg";
import {
  download,
  type MealPlan,
  mealPlanApi,
  type MealPlanIndicator,
  type MealPlanMilestone,
  type MealPlanSection,
  type MilestoneKind,
  type Project,
} from "@/lib/api";
import { permissions } from "@/lib/permissions";
import { projectKey } from "@/lib/queries";
import { cn } from "@/lib/utils";

import { JobProgress } from "./JobProgress";
import { useJob } from "./useJob";

const KINDS: MilestoneKind[] = [
  "baseline",
  "collection",
  "review",
  "activity_check",
  "data_quality",
  "evaluation",
  "report",
  "learning",
  "other",
];

const planKey = (orgId: string, projectId: string) => [
  ...projectKey(orgId, projectId),
  "meal-plan",
];
const validationKey = (orgId: string, projectId: string) => [
  ...projectKey(orgId, projectId),
  "schedule-validation",
];

const formatDate = (value: string, language: string) =>
  new Date(value.length === 10 ? `${value}T12:00:00` : value).toLocaleDateString(language, {
    day: "numeric",
    month: "short",
    year: "numeric",
  });

/** En haut du chronogramme : le valider fait proposer par Trasséo le plan de suivi-évaluation. */
export function ScheduleValidationCard({ orgId, project }: { orgId: string; project: Project }) {
  const { t, i18n } = useTranslation();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const { role } = useCurrentOrg();
  const canValidate = permissions.manageProjects(role);
  const [proposed, setProposed] = useState(false);
  const validation = useQuery({
    queryKey: validationKey(orgId, project.id),
    queryFn: () => mealPlanApi.validation(orgId, project.id),
  });
  const refresh = async () => {
    await queryClient.invalidateQueries({ queryKey: projectKey(orgId, project.id) });
  };
  const validate = useMutation({
    mutationFn: () => mealPlanApi.validateSchedule(orgId, project.id),
    onSuccess: async (result) => {
      setProposed(!!result.plan_id);
      await refresh();
    },
  });
  const reopen = useMutation({
    mutationFn: () => mealPlanApi.reopenSchedule(orgId, project.id),
    onSuccess: async () => {
      setProposed(false);
      await refresh();
    },
  });
  const data = validation.data;
  const validatedAt = data?.schedule_validated_at;
  const openPlan = () => navigate({ to: ".", search: { tab: "mealPlan" } });

  return (
    <Card>
      <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div className="flex gap-3">
          <span
            className={cn(
              "inline-flex size-10 shrink-0 items-center justify-center rounded-xl ring-1",
              validatedAt
                ? "bg-emerald-50 text-emerald-700 ring-emerald-100"
                : "bg-brand-50 text-brand-700 ring-brand-100",
            )}
          >
            <Icon name={validatedAt ? "check" : "calendar"} className="size-5" />
          </span>
          <div>
            <h2 className="text-base font-semibold tracking-tight text-slate-900">
              {validatedAt
                ? data?.schedule_validated_by_name
                  ? t("mealPlan.validate.doneBy", {
                      date: formatDate(validatedAt, i18n.language),
                      name: data.schedule_validated_by_name,
                    })
                  : t("mealPlan.validate.done", { date: formatDate(validatedAt, i18n.language) })
                : t("mealPlan.validate.title")}
            </h2>
            <p className="mt-1 max-w-2xl text-sm text-slate-600">
              {validatedAt || proposed
                ? t("mealPlan.validate.proposed")
                : canValidate
                  ? t("mealPlan.validate.intro")
                  : t("mealPlan.validate.onlyManagers")}
            </p>
          </div>
        </div>
        <div className="flex flex-wrap gap-2">
          {!validatedAt && canValidate && (
            <Button onClick={() => validate.mutate()} disabled={validate.isPending}>
              <Icon name="check" />
              {t("mealPlan.validate.action")}
            </Button>
          )}
          {data?.plan_id && (
            <Button variant={proposed ? "primary" : "outline"} onClick={openPlan}>
              <Icon name="sparkles" />
              {t("mealPlan.validate.open")}
            </Button>
          )}
          {validatedAt && canValidate && (
            <Button variant="ghost" onClick={() => reopen.mutate()} disabled={reopen.isPending}>
              {t("mealPlan.validate.reopen")}
            </Button>
          )}
        </div>
      </div>
      <ErrorText error={validation.error ?? validate.error ?? reopen.error} />
    </Card>
  );
}

export function MealPlanTab({ orgId, project }: { orgId: string; project: Project }) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const plan = useQuery({
    queryKey: planKey(orgId, project.id),
    queryFn: () => mealPlanApi.get(orgId, project.id),
  });
  if (plan.isPending) return <p className="text-sm text-slate-500">{t("common.loading")}</p>;
  if (plan.error) return <ErrorText error={plan.error} />;
  if (!plan.data)
    return (
      <Card title={t("mealPlan.title")}>
        <p className="mb-3 text-sm text-slate-600">{t("mealPlan.none")}</p>
        <Button onClick={() => navigate({ to: ".", search: { tab: "schedule" } })}>
          <Icon name="calendar" />
          {t("mealPlan.goSchedule")}
        </Button>
      </Card>
    );
  // Une nouvelle version du serveur repart de son contenu.
  return (
    <PlanEditor
      key={`${plan.data.version}-${plan.data.status}`}
      orgId={orgId}
      project={project}
      plan={plan.data}
    />
  );
}

function PlanEditor({ orgId, project, plan }: { orgId: string; project: Project; plan: MealPlan }) {
  const { t, i18n } = useTranslation();
  const queryClient = useQueryClient();
  const { role } = useCurrentOrg();
  const editable = plan.status === "draft" && permissions.plan(role);
  const canApprove = permissions.manageProjects(role);
  const [indicators, setIndicators] = useState<MealPlanIndicator[]>(plan.indicators);
  const [calendar, setCalendar] = useState<MealPlanMilestone[]>(plan.calendar);
  const [sections, setSections] = useState<MealPlanSection[]>(plan.sections);
  const [dirty, setDirty] = useState(false);
  const [asking, setAsking] = useState(false);
  const [instructions, setInstructions] = useState("");
  const [notice, setNotice] = useState<string | null>(null);

  const reload = async (fresh?: MealPlan) => {
    if (fresh) queryClient.setQueryData(planKey(orgId, project.id), fresh);
    await queryClient.invalidateQueries({ queryKey: planKey(orgId, project.id) });
  };
  const saveNow = async () => {
    if (!dirty) return;
    const saved = await mealPlanApi.update(orgId, project.id, { indicators, calendar, sections });
    setDirty(false);
    queryClient.setQueryData(planKey(orgId, project.id), saved);
  };
  const save = useMutation({
    mutationFn: saveNow,
    onSuccess: () => setNotice(t("mealPlan.saved")),
  });
  const job = useJob(orgId, () => reload());
  const complete = useMutation({
    mutationFn: async () => {
      await saveNow();
      return mealPlanApi.complete(orgId, project.id, instructions);
    },
    onSuccess: (started) => {
      setAsking(false);
      job.start(started);
    },
  });
  const refresh = useMutation({
    mutationFn: async () => {
      await saveNow();
      return mealPlanApi.propose(orgId, project.id);
    },
    onSuccess: (fresh) => reload(fresh),
  });
  const approve = useMutation({
    mutationFn: async () => {
      await saveNow();
      return mealPlanApi.approve(orgId, project.id);
    },
    onSuccess: async (result) => {
      // Message gardé dans le cache : l'éditeur repart de la version validée.
      queryClient.setQueryData(
        [...planKey(orgId, project.id), "notice"],
        t("mealPlan.approved", { count: result.indicators_updated }),
      );
      await queryClient.invalidateQueries({ queryKey: projectKey(orgId, project.id) });
      await reload(result.plan);
    },
  });
  const approvedNotice = queryClient.getQueryData<string>([
    ...planKey(orgId, project.id),
    "notice",
  ]);
  const reopen = useMutation({
    mutationFn: () => mealPlanApi.reopen(orgId, project.id),
    onSuccess: (fresh) => reload(fresh),
  });
  const exportFile = useMutation({
    mutationFn: (format: "xlsx" | "docx" | "pdf") =>
      download(
        mealPlanApi.exportPath(orgId, project.id, format),
        `plan-suivi-evaluation-${project.code}.${format}`,
      ),
  });
  const running = complete.isPending || job.running;
  const busy = running || save.isPending || refresh.isPending || approve.isPending;

  const editIndicator = (index: number, patch: Partial<MealPlanIndicator>) => {
    setIndicators((rows) => rows.map((row, i) => (i === index ? { ...row, ...patch } : row)));
    setDirty(true);
    setNotice(null);
  };
  const editMilestone = (index: number, patch: Partial<MealPlanMilestone>) => {
    setCalendar((rows) => rows.map((row, i) => (i === index ? { ...row, ...patch } : row)));
    setDirty(true);
    setNotice(null);
  };
  const addMilestone = () => {
    const day =
      project.start_date && project.start_date > new Date().toISOString().slice(0, 10)
        ? project.start_date
        : new Date().toISOString().slice(0, 10);
    setCalendar((rows) => [
      ...rows,
      {
        key: `manual-${Date.now()}`,
        kind: "other",
        title: t("mealPlan.newMilestone"),
        date: day,
        responsible: "",
        activity_id: null,
      },
    ]);
    setDirty(true);
  };

  return (
    <>
      <Card>
        <div className="flex flex-col gap-3 lg:flex-row lg:items-start lg:justify-between">
          <div className="flex gap-3">
            <span className="inline-flex size-10 shrink-0 items-center justify-center rounded-xl bg-brand-50 text-brand-700 ring-1 ring-brand-100">
              <Icon name="target" className="size-5" />
            </span>
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <h2 className="text-base font-semibold tracking-tight text-slate-900">
                  {t("mealPlan.title")}
                </h2>
                <Badge tone={plan.status === "approved" ? "success" : "warning"}>
                  {t(`mealPlan.status.${plan.status}`)}
                </Badge>
                <span className="text-xs text-slate-500">
                  {t("mealPlan.version", { version: plan.version })}
                </span>
              </div>
              <p className="mt-1 max-w-2xl text-sm text-slate-600">{t("mealPlan.intro")}</p>
              <p className="mt-1 text-xs text-slate-500">
                {[
                  plan.approved_at &&
                    (plan.approved_by_name
                      ? t("mealPlan.approvedBy", {
                          date: formatDate(plan.approved_at, i18n.language),
                          name: plan.approved_by_name,
                        })
                      : t("mealPlan.approvedOn", {
                          date: formatDate(plan.approved_at, i18n.language),
                        })),
                  plan.completed_by_traceo_at &&
                    t("mealPlan.completedOn", {
                      date: formatDate(plan.completed_by_traceo_at, i18n.language),
                    }),
                ]
                  .filter(Boolean)
                  .join(" · ")}
              </p>
            </div>
          </div>
          <div className="flex flex-wrap gap-2">
            <Button onClick={() => exportFile.mutate("xlsx")}>
              <Icon name="download" />
              {t("mealPlan.exportExcel")}
            </Button>
            <Button variant="outline" onClick={() => exportFile.mutate("docx")}>
              <Icon name="download" />
              {t("mealPlan.exportWord")}
            </Button>
            <Button variant="outline" onClick={() => exportFile.mutate("pdf")}>
              <Icon name="download" />
              {t("mealPlan.exportPdf")}
            </Button>
            {plan.status === "approved" && canApprove && (
              <Button variant="ghost" onClick={() => reopen.mutate()} disabled={reopen.isPending}>
                {t("mealPlan.reopenPlan")}
              </Button>
            )}
          </div>
        </div>

        {editable && (
          <div className="mt-4 space-y-3 border-t border-slate-100 pt-4">
            <div className="flex flex-wrap gap-2">
              <Button onClick={() => setAsking((v) => !v)} disabled={busy}>
                <Icon name="sparkles" />
                {t("mealPlan.complete")}
              </Button>
              <Button
                variant="outline"
                onClick={() => refresh.mutate()}
                disabled={busy}
                title={t("mealPlan.refreshHint")}
              >
                {t("mealPlan.refresh")}
              </Button>
              <Button variant="outline" onClick={() => save.mutate()} disabled={!dirty || busy}>
                {t("mealPlan.save")}
              </Button>
              {canApprove && (
                <Button
                  variant="outline"
                  onClick={() => approve.mutate()}
                  disabled={busy}
                  title={t("mealPlan.approveHint")}
                >
                  <Icon name="check" />
                  {t("mealPlan.approve")}
                </Button>
              )}
            </div>
            {asking && (
              <div className="space-y-2 rounded-lg bg-slate-50 p-3">
                <p className="text-xs text-slate-600">{t("mealPlan.completeHint")}</p>
                <label className="block text-xs font-medium text-slate-700">
                  {t("mealPlan.instructions")}
                  <textarea
                    className="mt-1 w-full rounded-md border border-slate-300 px-2 py-1.5 text-sm font-normal"
                    rows={2}
                    maxLength={2000}
                    placeholder={t("mealPlan.instructionsPlaceholder")}
                    value={instructions}
                    onChange={(e) => setInstructions(e.target.value)}
                  />
                </label>
                <Button onClick={() => complete.mutate()} disabled={busy}>
                  <Icon name="sparkles" />
                  {t("mealPlan.complete")}
                </Button>
              </div>
            )}
            {running && <JobProgress label={t("mealPlan.running")} job={job.job} />}
          </div>
        )}
        {(notice ?? approvedNotice) && (
          <p role="status" className="mt-3 text-sm font-medium text-brand-800">
            {notice ?? approvedNotice}
          </p>
        )}
        <ErrorText
          error={
            save.error ??
            complete.error ??
            job.error ??
            refresh.error ??
            approve.error ??
            reopen.error ??
            exportFile.error
          }
        />
        {plan.missing_information.length > 0 && (
          <div className="mt-3 rounded-lg bg-mango-50 px-3 py-2 text-sm text-mango-800 ring-1 ring-mango-100">
            <p className="font-medium">{t("mealPlan.missing")}</p>
            <ul className="mt-1 list-disc pl-5">
              {plan.missing_information.map((item) => (
                <li key={item}>{item}</li>
              ))}
            </ul>
          </div>
        )}
      </Card>

      <Card title={t("mealPlan.indicators")}>
        {indicators.length === 0 ? (
          <p className="text-sm text-slate-500">{t("mealPlan.noIndicators")}</p>
        ) : (
          <div className="-mx-2 overflow-x-auto">
            <table className="w-full min-w-[56rem] text-left text-sm">
              <thead className="text-xs text-slate-500">
                <tr>
                  {(
                    [
                      "indicator",
                      "values",
                      "source",
                      "method",
                      "frequency",
                      "responsible",
                      "tools",
                    ] as const
                  ).map((column) => (
                    <th key={column} className="px-2 py-1.5 font-medium">
                      {t(`mealPlan.columns.${column}`)}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 align-top">
                {indicators.map((row, index) => (
                  <tr key={row.indicator_id}>
                    <td className="max-w-56 px-2 py-2">
                      <span className="font-mono text-xs text-slate-500">{row.code}</span>{" "}
                      <span className="text-slate-900">{row.name}</span>
                      {(row.disaggregations ?? []).length > 0 && (
                        <p className="mt-0.5 text-xs text-slate-500">
                          {(row.disaggregations ?? []).join(", ")}
                        </p>
                      )}
                    </td>
                    <td className="px-2 py-2 whitespace-nowrap text-slate-700">
                      {row.baseline || "–"} → {row.target || "–"} {row.unit}
                    </td>
                    {(["source", "method", "frequency", "responsible", "tools"] as const).map(
                      (field) => (
                        <td key={field} className="px-2 py-2">
                          {editable ? (
                            <textarea
                              aria-label={`${t(`mealPlan.columns.${field}`)} ${row.code}`}
                              className={cn(controlClass, "min-h-9 py-1 text-sm")}
                              rows={field === "frequency" ? 1 : 2}
                              maxLength={field === "frequency" ? 40 : 2000}
                              value={row[field] ?? ""}
                              onChange={(e) => editIndicator(index, { [field]: e.target.value })}
                            />
                          ) : (
                            <span className="text-slate-700">{row[field] || "–"}</span>
                          )}
                        </td>
                      ),
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      <Card title={t("mealPlan.calendar")}>
        <ul className="divide-y divide-slate-100">
          {calendar.map((milestone, index) => (
            <li
              key={milestone.key}
              className="grid gap-2 py-2 text-sm sm:grid-cols-[9.5rem_minmax(0,2fr)_10rem_minmax(0,1fr)_auto] sm:items-center"
            >
              {editable ? (
                <>
                  <input
                    type="date"
                    aria-label={t("mealPlan.milestone.date")}
                    className={controlClass}
                    value={milestone.date}
                    onChange={(e) =>
                      e.target.value && editMilestone(index, { date: e.target.value })
                    }
                  />
                  <input
                    aria-label={t("mealPlan.milestone.title")}
                    className={controlClass}
                    maxLength={300}
                    value={milestone.title}
                    onChange={(e) => editMilestone(index, { title: e.target.value })}
                  />
                  <select
                    aria-label={t("mealPlan.milestone.kind")}
                    className={controlClass}
                    value={milestone.kind ?? "other"}
                    onChange={(e) =>
                      editMilestone(index, { kind: e.target.value as MilestoneKind })
                    }
                  >
                    {KINDS.map((kind) => (
                      <option key={kind} value={kind}>
                        {t(`mealPlan.kinds.${kind}`)}
                      </option>
                    ))}
                  </select>
                  <input
                    aria-label={t("mealPlan.milestone.responsible")}
                    className={controlClass}
                    maxLength={200}
                    value={milestone.responsible ?? ""}
                    onChange={(e) => editMilestone(index, { responsible: e.target.value })}
                  />
                  <Button
                    variant="ghost"
                    onClick={() => {
                      setCalendar((rows) => rows.filter((_, i) => i !== index));
                      setDirty(true);
                    }}
                  >
                    {t("mealPlan.removeMilestone")}
                  </Button>
                </>
              ) : (
                <>
                  <span className="font-medium text-slate-900">
                    {formatDate(milestone.date, i18n.language)}
                  </span>
                  <span className="text-slate-800">{milestone.title}</span>
                  <span>
                    <Badge>{t(`mealPlan.kinds.${milestone.kind ?? "other"}`)}</Badge>
                  </span>
                  <span className="text-slate-600">{milestone.responsible || "–"}</span>
                  <span />
                </>
              )}
            </li>
          ))}
        </ul>
        {editable && (
          <Button variant="ghost" className="mt-2" onClick={addMilestone}>
            <Icon name="plus" />
            {t("mealPlan.addMilestone")}
          </Button>
        )}
      </Card>

      <Card title={t("mealPlan.sections")}>
        <div className="space-y-5">
          {sections.map((section, index) =>
            editable ? (
              <RichEditor
                key={section.key}
                label={section.title}
                value={section.content ?? ""}
                onChange={(content) => {
                  setSections((rows) => rows.map((s, i) => (i === index ? { ...s, content } : s)));
                  setDirty(true);
                  setNotice(null);
                }}
              />
            ) : (
              <section key={section.key}>
                <h3 className="mb-1 text-sm font-semibold text-slate-900">{section.title}</h3>
                <Markdown source={section.content ?? ""} />
              </section>
            ),
          )}
        </div>
      </Card>
    </>
  );
}
