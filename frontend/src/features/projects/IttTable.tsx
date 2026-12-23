import { useMutation, useQuery } from "@tanstack/react-query";
import { Fragment, useState } from "react";
import { useTranslation } from "react-i18next";

import { Icon } from "@/components/icons";
import { Button, ErrorText, Select } from "@/components/ui";
import type { Itt, IttFormat, IttStep } from "@/lib/api";
import { formatNumber, formatRate } from "@/lib/format";

import { type IttSource, projectIttSource } from "./ittSource";
import { ProgressBadge } from "./ProgressBadge";
import { TrendChart } from "./TrendChart";

const FORMATS: { format: IttFormat; label: string }[] = [
  { format: "xlsx", label: "Excel" },
  { format: "docx", label: "Word" },
  { format: "pdf", label: "PDF" },
];

/** Boutons d'export du tableau de suivi, pour la liste des indicateurs et pour le tableau. */
export function IttExport({ source, step }: { source: IttSource; step: IttStep }) {
  const { t } = useTranslation();
  const exportFile = useMutation({
    mutationFn: (format: IttFormat) => source.exportFile(step, format),
  });
  return (
    <div>
      <div role="group" aria-label={t("itt.export")} className="flex flex-wrap items-center gap-2">
        <span className="text-sm text-slate-600">{t("itt.export")}</span>
        {FORMATS.map(({ format, label }) => (
          <Button
            key={format}
            type="button"
            variant={format === "xlsx" ? "primary" : "outline"}
            onClick={() => exportFile.mutate(format)}
            disabled={exportFile.isPending}
          >
            <Icon name="download" />
            {label}
          </Button>
        ))}
      </div>
      <ErrorText error={exportFile.error} />
    </div>
  );
}

/**
 * Tableau de suivi des indicateurs (ITT) : pour chaque période, cible, réalisé, taux et écart,
 * puis la ventilation saisie (sexe, âge…). Le même tableau s'exporte en Excel, Word ou PDF.
 */
