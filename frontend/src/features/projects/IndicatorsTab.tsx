import { useMutation, useQuery } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";
import { useTranslation } from "react-i18next";

import { Button, Card, ErrorText, Field, Select } from "@/components/ui";
import { useCurrentOrg } from "@/features/orgs/useCurrentOrg";
import {
  type Aggregation,
  AGGREGATIONS,
  type Direction,
  type FormProposal,
  type Indicator,
  indicatorLibraryApi,
  type LibraryIndicator,
  type PeriodTarget,
  projectsApi,
} from "@/lib/api";
import { flattenTree, formatDate, formatNumber, formatRate } from "@/lib/format";
import {
  type BreakdownRow,
  breakdownBody,
  breakdownMismatches,
  filterIndicators,
  parseList,
  percentOf,
} from "@/lib/indicators";
import { type PendingAction, sendOrQueue, usePendingActions } from "@/lib/outbox";
import { permissions } from "@/lib/permissions";
import { indicatorsQuery, logframeQuery } from "@/lib/queries";
import { useOnline } from "@/lib/useOnline";

import { FormRuleEditor } from "./FormRuleEditor";
import { IndicatorLibrary } from "./IndicatorLibrary";
import { projectIttSource } from "./ittSource";
import { IttExport, IttTable } from "./IttTable";
import { ProgressBadge } from "./ProgressBadge";
import { useInvalidateProject } from "./useInvalidateProject";
import { WaitingNote } from "./WaitingNote";

interface Props {
  orgId: string;
  projectId: string;
}

