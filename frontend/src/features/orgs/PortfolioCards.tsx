import { useState } from "react";
import { useTranslation } from "react-i18next";

import { Card } from "@/components/ui";
import type { OrgDashboard, ProgressStatus } from "@/lib/api";
import { formatNumber, formatRate } from "@/lib/format";

const STATUSES: ProgressStatus[] = ["on_track", "watch", "late", "no_data", "not_due"];
// Couleurs d'état réservées (jamais une série) : toujours avec leur libellé.
const STATUS_FILL: Record<ProgressStatus, string> = {
  on_track: "bg-emerald-600",
  watch: "bg-amber-500",
  late: "bg-red-600",
  no_data: "bg-slate-300",
  not_due: "bg-slate-200",
};

/** État des indicateurs de chaque projet, comparés à l'attendu à date (R10). */
export function PortfolioIndicators({ data }: { data: OrgDashboard }) {
  const { t, i18n } = useTranslation();
  const lang = i18n.language;
  const num = (value: string | null) => (value == null ? "–" : formatNumber(value, lang));
  const totals = Object.fromEntries(
    STATUSES.map((s) => [s, data.indicators.reduce((sum, p) => sum + p[s], 0)]),
  ) as Record<ProgressStatus, number>;
  const all = STATUSES.reduce((sum, s) => sum + totals[s], 0);
  return (
    <Card title={t("portfolio.title")}>
      {all === 0 ? (
        <p className="text-sm text-slate-500">{t("portfolio.empty")}</p>
      ) : (
        <>
          <ul className="mb-3 flex flex-wrap gap-x-4 gap-y-1 text-xs text-slate-600">
            {STATUSES.map((s) => (
              <li key={s} className="flex items-center gap-1.5">
                <span className={`h-2.5 w-2.5 rounded-full ${STATUS_FILL[s]}`} aria-hidden />
                {t(`indicators.status.${s}`)} <strong className="tabular-nums">{totals[s]}</strong>
              </li>
            ))}
          </ul>
          <table className="w-full text-left text-sm">
            <caption className="sr-only">{t("portfolio.title")}</caption>
            <tbody className="divide-y divide-slate-100">
              {data.indicators.map((p) => {
                const count = STATUSES.reduce((sum, s) => sum + p[s], 0);
                return (
                  <tr key={p.project_id}>
                    <th scope="row" className="w-1/3 py-2 pr-3 font-normal">
                      <span className="font-mono text-xs text-slate-500">{p.code}</span> {p.title}
                    </th>
                    <td className="py-2">
                      {count ? (
                        <div
                          className="flex h-3 gap-0.5 overflow-hidden rounded-full"
                          role="img"
                          aria-label={STATUSES.filter((s) => p[s])
                            .map((s) => `${t(`indicators.status.${s}`)} ${p[s]}`)
                            .join(", ")}
                        >
                          {STATUSES.filter((s) => p[s]).map((s) => (
                            <div
                              key={s}
                              className={STATUS_FILL[s]}
                              style={{ width: `${(p[s] / count) * 100}%` }}
                              title={`${t(`indicators.status.${s}`)} : ${p[s]}`}
                            />
                          ))}
                        </div>
                      ) : (
                        <span className="text-xs text-slate-400">{t("portfolio.none")}</span>
                      )}
                    </td>
                    <td className="w-16 py-2 pl-3 text-right text-xs text-slate-500 tabular-nums">
                      {count}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
          {data.late_indicators.length > 0 && (
            <div className="mt-4">
              <h3 className="mb-1 text-sm font-medium text-slate-900">{t("portfolio.late")}</h3>
              <table className="w-full text-left text-sm">
                <thead className="text-xs text-slate-500">
                  <tr>
                    <th className="py-1 pr-3 font-medium">{t("portfolio.indicator")}</th>
                    <th className="py-1 pr-3 text-right font-medium">{t("itt.actual")}</th>
                    <th className="py-1 pr-3 text-right font-medium">{t("portfolio.expected")}</th>
                    <th className="py-1 font-medium">{t("itt.status")}</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {data.late_indicators.map((row) => (
                    <tr key={row.indicator_id}>
                      <td className="py-1.5 pr-3">
                        <span className="font-mono text-xs text-slate-500">
                          {row.project_code} · {row.code}
                        </span>{" "}
                        {row.name}
                      </td>
                      <td className="py-1.5 pr-3 text-right tabular-nums">{num(row.achieved)}</td>
                      <td className="py-1.5 pr-3 text-right tabular-nums">
                        {num(row.expected)} {row.unit}
                      </td>
                      <td className="py-1.5">
                        <span className="inline-flex items-center gap-1.5 text-xs">
                          <span
                            className={`h-2 w-2 rounded-full ${STATUS_FILL[row.status as ProgressStatus] ?? ""}`}
                            aria-hidden
                          />
                          {t(`indicators.status.${row.status}`)}
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </>
      )}
    </Card>
  );
}

/** Indicateurs communs : même code dans plusieurs projets, additionnés (R10). */
export function CommonIndicators({ data }: { data: OrgDashboard }) {
  const { t, i18n } = useTranslation();
  const lang = i18n.language;
  if (!data.common_indicators.length) return null;
  return (
    <Card title={t("portfolio.common")}>
      <p className="mb-3 text-sm text-slate-600">{t("portfolio.commonIntro")}</p>
      <ul className="space-y-3">
        {data.common_indicators.map((item) => (
          <li key={`${item.common_code}-${item.unit}`} className="text-sm">
            <div className="flex flex-wrap items-baseline gap-x-2">
              <span className="font-mono text-xs text-slate-500">{item.common_code}</span>
              <span className="font-medium text-slate-900">{item.name}</span>
              <span className="text-xs text-slate-500">{item.projects.join(", ")}</span>
              <span className="ml-auto tabular-nums">
                {item.additive
                  ? `${formatNumber(item.achieved ?? "0", lang)} / ${
                      item.target == null ? "–" : formatNumber(item.target, lang)
                    } ${item.unit}`
                  : t("portfolio.notAdditive")}
              </span>
            </div>
            {item.achievement_rate != null && (
              <div className="mt-1 flex items-center gap-2">
                <div className="h-1.5 flex-1 rounded-full bg-slate-100" aria-hidden>
                  <div
                    className="h-1.5 rounded-full bg-brand-600"
                    style={{ width: `${Math.min(100, item.achievement_rate * 100)}%` }}
                  />
                </div>
                <span className="w-12 text-right text-xs text-slate-600 tabular-nums">
                  {formatRate(item.achievement_rate, lang)}
                </span>
              </div>
            )}
          </li>
        ))}
      </ul>
    </Card>
  );
}

const KIND_FILL = { execution: "fill-brand-700", response: "fill-mango-500" } as const;
const KIND_DOT = { execution: "bg-brand-700", response: "bg-mango-500" } as const;

/**
 * Carte des lieux (R11) : positions arrondies à environ 1 km, sans fond de carte (aucune
 * position envoyée à un service extérieur). Le nombre d'exécutions ou de réponses, jamais
 * de personnes.
 */
export function PlacesMap({ data }: { data: OrgDashboard }) {
  const { t, i18n } = useTranslation();
  const [active, setActive] = useState<number | null>(null);
  const points = data.points;
  if (!points.length) return null;
  const lats = points.map((p) => p.latitude);
  const lons = points.map((p) => p.longitude);
  const pad = 0.05;
  const [minLat, maxLat] = [Math.min(...lats) - pad, Math.max(...lats) + pad];
  const [minLon, maxLon] = [Math.min(...lons) - pad, Math.max(...lons) + pad];
  const width = 640;
  const height = Math.max(
    220,
    Math.min(360, (width * (maxLat - minLat)) / Math.max(maxLon - minLon, 0.01)),
  );
  const x = (lon: number) => ((lon - minLon) / (maxLon - minLon)) * width;
  const y = (lat: number) => height - ((lat - minLat) / (maxLat - minLat)) * height;
  const max = Math.max(...points.map((p) => p.count));
  const radius = (count: number) => 4 + 10 * Math.sqrt(count / max);
  const shown = active == null ? null : points[active];
  const coord = (value: number) => value.toFixed(2);
  return (
    <Card title={t("portfolio.map")}>
      <p className="mb-2 text-sm text-slate-600">{t("portfolio.mapIntro")}</p>
      <ul className="mb-2 flex flex-wrap gap-x-4 text-xs text-slate-600">
        {(["execution", "response"] as const)
          .filter((kind) => points.some((p) => p.kind === kind))
          .map((kind) => (
            <li key={kind} className="flex items-center gap-1.5">
              <span className={`h-2.5 w-2.5 rounded-full ${KIND_DOT[kind]}`} aria-hidden />
              {t(`portfolio.kinds.${kind}`)}
            </li>
          ))}
      </ul>
      <div className="relative">
        <svg
          viewBox={`-16 -16 ${width + 32} ${height + 32}`}
          className="w-full rounded-lg bg-slate-50"
          role="img"
          aria-label={t("portfolio.map")}
          onMouseLeave={() => setActive(null)}
        >
          {[0.25, 0.5, 0.75].map((f) => (
            <g key={f} className="stroke-slate-200" strokeWidth={1}>
              <line x1={0} x2={width} y1={height * f} y2={height * f} />
              <line y1={0} y2={height} x1={width * f} x2={width * f} />
            </g>
          ))}
          {points.map((p, index) => (
            <g key={index}>
              <circle
                cx={x(p.longitude)}
                cy={y(p.latitude)}
                r={radius(p.count)}
                className={`${KIND_FILL[p.kind]} stroke-white`}
                strokeWidth={2}
                fillOpacity={0.85}
              />
              <circle
                cx={x(p.longitude)}
                cy={y(p.latitude)}
                r={Math.max(12, radius(p.count) + 4)}
                fill="transparent"
                onMouseEnter={() => setActive(index)}
                onFocus={() => setActive(index)}
                tabIndex={0}
                aria-label={`${p.label || t("portfolio.unnamed")} : ${p.count}`}
              />
            </g>
          ))}
        </svg>
        {shown && (
          <div
            className="pointer-events-none absolute rounded-md border border-slate-200 bg-white px-2 py-1 text-xs shadow"
            style={{
              left: `${((x(shown.longitude) + 16) / (width + 32)) * 100}%`,
              top: `${((y(shown.latitude) + 16) / (height + 32)) * 100}%`,
              transform: "translate(-50%, calc(-100% - 14px))",
            }}
          >
            <p className="font-medium text-slate-900">{shown.label || t("portfolio.unnamed")}</p>
            <p className="text-slate-600">
              {t(`portfolio.count.${shown.kind}`, { count: shown.count })}
            </p>
            <p className="text-slate-400">
              {coord(shown.latitude)}, {coord(shown.longitude)}
            </p>
          </div>
        )}
      </div>
      <details className="mt-2 text-sm">
        <summary className="cursor-pointer text-brand-700">{t("portfolio.table")}</summary>
        <table className="mt-2 w-full text-left text-xs">
          <thead className="text-slate-500">
            <tr>
              <th className="py-1 pr-2 font-medium">{t("orgDashboard.location")}</th>
              <th className="py-1 pr-2 font-medium">{t("portfolio.kind")}</th>
              <th className="py-1 pr-2 text-right font-medium">{t("portfolio.number")}</th>
              <th className="py-1 font-medium">{t("portfolio.position")}</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {points.map((p, index) => (
              <tr key={index}>
                <td className="py-1 pr-2">{p.label || t("portfolio.unnamed")}</td>
                <td className="py-1 pr-2">{t(`portfolio.kinds.${p.kind}`)}</td>
                <td className="py-1 pr-2 text-right tabular-nums">
                  {formatNumber(p.count, i18n.language)}
                </td>
                <td className="py-1 tabular-nums">
                  {coord(p.latitude)}, {coord(p.longitude)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </details>
    </Card>
  );
}