export function IttTable({
  orgId,
  projectId,
  source,
  initial,
}: {
  orgId?: string;
  projectId?: string;
  source?: IttSource;
  /** Tableau déjà chargé pour l'étape par défaut (page de consultation). */
  initial?: Itt;
}) {
  const { t, i18n } = useTranslation();
  const from = source ?? projectIttSource(orgId ?? "", projectId ?? "");
  const [step, setStep] = useState<IttStep>("quarter");
  const itt = useQuery({
    queryKey: [...from.queryKey, step],
    queryFn: () => from.load(step),
    initialData: step === "quarter" ? initial : undefined,
  });
  const num = (value: string | null | undefined) => formatNumber(value ?? null, i18n.language);
  const data = itt.data;
  const [curveId, setCurveId] = useState("");
  const curve = data?.rows.find((r) => r.indicator_id === curveId) ?? data?.rows[0];

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-end gap-3">
        <Select
          label={t("itt.step")}
          value={step}
          onChange={(e) => setStep(e.target.value as IttStep)}
        >
          <option value="month">{t("itt.month")}</option>
          <option value="quarter">{t("itt.quarter")}</option>
          <option value="year">{t("itt.year")}</option>
        </Select>
        <p className="max-w-xl text-xs text-slate-500">{t("itt.intro")}</p>
      </div>
      <IttExport source={from} step={step} />
      <ErrorText error={itt.error} />
      {data && (
        <div className="overflow-x-auto">
          <table className="min-w-full border-collapse text-xs">
            <thead>
              <tr className="bg-brand-700 text-white">
                <th rowSpan={2} className="sticky left-0 z-10 bg-brand-700 px-2 py-1 text-left">
                  {t("indicators.name")}
                </th>
                <th rowSpan={2} className="px-2 py-1 text-right">
                  {t("indicators.baseline")}
                </th>
                <th rowSpan={2} className="px-2 py-1 text-right">
                  {t("itt.finalTarget")}
                </th>
                {data.periods.map((p) => (
                  <th key={p.start} colSpan={4} className="border-l border-white/30 px-2 py-1">
                    {p.label}
                  </th>
                ))}
                <th rowSpan={2} className="border-l border-white/30 px-2 py-1 text-right">
                  {t("itt.cumulative")}
                </th>
                <th rowSpan={2} className="px-2 py-1">
                  {t("itt.status")}
                </th>
              </tr>
              <tr className="bg-brand-600 text-white">
                {data.periods.map((p) => (
                  <Fragment key={p.start}>
                    <th className="border-l border-white/30 px-2 py-0.5 font-normal">
                      {t("itt.target")}
                    </th>
                    <th className="px-2 py-0.5 font-normal">{t("itt.actual")}</th>
                    <th className="px-2 py-0.5 font-normal">%</th>
                    <th className="px-2 py-0.5 font-normal">{t("itt.gap")}</th>
                  </Fragment>
                ))}
              </tr>
            </thead>
            <tbody>
              {data.rows.map((row) => (
                <Fragment key={row.indicator_id}>
                  <tr className="border-t border-slate-200 align-top">
                    <td className="sticky left-0 z-10 min-w-56 bg-white px-2 py-1">
                      <span className="font-mono text-slate-500">{row.code}</span>{" "}
                      <span className="font-medium">{row.name}</span>
                      {row.unit && <span className="text-slate-500"> ({row.unit})</span>}
                      {row.missing_breakdown.length > 0 && (
                        <p className="text-amber-700">
                          {t("itt.missingBreakdown", { list: row.missing_breakdown.join(", ") })}
                        </p>
                      )}
                    </td>
                    <td className="px-2 py-1 text-right tabular-nums">{num(row.baseline)}</td>
                    <td className="px-2 py-1 text-right tabular-nums">{num(row.target)}</td>
                    {row.cells.map((cell, index) => (
                      <Fragment key={index}>
                        <td className="border-l border-slate-100 px-2 py-1 text-right tabular-nums text-slate-500">
                          {num(cell.target)}
                        </td>
                        <td className="px-2 py-1 text-right font-medium tabular-nums">
                          {num(cell.actual)}
                        </td>
                        <td className="px-2 py-1 text-right tabular-nums">
                          {cell.rate == null ? "" : formatRate(cell.rate, i18n.language)}
                        </td>
                        <td
                          className={`px-2 py-1 text-right tabular-nums ${
                            cell.gap != null && Number(cell.gap) < 0 ? "text-red-700" : ""
                          }`}
                        >
                          {num(cell.gap)}
                        </td>
                      </Fragment>
                    ))}
                    <td className="border-l border-slate-100 px-2 py-1 text-right font-medium tabular-nums">
                      {num(row.cumulative)}
                      {row.rate != null && (
                        <span className="block font-normal text-slate-500">
                          {formatRate(row.rate, i18n.language)}
                        </span>
                      )}
                    </td>
                    <td className="px-2 py-1">
                      <ProgressBadge
                        status={row.status}
                        expected={row.expected_to_date}
                        unit={row.unit}
                      />
                    </td>
                  </tr>
                  {row.breakdown.map((part) => (
                    <tr
                      key={`${part.dimension}-${part.category}`}
                      className="bg-slate-50 text-slate-600"
                    >
                      <td className="sticky left-0 z-10 bg-slate-50 py-0.5 pl-6 pr-2">
                        {part.dimension} : {part.category}
                      </td>
                      <td />
                      <td />
                      {part.cells.map((value, index) => (
                        <Fragment key={index}>
                          <td className="border-l border-slate-100" />
                          <td className="px-2 py-0.5 text-right tabular-nums">{num(value)}</td>
                          <td />
                          <td />
                        </Fragment>
                      ))}
                      <td className="border-l border-slate-100 px-2 py-0.5 text-right tabular-nums">
                        {num(part.cumulative)}
                      </td>
                      <td />
                    </tr>
                  ))}
                </Fragment>
              ))}
            </tbody>
          </table>
          {data.truncated && <p className="mt-2 text-xs text-slate-500">{t("itt.truncated")}</p>}
        </div>
      )}
      {data && curve && (
        <div className="rounded-lg border border-slate-200 p-3">
          <div className="mb-2 flex flex-wrap items-end gap-3">
            <h3 className="text-sm font-medium text-slate-900">{t("itt.curve")}</h3>
            <Select
              label={t("indicators.name")}
              value={curve.indicator_id}
              onChange={(e) => setCurveId(e.target.value)}
            >
              {data.rows.map((r) => (
                <option key={r.indicator_id} value={r.indicator_id}>
                  {r.code} {r.name}
                </option>
              ))}
            </Select>
          </div>
          <TrendChart itt={data} row={curve} />
        </div>
      )}
    </div>
  );
}