export function ValueForm({
  orgId,
  projectId,
  indicator,
  draft,
  onDone,
}: Props & {
  indicator: Indicator;
  /** Valeur refusée par le serveur, reprise pour être corrigée. */
  draft?: PendingAction;
  onDone: () => void;
}) {
  const { t } = useTranslation();
  const invalidate = useInvalidateProject(orgId, projectId);
  const online = useOnline();
  const entry = draft?.payload.kind === "value" ? draft.payload.entry : undefined;
  const [form, setForm] = useState({
    period_start: entry?.period_start ?? "",
    period_end: entry?.period_end ?? "",
    value: entry?.value ?? "",
    source: entry?.source ?? indicator.source_of_verification,
    numerator: entry?.numerator ?? "",
    denominator: entry?.denominator ?? "",
  });
  const percent = indicator.aggregation === "percent";
  const ratio = percentOf(form.numerator, form.denominator);
  const [rows, setRows] = useState<Record<string, BreakdownRow[]>>(() =>
    Object.fromEntries(
      indicator.disaggregations.map((d) => [
        d,
        entry?.breakdown[d]
          ? Object.entries(entry.breakdown[d]).map(([category, value]) => ({ category, value }))
          : [
              { category: "", value: "" },
              { category: "", value: "" },
            ],
      ]),
    ),
  );
  const mismatches = indicator.aggregation === "sum" ? breakdownMismatches(form.value, rows) : [];
  const [proposal, setProposal] = useState<FormProposal | null>(null);
  const propose = useMutation({
    mutationFn: () =>
      projectsApi.formProposal(orgId, projectId, indicator.id, form.period_start, form.period_end),
    onSuccess: (data) => {
      setProposal(data);
      setForm((f) => ({ ...f, value: String(Number(data.value)), source: data.source }));
      setRows((current) => {
        const next = { ...current };
        for (const [dimension, categories] of Object.entries(data.breakdown ?? {}))
          next[dimension] = Object.entries(categories).map(([category, value]) => ({
            category,
            value: String(Number(value)),
          }));
        return next;
      });
    },
  });
  const add = useMutation({
    networkMode: "always",
    mutationFn: () =>
      sendOrQueue({
        client_uuid: draft?.client_uuid,
        orgId,
        projectId,
        label: `${indicator.code} ${indicator.name}`.trim(),
        payload: {
          kind: "value",
          indicatorId: indicator.id,
          entry: {
            period_start: form.period_start,
            period_end: form.period_end,
            source: form.source,
            value: percent && ratio != null ? String(ratio) : form.value,
            breakdown: breakdownBody(rows),
            ...(percent && ratio != null
              ? { numerator: form.numerator, denominator: form.denominator }
              : {}),
          },
        },
      }),
    onSuccess: async (result) => {
      if (result.sent) await invalidate();
      onDone();
    },
  });
  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (!mismatches.length) add.mutate();
  };
  const setRow = (dimension: string, index: number, patch: Partial<BreakdownRow>) =>
    setRows((current) => ({
      ...current,
      [dimension]: current[dimension].map((r, i) => (i === index ? { ...r, ...patch } : r)),
    }));
  return (
    <form onSubmit={submit} className="space-y-3 bg-slate-50 p-3">
      <div className="flex flex-wrap items-end gap-2">
        <Field
          label={t("indicators.periodStart")}
          type="date"
          required
          value={form.period_start}
          onChange={(e) => setForm({ ...form, period_start: e.target.value })}
        />
        <Field
          label={t("indicators.periodEnd")}
          type="date"
          required
          min={form.period_start}
          value={form.period_end}
          onChange={(e) => setForm({ ...form, period_end: e.target.value })}
        />
        {percent ? (
          <>
            <Field
              label={t("indicators.numerator")}
              type="number"
              step="any"
              min={0}
              required
              value={form.numerator}
              onChange={(e) => setForm({ ...form, numerator: e.target.value })}
            />
            <Field
              label={t("indicators.denominator")}
              type="number"
              step="any"
              min={0}
              required
              value={form.denominator}
              onChange={(e) => setForm({ ...form, denominator: e.target.value })}
            />
            <p className="pb-2 text-sm font-medium text-slate-700" aria-live="polite">
              = {ratio == null ? "–" : `${ratio} %`}
            </p>
          </>
        ) : (
          <Field
            label={`${t("indicators.total")}${indicator.unit ? ` (${indicator.unit})` : ""}`}
            type="number"
            step="any"
            required
            value={form.value}
            onChange={(e) => setForm({ ...form, value: e.target.value })}
          />
        )}
      </div>
      {indicator.form_rule && online && (
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <Button
            type="button"
            variant="outline"
            disabled={!form.period_start || !form.period_end || propose.isPending}
            onClick={() => propose.mutate()}
          >
            {t("formRule.compute")}
          </Button>
          {proposal ? (
            <span className="text-slate-600">
              {proposal.source}
              {proposal.pending > 0 && ` · ${t("formRule.pending", { count: proposal.pending })}`}
            </span>
          ) : (
            <span className="text-slate-500">{t("formRule.computeHint")}</span>
          )}
          <ErrorText error={propose.error} />
        </div>
      )}
      {indicator.disaggregations.length > 0 && (
        <fieldset className="space-y-2">
          <legend className="text-xs font-medium text-slate-600">
            {t("indicators.breakdown")}{" "}
            <span className="font-normal text-slate-500">
              {indicator.aggregation === "sum"
                ? t("indicators.breakdownSumHint")
                : t("indicators.breakdownLatestHint")}
            </span>
          </legend>
          <div className="grid gap-3 sm:grid-cols-2">
            {indicator.disaggregations.map((dimension) => (
              <div key={dimension} className="rounded border border-slate-200 bg-white p-2">
                <p className="mb-1 text-xs font-semibold">{dimension}</p>
                {rows[dimension].map((row, index) => (
                  <div key={index} className="mb-1 grid grid-cols-[1fr_7rem] gap-2">
                    <input
                      aria-label={`${dimension} : ${t("indicators.category")} ${index + 1}`}
                      placeholder={t("indicators.categoryPlaceholder")}
                      className="rounded border border-slate-300 px-2 py-1 text-sm"
                      value={row.category}
                      onChange={(e) => setRow(dimension, index, { category: e.target.value })}
                    />
                    <input
                      aria-label={`${dimension} : ${t("indicators.value")} ${index + 1}`}
                      type="number"
                      step="any"
                      min={0}
                      className="rounded border border-slate-300 px-2 py-1 text-right text-sm tabular-nums"
                      value={row.value}
                      onChange={(e) => setRow(dimension, index, { value: e.target.value })}
                    />
                  </div>
                ))}
                <button
                  type="button"
                  className="text-xs text-brand-700 hover:underline"
                  onClick={() =>
                    setRows((current) => ({
                      ...current,
                      [dimension]: [...current[dimension], { category: "", value: "" }],
                    }))
                  }
                >
                  + {t("indicators.addCategory")}
                </button>
              </div>
            ))}
          </div>
          {mismatches.map(({ dimension, sum }) => (
            <p key={dimension} role="alert" className="text-xs text-amber-700">
              {t("indicators.breakdownMismatch", { dimension, sum, total: form.value })}
            </p>
          ))}
        </fieldset>
      )}
      <div className="flex flex-wrap gap-2">
        <Button type="submit" disabled={add.isPending || mismatches.length > 0}>
          {t("indicators.record")}
        </Button>
        <Button type="button" variant="ghost" onClick={onDone}>
          {t("common.cancel")}
        </Button>
      </div>
      <ErrorText error={add.error} />
    </form>
  );
}

