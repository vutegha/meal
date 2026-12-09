import { useState } from "react";
import { useTranslation } from "react-i18next";

import type { Itt, IttRow } from "@/lib/api";
import { formatNumber } from "@/lib/format";
import { trendSeries } from "@/lib/trend";

const W = 640;
const H = 220;
const M = { top: 12, right: 16, bottom: 28, left: 48 };

/** Courbe cible / réalisé d'un indicateur (R11). Survol : valeurs de la période. */
export function TrendChart({ itt, row }: { itt: Itt; row: IttRow }) {
  const { t, i18n } = useTranslation();
  const [hover, setHover] = useState<number | null>(null);
  const points = trendSeries(itt, row);
  const values = points.flatMap((p) => [p.target, p.actual]).filter((v) => v != null);
  if (!points.length || !values.length) {
    return <p className="text-sm text-slate-500">{t("itt.noCurve")}</p>;
  }
  const max = Math.max(...values, row.target == null ? 0 : Number(row.target)) || 1;
  const plotW = W - M.left - M.right;
  const plotH = H - M.top - M.bottom;
  const step = points.length > 1 ? plotW / (points.length - 1) : 0;
  const x = (index: number) => M.left + (points.length > 1 ? index * step : plotW / 2);
  const y = (value: number) => M.top + plotH - (value / max) * plotH;
  const path = (key: "target" | "actual") =>
    points
      .map((p, i) => {
        const value = p[key];
        return value == null ? null : `${x(i)},${y(value)}`;
      })
      .filter(Boolean)
      .map((xy, i) => `${i ? "L" : "M"}${xy}`)
      .join(" ");
  const num = (value: number | null) => (value == null ? "–" : formatNumber(value, i18n.language));
  const ticks = [0, 0.5, 1].map((f) => f * max);
  const labelEvery = Math.ceil(points.length / 8);
  const shown = hover == null ? null : points[hover];
  return (
    <figure>
      <ul className="mb-1 flex flex-wrap gap-x-4 text-xs text-slate-600">
        <li className="flex items-center gap-1.5">
          <span className="h-0.5 w-4 bg-brand-700" aria-hidden />
          {t(row.aggregation === "sum" ? "itt.actualCumulative" : "itt.actual")}
        </li>
        <li className="flex items-center gap-1.5">
          <span className="h-0 w-4 border-t-2 border-dashed border-slate-400" aria-hidden />
          {t(row.aggregation === "sum" ? "itt.targetCumulative" : "itt.target")}
        </li>
      </ul>
      <div className="relative">
        <svg
          viewBox={`0 0 ${W} ${H}`}
          className="w-full"
          role="img"
          aria-label={`${row.code} ${row.name}`}
          onMouseLeave={() => setHover(null)}
        >
          {ticks.map((value) => (
            <g key={value}>
              <line
                x1={M.left}
                x2={W - M.right}
                y1={y(value)}
                y2={y(value)}
                className="stroke-slate-200"
                strokeWidth={1}
              />
              <text
                x={M.left - 6}
                y={y(value)}
                textAnchor="end"
                dominantBaseline="middle"
                className="fill-slate-500 text-[10px]"
              >
                {num(value)}
              </text>
            </g>
          ))}
          {points.map((p, i) =>
            i % labelEvery === 0 || i === points.length - 1 ? (
              <text
                key={p.label}
                x={x(i)}
                y={H - 8}
                textAnchor="middle"
                className="fill-slate-500 text-[10px]"
              >
                {p.label}
              </text>
            ) : null,
          )}
          {hover != null && (
            <line
              x1={x(hover)}
              x2={x(hover)}
              y1={M.top}
              y2={M.top + plotH}
              className="stroke-slate-300"
              strokeWidth={1}
            />
          )}
          <path
            d={path("target")}
            fill="none"
            className="stroke-slate-400"
            strokeWidth={2}
            strokeDasharray="5 4"
          />
          <path d={path("actual")} fill="none" className="stroke-brand-700" strokeWidth={2} />
          {points.map((p, i) =>
            p.actual == null ? null : (
              <circle
                key={p.label}
                cx={x(i)}
                cy={y(p.actual)}
                r={4}
                className="fill-brand-700 stroke-white"
                strokeWidth={2}
              />
            ),
          )}
          {points.map((p, i) => (
            <rect
              key={`hit-${p.label}`}
              x={x(i) - Math.max(step, 24) / 2}
              y={M.top}
              width={Math.max(step, 24)}
              height={plotH}
              fill="transparent"
              onMouseEnter={() => setHover(i)}
            />
          ))}
        </svg>
        {shown && hover != null && (
          <div
            className="pointer-events-none absolute top-0 rounded-md border border-slate-200 bg-white px-2 py-1 text-xs shadow"
            style={{ left: `${(x(hover) / W) * 100}%`, transform: "translateX(-50%)" }}
          >
            <p className="font-medium text-slate-900">{shown.label}</p>
            <p className="text-slate-700">
              {t("itt.actual")} : {num(shown.actual)}
            </p>
            <p className="text-slate-500">
              {t("itt.target")} : {num(shown.target)}
            </p>
          </div>
        )}
      </div>
    </figure>
  );
}