function TargetsForm({
  orgId,
  projectId,
  indicator,
  onDone,
}: Props & {
  indicator: Indicator;
  onDone: () => void;
}) {
  const { t } = useTranslation();
  const invalidate = useInvalidateProject(orgId, projectId);
  const [rows, setRows] = useState<PeriodTarget[]>(() =>
    indicator.period_targets.map(({ period_start, period_end, target }) => ({
      period_start,
      period_end,
      target,
    })),
  );
  const save = useMutation({
    mutationFn: () =>
      projectsApi.updateIndicator(orgId, projectId, indicator.id, { period_targets: rows }),
    onSuccess: async () => {
      await invalidate();
      onDone();
    },
  });
  const update = (index: number, patch: Partial<PeriodTarget>) =>
    setRows(rows.map((row, i) => (i === index ? { ...row, ...patch } : row)));
  const submit = (event: FormEvent) => {
    event.preventDefault();
    save.mutate();
  };
  return (
    <form
      onSubmit={submit}
      className="space-y-2 bg-slate-50 p-3"
      aria-label={t("indicators.periodTargets")}
    >
      <p className="text-xs text-slate-600">
        {indicator.aggregation === "sum"
          ? t("indicators.periodTargetsSumHint")
          : t("indicators.periodTargetsLatestHint")}
      </p>
      {rows.map((row, index) => (
        <div key={index} className="flex flex-wrap items-end gap-2">
          <Field
            label={t("indicators.periodStart")}
            type="date"
            required
            value={row.period_start}
            onChange={(e) => update(index, { period_start: e.target.value })}
          />
          <Field
            label={t("indicators.periodEnd")}
            type="date"
            required
            min={row.period_start}
            value={row.period_end}
            onChange={(e) => update(index, { period_end: e.target.value })}
          />
          <Field
            label={`${t("indicators.target")}${indicator.unit ? ` (${indicator.unit})` : ""}`}
            type="number"
            step="any"
            required
            value={row.target}
            onChange={(e) => update(index, { target: e.target.value })}
          />
          <Button
            type="button"
            variant="danger"
            onClick={() => setRows(rows.filter((_, i) => i !== index))}
          >
            {t("common.remove")}
          </Button>
        </div>
      ))}
      <div className="flex flex-wrap gap-2">
        <Button
          type="button"
          variant="ghost"
          onClick={() => {
            const last = rows.at(-1);
            // La période suivante commence le lendemain de la précédente.
            const next = last?.period_end
              ? new Date(new Date(last.period_end).getTime() + 86_400_000)
                  .toISOString()
                  .slice(0, 10)
              : "";
            setRows([...rows, { period_start: next, period_end: "", target: "" }]);
          }}
        >
          + {t("indicators.addPeriod")}
        </Button>
        <span className="flex-1" />
        <Button type="submit" disabled={save.isPending}>
          {t("common.save")}
        </Button>
        <Button type="button" variant="ghost" onClick={onDone}>
          {t("common.cancel")}
        </Button>
      </div>
      <ErrorText error={save.error} />
    </form>
  );
}

function DetailsForm({
  orgId,
  projectId,
  indicator,
  onDone,
}: Props & {
  indicator: Indicator;
  onDone: () => void;
}) {
  const { t } = useTranslation();
  const invalidate = useInvalidateProject(orgId, projectId);
  const [source, setSource] = useState(indicator.source_of_verification);
  const [disaggregations, setDisaggregations] = useState(indicator.disaggregations.join(", "));
  const [common, setCommon] = useState(indicator.common_code ?? "");
  const [pirs, setPirs] = useState({
    direction: indicator.direction ?? "increase",
    calculation: indicator.calculation ?? "",
    target_justification: indicator.target_justification ?? "",
    limitations: indicator.limitations ?? "",
    baseline_date: indicator.baseline_date ?? "",
    baseline_source: indicator.baseline_source ?? "",
  });
  const save = useMutation({
    mutationFn: () =>
      projectsApi.updateIndicator(orgId, projectId, indicator.id, {
        source_of_verification: source,
        disaggregations: parseList(disaggregations),
        common_code: common,
        ...pirs,
        baseline_date: pirs.baseline_date || null,
      }),
    onSuccess: async () => {
      await invalidate();
      onDone();
    },
  });
  const submit = (event: FormEvent) => {
    event.preventDefault();
    save.mutate();
  };
  return (
    <form onSubmit={submit} className="grid gap-3 bg-slate-50 p-3 sm:grid-cols-2">
      <Field
        label={t("indicators.source")}
        value={source}
        onChange={(e) => setSource(e.target.value)}
      />
      <Field
        label={t("indicators.disaggregations")}
        hint={t("indicators.disaggregationsHint")}
        value={disaggregations}
        onChange={(e) => setDisaggregations(e.target.value)}
      />
      <Field
        label={t("indicators.commonCode")}
        hint={t("indicators.commonCodeHint")}
        maxLength={40}
        value={common}
        onChange={(e) => setCommon(e.target.value.toUpperCase())}
      />
      <Select
        label={t("indicators.direction")}
        value={pirs.direction}
        onChange={(e) => setPirs({ ...pirs, direction: e.target.value as Direction })}
      >
        <option value="increase">{t("indicators.increase")}</option>
        <option value="decrease">{t("indicators.decrease")}</option>
      </Select>
      <p className="text-sm font-medium text-slate-900 sm:col-span-2">{t("indicators.pirs")}</p>
      {(["calculation", "target_justification", "limitations"] as const).map((key) => (
        <label key={key} className="block text-sm font-medium text-slate-700 sm:col-span-2">
          {t(`indicators.pirsFields.${key}`)}
          <textarea
            className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm font-normal"
            rows={2}
            maxLength={4000}
            value={pirs[key]}
            onChange={(e) => setPirs({ ...pirs, [key]: e.target.value })}
          />
        </label>
      ))}
      <Field
        label={t("indicators.pirsFields.baseline_date")}
        type="date"
        value={pirs.baseline_date}
        onChange={(e) => setPirs({ ...pirs, baseline_date: e.target.value })}
      />
      <Field
        label={t("indicators.pirsFields.baseline_source")}
        maxLength={2000}
        value={pirs.baseline_source}
        onChange={(e) => setPirs({ ...pirs, baseline_source: e.target.value })}
      />
      <div className="flex gap-2 sm:col-span-2">
        <Button type="submit" disabled={save.isPending}>
          {t("common.save")}
        </Button>
        <Button type="button" variant="ghost" onClick={onDone}>
          {t("common.cancel")}
        </Button>
        <ErrorText error={save.error} />
      </div>
    </form>
  );
}

/** Valeurs d'un indicateur saisies sans réseau. */
export const valuesOf = (actions: PendingAction[], indicatorId: string) =>
  actions.filter(({ payload }) => payload.kind === "value" && payload.indicatorId === indicatorId);

export function WaitingValue({ action }: { action: PendingAction }) {
  const { i18n } = useTranslation();
  if (action.payload.kind !== "value") return null;
  const { value, period_start, period_end } = action.payload.entry;
  return (
    <div className="mt-2 rounded-md bg-slate-50 px-3 py-2 text-sm">
      <span className="font-medium">{formatNumber(value, i18n.language)}</span>{" "}
      <span className="text-xs text-slate-500">
        {formatDate(period_start, i18n.language)} – {formatDate(period_end, i18n.language)}
      </span>
      <WaitingNote action={action} />
    </div>
  );
}

function PeriodTable({ indicator }: { indicator: Indicator }) {
  const { t, i18n } = useTranslation();
  const dates = new Intl.DateTimeFormat(i18n.language, { dateStyle: "medium" });
  const num = (value: string | null) => formatNumber(value, i18n.language);
  return (
    <table className="mt-2 w-full text-left text-xs">
      <thead className="text-slate-500">
        <tr>
          <th className="py-1 pr-3 font-medium">{t("indicators.period")}</th>
          <th className="py-1 pr-3 text-right font-medium">{t("indicators.target")}</th>
          <th className="py-1 pr-3 text-right font-medium">{t("indicators.achieved")}</th>
          <th className="py-1 text-right font-medium">{t("indicators.rate")}</th>
        </tr>
      </thead>
      <tbody className="divide-y divide-slate-100">
        {indicator.period_targets.map((row) => (
          <tr key={row.period_start}>
            <td className="py-1 pr-3">
              {dates.format(new Date(row.period_start))} – {dates.format(new Date(row.period_end))}
            </td>
            <td className="py-1 pr-3 text-right tabular-nums">{num(row.target)}</td>
            <td className="py-1 pr-3 text-right tabular-nums">{num(row.achieved)}</td>
            <td className="py-1 text-right tabular-nums">
              {formatRate(row.achievement_rate, i18n.language)}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

const emptyForm = {
  node_id: "",
  code: "",
  name: "",
  unit: "",
  baseline: "",
  target: "",
  aggregation: "sum" as Aggregation,
  direction: "increase" as Direction,
  source_of_verification: "",
  disaggregations: "",
  // Repris de la bibliothèque : code commun, définition, calcul et fréquence.
  common_code: "",
  definition: "",
  calculation: "",
  frequency: "",
};

export function IndicatorsTab({ orgId, projectId }: Props) {
  const { t, i18n } = useTranslation();
  const { role } = useCurrentOrg();
  const canPlan = permissions.plan(role);
  const canRecord = permissions.recordValues(role);
  const invalidate = useInvalidateProject(orgId, projectId);
  const indicators = useQuery(indicatorsQuery(orgId, projectId));
  const logframe = useQuery(logframeQuery(orgId, projectId));
  const [form, setForm] = useState(emptyForm);
  const [valueFor, setValueFor] = useState<string | null>(null);
  const [targetsFor, setTargetsFor] = useState<string | null>(null);
  const [detailsFor, setDetailsFor] = useState<string | null>(null);
  const [ruleFor, setRuleFor] = useState<string | null>(null);
  const [query, setQuery] = useState("");
  const [nodeFilter, setNodeFilter] = useState("");
  const [view, setView] = useState<"list" | "itt">("list");
  const [libraryOpen, setLibraryOpen] = useState(false);
  const [saved, setSaved] = useState<string | null>(null);
  const waiting = usePendingActions(projectId);

  const nodes = flattenTree(logframe.data ?? []);
  const nodeName = new Map(nodes.map((n) => [n.id, `${n.code} ${n.title}`.trim()]));
  const num = (value: string | null) => formatNumber(value, i18n.language);
  const filterNodes = nodes.filter((n) => n.level === "outcome" || n.level === "output");
  const shown = filterIndicators(indicators.data ?? [], nodes, { query, nodeId: nodeFilter });

  const add = useMutation({
    mutationFn: () =>
      projectsApi.addIndicator(orgId, projectId, {
        ...form,
        baseline: form.baseline || null,
        target: form.target || null,
        disaggregations: parseList(form.disaggregations),
      }),
    onSuccess: async () => {
      setForm(emptyForm);
      await invalidate();
    },
  });
  const remove = useMutation({
    mutationFn: (id: string) => projectsApi.deleteIndicator(orgId, projectId, id),
    onSuccess: invalidate,
  });
  const keep = useMutation({
    mutationFn: (indicator: Indicator) =>
      indicatorLibraryApi.add(orgId, {
        code: indicator.common_code || indicator.code || indicator.name.slice(0, 12),
        name: indicator.name,
        definition: indicator.definition,
        calculation: indicator.calculation,
        unit: indicator.unit,
        aggregation: indicator.aggregation,
        direction: indicator.direction,
        disaggregations: indicator.disaggregations,
        frequency: indicator.frequency,
        source: indicator.source_of_verification.slice(0, 300),
        sector: "",
        level:
          nodes.find((n) => n.id === indicator.node_id)?.level === "outcome" ? "outcome" : "output",
      }),
    onSuccess: (item) => setSaved(item.code),
  });
  const pick = (item: LibraryIndicator) => {
    setForm((f) => ({
      ...f,
      code: item.code,
      name: item.name,
      unit: item.unit,
      aggregation: item.aggregation,
      direction: item.direction ?? "increase",
      disaggregations: (item.disaggregations ?? []).join(", "),
      common_code: item.code,
      definition: [item.definition, item.reference].filter(Boolean).join("\n"),
      calculation: item.calculation ?? "",
      frequency: item.frequency ?? "",
      source_of_verification: f.source_of_verification,
    }));
    setLibraryOpen(false);
    document.getElementById("indicator-add")?.scrollIntoView({ behavior: "smooth" });
  };
  const submit = (event: FormEvent) => {
    event.preventDefault();
    add.mutate();
  };
  const set = (key: keyof typeof emptyForm) => (e: { target: { value: string } }) =>
    setForm((f) => ({ ...f, [key]: e.target.value }));

  const tabs = !!indicators.data?.length && (
    <div role="tablist" className="mb-3 flex gap-1 border-b border-slate-200">
      {(["list", "itt"] as const).map((key) => (
        <button
          key={key}
          role="tab"
          type="button"
          aria-selected={view === key}
          onClick={() => setView(key)}
          className={`-mb-px border-b-2 px-3 py-1.5 text-sm ${
            view === key
              ? "border-brand-600 font-medium text-brand-700"
              : "border-transparent text-slate-500 hover:text-slate-800"
          }`}
        >
          {t(key === "list" ? "indicators.viewList" : "indicators.viewItt")}
        </button>
      ))}
    </div>
  );

  if (view === "itt")
    return (
      <Card>
        {tabs}
        <IttTable orgId={orgId} projectId={projectId} />
      </Card>
    );

  return (
    <Card>
      {tabs}
      {!!indicators.data?.length && (
        <div className="mb-4">
          <IttExport source={projectIttSource(orgId, projectId)} step="quarter" />
        </div>
      )}
      {!!indicators.data?.length && (
        <div className="mb-3 grid gap-3 sm:grid-cols-2">
          <Field
            label={t("indicators.search")}
            type="search"
            placeholder={t("indicators.searchPlaceholder")}
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
          <Select
            label={t("indicators.filterNode")}
            value={nodeFilter}
            onChange={(e) => setNodeFilter(e.target.value)}
          >
            <option value="">{t("indicators.allNodes")}</option>
            {filterNodes.map((n) => (
              <option key={n.id} value={n.id}>
                {t(`levels.${n.level}`)} · {nodeName.get(n.id)}
              </option>
            ))}
          </Select>
        </div>
      )}
      {shown.length ? (
        <ul className="divide-y divide-slate-100">
          {shown.map((indicator) => {
            const pct = Math.min(100, Math.round((indicator.achievement_rate ?? 0) * 100));
            return (
              <li key={indicator.id} className="py-3">
                <div className="flex flex-wrap items-start gap-3">
                  <span className="font-mono text-xs text-slate-500">{indicator.code}</span>
                  <div className="min-w-0 flex-1">
                    <p className="text-sm font-medium">{indicator.name}</p>
                    <p className="text-xs text-slate-500">{nodeName.get(indicator.node_id)}</p>
                    <dl className="mt-1 space-y-0.5 text-xs text-slate-600">
                      <div>
                        <dt className="inline font-medium">{t("indicators.source")} : </dt>
                        <dd className="inline">{indicator.source_of_verification || "–"}</dd>
                      </div>
                      {indicator.calculation && (
                        <div>
                          <dt className="inline font-medium">
                            {t("indicators.pirsFields.calculation")} :{" "}
                          </dt>
                          <dd className="inline">{indicator.calculation}</dd>
                        </div>
                      )}
                      {indicator.direction === "decrease" && (
                        <div>
                          <dt className="inline font-medium">{t("indicators.direction")} : </dt>
                          <dd className="inline">{t("indicators.decrease")}</dd>
                        </div>
                      )}
                      {indicator.common_code && (
                        <div>
                          <dt className="inline font-medium">{t("indicators.commonCode")} : </dt>
                          <dd className="inline font-mono">{indicator.common_code}</dd>
                        </div>
                      )}
                      <div>
                        <dt className="inline font-medium">{t("indicators.disaggregations")} : </dt>
                        <dd className="inline">
                          {indicator.disaggregations.length
                            ? indicator.disaggregations.map((d) => (
                                <span
                                  key={d}
                                  className="mr-1 rounded bg-slate-100 px-1.5 py-0.5 text-slate-700"
                                >
                                  {d}
                                </span>
                              ))
                            : "–"}
                        </dd>
                      </div>
                    </dl>
                  </div>
                  <div className="w-56 text-right text-xs text-slate-600">
                    <p>
                      {t("indicators.baseline")} {num(indicator.baseline)} ·{" "}
                      {t("indicators.target")} {num(indicator.target)} {indicator.unit}
                    </p>
                    <p className="text-sm font-medium text-slate-900">
                      {t("indicators.achieved")} {num(indicator.achieved)} ·{" "}
                      {formatRate(indicator.achievement_rate, i18n.language)}
                    </p>
                    <p className="mt-0.5">
                      <ProgressBadge
                        status={indicator.status}
                        expected={indicator.expected_to_date}
                        unit={indicator.unit}
                      />
                    </p>
                    <div className="mt-1 h-1.5 rounded-full bg-slate-100" aria-hidden>
                      <div
                        className="h-1.5 rounded-full bg-brand-600"
                        style={{ width: `${pct}%` }}
                      />
                    </div>
                  </div>
                  <div className="flex gap-1">
                    {canRecord && (
                      <Button
                        variant="ghost"
                        className="!px-2 !py-1 text-xs"
                        onClick={() => setValueFor(indicator.id)}
                      >
                        + {t("indicators.addValue")}
                      </Button>
                    )}
                    {canPlan && (
                      <Button
                        variant="ghost"
                        className="!px-2 !py-1 text-xs"
                        onClick={() => setDetailsFor(indicator.id)}
                      >
                        {t("indicators.editDetails")}
                      </Button>
                    )}
                    {canPlan && (
                      <Button
                        variant="ghost"
                        className="!px-2 !py-1 text-xs"
                        onClick={() => setTargetsFor(indicator.id)}
                      >
                        {t("indicators.periodTargets")}
                      </Button>
                    )}
                    {canPlan && (
                      <Button
                        variant="ghost"
                        className="!px-2 !py-1 text-xs"
                        onClick={() => setRuleFor(indicator.id)}
                      >
                        {indicator.form_rule ? "✓ " : ""}
                        {t("formRule.button")}
                      </Button>
                    )}
                    {canPlan && (
                      <Button
                        variant="ghost"
                        className="!px-2 !py-1 text-xs"
                        onClick={() => keep.mutate(indicator)}
                        disabled={keep.isPending}
                      >
                        {t("library.keep")}
                      </Button>
                    )}
                    {canPlan && (
                      <Button
                        variant="danger"
                        className="!px-2 !py-1 text-xs"
                        onClick={() => remove.mutate(indicator.id)}
                      >
                        {t("common.remove")}
                      </Button>
                    )}
                  </div>
                </div>
                {valuesOf(waiting, indicator.id).map((action) => (
                  <WaitingValue key={action.client_uuid} action={action} />
                ))}
                {indicator.period_targets.length > 0 && targetsFor !== indicator.id && (
                  <PeriodTable indicator={indicator} />
                )}
                {targetsFor === indicator.id && (
                  <div className="mt-2">
                    <TargetsForm
                      orgId={orgId}
                      projectId={projectId}
                      indicator={indicator}
                      onDone={() => setTargetsFor(null)}
                    />
                  </div>
                )}
                {detailsFor === indicator.id && (
                  <div className="mt-2">
                    <DetailsForm
                      orgId={orgId}
                      projectId={projectId}
                      indicator={indicator}
                      onDone={() => setDetailsFor(null)}
                    />
                  </div>
                )}
                {ruleFor === indicator.id && (
                  <div className="mt-2">
                    <FormRuleEditor
                      orgId={orgId}
                      projectId={projectId}
                      indicator={indicator}
                      onDone={() => setRuleFor(null)}
                    />
                  </div>
                )}
                {valueFor === indicator.id && (
                  <div className="mt-2">
                    <ValueForm
                      orgId={orgId}
                      projectId={projectId}
                      indicator={indicator}
                      onDone={() => setValueFor(null)}
                    />
                  </div>
                )}
              </li>
            );
          })}
        </ul>
      ) : (
        <p className="text-sm text-slate-500">
          {indicators.data?.length ? t("indicators.noMatch") : t("indicators.empty")}
        </p>
      )}

      {saved && (
        <p role="status" className="mt-3 text-sm text-brand-700">
          {t("library.kept", { code: saved })}
        </p>
      )}
      <ErrorText error={keep.error} />

      {canPlan && nodes.length > 0 && (
        <form
          id="indicator-add"
          onSubmit={submit}
          className="mt-5 space-y-3 border-t border-slate-100 pt-5"
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-sm font-semibold">{t("indicators.add")}</h3>
            {!libraryOpen && (
              <Button
                type="button"
                size="sm"
                variant="outline"
                onClick={() => setLibraryOpen(true)}
              >
                {t("library.open")}
              </Button>
            )}
          </div>
          {libraryOpen && (
            <IndicatorLibrary orgId={orgId} onPick={pick} onClose={() => setLibraryOpen(false)} />
          )}
          {form.common_code && (
            <p className="text-xs text-slate-600">
              {t("library.fromLibrary", { code: form.common_code })}
            </p>
          )}
          <div className="grid gap-3 sm:grid-cols-[8rem_1fr]">
            <Field label={t("indicators.code")} value={form.code} onChange={set("code")} />
            <Field
              label={t("indicators.name")}
              required
              minLength={2}
              value={form.name}
              onChange={set("name")}
            />
          </div>
          <div className="grid gap-3 sm:grid-cols-2">
            <Select
              label={t("indicators.attachedTo")}
              required
              value={form.node_id}
              onChange={set("node_id")}
            >
              <option value="" disabled>
                –
              </option>
              {nodes.map((n) => (
                <option key={n.id} value={n.id}>
                  {t(`levels.${n.level}`)} · {nodeName.get(n.id)}
                </option>
              ))}
            </Select>
            <Field
              label={t("indicators.source")}
              value={form.source_of_verification}
              onChange={set("source_of_verification")}
            />
          </div>
          <Field
            label={t("indicators.disaggregations")}
            hint={t("indicators.disaggregationsHint")}
            value={form.disaggregations}
            onChange={set("disaggregations")}
          />
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            <Field label={t("indicators.unit")} value={form.unit} onChange={set("unit")} />
            <Field
              label={t("indicators.baseline")}
              type="number"
              step="any"
              value={form.baseline}
              onChange={set("baseline")}
            />
            <Field
              label={t("indicators.target")}
              type="number"
              step="any"
              value={form.target}
              onChange={set("target")}
            />
            <Select
              label={t("indicators.aggregation")}
              value={form.aggregation}
              onChange={set("aggregation")}
            >
              {AGGREGATIONS.map((a) => (
                <option key={a} value={a}>
                  {t(`indicators.${a}`)}
                </option>
              ))}
            </Select>
            <Select
              label={t("indicators.direction")}
              value={form.direction}
              onChange={set("direction")}
            >
              <option value="increase">{t("indicators.increase")}</option>
              <option value="decrease">{t("indicators.decrease")}</option>
            </Select>
          </div>
          <ErrorText error={add.error} />
          <Button type="submit" disabled={add.isPending}>
            {t("indicators.add")}
          </Button>
        </form>
      )}
    </Card>
  );
}
