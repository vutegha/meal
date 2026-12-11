import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type ReactNode, useRef, useState } from "react";
import { useTranslation } from "react-i18next";

import { Button, Card, ErrorText, Field, FileButton, Select } from "@/components/ui";
import type { CollectionForm, FormField, Project } from "@/lib/api";
import { formatNumber } from "@/lib/format";
import { formsApi } from "@/lib/formsApi";
import {
  type MapConfig,
  type MapFilters,
  type MapRender,
  type PointLayer,
  type ProjectMap,
  type ZoneLayer,
  mapsApi,
} from "@/lib/mapsApi";
import { categoryStyle, classColors, NO_DATA } from "@/lib/mapStyle";
import { MapCanvas, Marker } from "./MapCanvas";

type Draft = Omit<ProjectMap, "id" | "created_at">;

const EMPTY: Draft = {
  title: "",
  description: "",
  config: { points: [], filters: [], min_count: 1, precision: "100m" },
};

export function MapsTab({ orgId, project }: { orgId: string; project: Project }) {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const maps = useQuery({
    queryKey: ["orgs", orgId, "projects", project.id, "maps"],
    queryFn: () => mapsApi.list(orgId, project.id),
  });
  const [selected, setSelected] = useState<string | null>(null);
  const [editing, setEditing] = useState<ProjectMap | "new" | null>(null);
  const remove = useMutation({
    mutationFn: (id: string) => mapsApi.remove(orgId, project.id, id),
    onSuccess: () => {
      setSelected(null);
      return queryClient.invalidateQueries({
        queryKey: ["orgs", orgId, "projects", project.id, "maps"],
      });
    },
  });
  const list = maps.data ?? [];
  const current = list.find((m) => m.id === selected) ?? list[0];

  if (editing)
    return (
      <MapEditor
        orgId={orgId}
        projectId={project.id}
        initial={editing === "new" ? null : editing}
        onDone={(saved) => {
          setEditing(null);
          if (saved) setSelected(saved.id);
        }}
      />
    );

  return (
    <div className="space-y-4">
      <Card title={t("maps.title")}>
        <p className="text-sm text-slate-600">{t("maps.intro")}</p>
        <div className="mt-3 flex flex-wrap items-center gap-2">
          {list.map((m) => (
            <button
              key={m.id}
              type="button"
              onClick={() => setSelected(m.id)}
              className={
                m.id === current?.id
                  ? "rounded-full bg-brand-700 px-3 py-1 text-sm font-medium text-white"
                  : "rounded-full border border-slate-300 bg-white px-3 py-1 text-sm text-slate-700 hover:bg-slate-50"
              }
            >
              {m.title}
            </button>
          ))}
          <Button variant="outline" onClick={() => setEditing("new")}>
            + {t("maps.new")}
          </Button>
        </div>
        {maps.isSuccess && !list.length && (
          <p className="mt-3 text-sm text-slate-500">{t("maps.empty")}</p>
        )}
        <ErrorText error={maps.error ?? remove.error} />
      </Card>
      {current && (
        <MapView
          key={current.id}
          orgId={orgId}
          projectId={project.id}
          map={current}
          actions={
            <>
              <Button variant="ghost" onClick={() => setEditing(current)}>
                {t("maps.edit")}
              </Button>
              <Button
                variant="ghost"
                className="text-red-700"
                onClick={() => window.confirm(t("maps.confirmDelete")) && remove.mutate(current.id)}
              >
                {t("maps.delete")}
              </Button>
            </>
          }
        />
      )}
    </div>
  );
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-lg border border-slate-200 bg-white px-3 py-2">
      <p className="text-xs text-slate-500">{label}</p>
      <p className="text-xl font-semibold tabular-nums text-slate-900">{value}</p>
    </div>
  );
}

async function downloadPng(svg: SVGSVGElement, filename: string) {
  const clone = svg.cloneNode(true) as SVGSVGElement;
  const [, , w, h] = (svg.getAttribute("viewBox") ?? "0 0 800 600").split(" ").map(Number);
  clone.setAttribute("width", String(w));
  clone.setAttribute("height", String(h));
  const text = new XMLSerializer().serializeToString(clone);
  const img = new Image();
  img.src = `data:image/svg+xml;charset=utf-8,${encodeURIComponent(text)}`;
  await img.decode();
  const canvas = document.createElement("canvas");
  canvas.width = w * 2;
  canvas.height = h * 2;
  const ctx = canvas.getContext("2d")!;
  ctx.fillStyle = "#ffffff";
  ctx.fillRect(0, 0, canvas.width, canvas.height);
  ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
  const link = document.createElement("a");
  link.download = filename;
  link.href = canvas.toDataURL("image/png");
  link.click();
}

export function MapView({
  orgId,
  projectId,
  map,
  actions,
}: {
  orgId: string;
  projectId: string;
  map: Draft;
  actions?: ReactNode;
}) {
  const { t, i18n } = useTranslation();
  const [filters, setFilters] = useState<MapFilters>({ values: {}, zones: [] });
  const [hidden, setHidden] = useState<Set<string>>(new Set());
  const svg = useRef<SVGSVGElement>(null);
  const render = useQuery({
    queryKey: ["orgs", orgId, "projects", projectId, "map-render", map.config, filters],
    queryFn: () => mapsApi.render(orgId, projectId, map.config, filters),
    placeholderData: keepPreviousData,
  });
  const data = render.data;
  const toggleZone = (name: string) =>
    setFilters((f) => ({
      ...f,
      zones: f.zones?.includes(name)
        ? f.zones.filter((z) => z !== name)
        : [...(f.zones ?? []), name],
    }));
  const n = (value: number) => formatNumber(value, i18n.language);

  return (
    <Card>
      <div className="flex flex-wrap items-start gap-2">
        <div className="min-w-0 flex-1">
          <h2 className="text-lg font-semibold text-slate-900">{map.title || t("maps.preview")}</h2>
          {map.description && <p className="text-sm text-slate-600">{map.description}</p>}
        </div>
        {data && (
          <Button
            variant="ghost"
            onClick={() =>
              svg.current && void downloadPng(svg.current, `${map.title || "carte"}.png`)
            }
          >
            ⬇ {t("maps.downloadImage")}
          </Button>
        )}
        {actions}
      </div>
      <ErrorText error={render.error} />
      {data && (
        <>
          <div className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-4">
            <Stat label={t("maps.kpiResponses")} value={n(data.responses)} />
            {data.measure && (
              <Stat
                label={t("maps.kpiZones")}
                value={`${n(data.zones_covered)} / ${n(data.zones.length)}`}
              />
            )}
            {data.layers.map((layer, i) => (
              <Stat
                key={i}
                label={layer.title}
                value={n(layer.categories.reduce((sum, c) => sum + c.count, 0))}
              />
            ))}
          </div>
          <div className="mt-3 grid gap-4 lg:grid-cols-[15rem_1fr]">
            <aside className="order-2 space-y-3 text-sm lg:order-1">
              <p className="font-medium text-slate-900">{t("maps.filters")}</p>
              <Field
                label={t("maps.dateFrom")}
                type="date"
                value={filters.date_from ?? ""}
                onChange={(e) => setFilters((f) => ({ ...f, date_from: e.target.value || null }))}
              />
              <Field
                label={t("maps.dateTo")}
                type="date"
                value={filters.date_to ?? ""}
                onChange={(e) => setFilters((f) => ({ ...f, date_to: e.target.value || null }))}
              />
              {data.filters.map((filter) => {
                const chosen = filters.values?.[filter.id] ?? [];
                return (
                  <fieldset key={filter.id} className="space-y-1">
                    <legend className="text-sm font-medium text-slate-700">{filter.label}</legend>
                    {filter.options.map((option) => (
                      <label key={option} className="flex items-center gap-2 text-slate-700">
                        <input
                          type="checkbox"
                          checked={chosen.includes(option)}
                          onChange={(e) =>
                            setFilters((f) => ({
                              ...f,
                              values: {
                                ...f.values,
                                [filter.id]: e.target.checked
                                  ? [...chosen, option]
                                  : chosen.filter((c) => c !== option),
                              },
                            }))
                          }
                        />
                        {option}
                      </label>
                    ))}
                  </fieldset>
                );
              })}
              {data.boundary && (
                <div className="space-y-1">
                  <p className="text-sm font-medium text-slate-700">{t("maps.zonesFilter")}</p>
                  {filters.zones?.length ? (
                    <div className="flex flex-wrap gap-1">
                      {filters.zones.map((z) => (
                        <button
                          key={z}
                          type="button"
                          className="rounded-full bg-slate-100 px-2 py-0.5 text-xs text-slate-700 hover:bg-slate-200"
                          onClick={() => toggleZone(z)}
                        >
                          {z} ×
                        </button>
                      ))}
                    </div>
                  ) : (
                    <p className="text-xs text-slate-500">{t("maps.zonesHint")}</p>
                  )}
                </div>
              )}
              {(filters.date_from ||
                filters.date_to ||
                filters.zones?.length ||
                Object.values(filters.values ?? {}).some((v) => v.length)) && (
                <Button variant="ghost" onClick={() => setFilters({ values: {}, zones: [] })}>
                  {t("maps.clearFilters")}
                </Button>
              )}
            </aside>
            <div className="order-1 min-w-0 space-y-3 lg:order-2">
              <MapCanvas
                data={data}
                hiddenCategories={hidden}
                selectedZones={filters.zones ?? []}
                onToggleZone={toggleZone}
                svgRef={svg}
              />
              <Legend
                data={data}
                hidden={hidden}
                onToggle={(key) =>
                  setHidden((h) => {
                    const next = new Set(h);
                    if (next.has(key)) next.delete(key);
                    else next.add(key);
                    return next;
                  })
                }
                minCount={map.config.min_count ?? 1}
              />
              <p className="text-xs text-slate-500">
                {t(map.config.precision === "1km" ? "maps.precision1km" : "maps.precision100m")}
              </p>
              <ZoneTable data={data} />
            </div>
          </div>
        </>
      )}
      {render.isPending && <p className="mt-3 text-sm text-slate-500">{t("common.loading")}</p>}
    </Card>
  );
}

function Legend({
  data,
  hidden,
  onToggle,
  minCount,
}: {
  data: MapRender;
  hidden: Set<string>;
  onToggle: (key: string) => void;
  minCount: number;
}) {
  const { t, i18n } = useTranslation();
  const colors = classColors(data.breaks.length + 1);
  const f = (v: number) => formatNumber(v, i18n.language) + (data.unit ? ` ${data.unit}` : "");
  const label = (i: number) => {
    const b = data.breaks;
    if (!b.length) return t("maps.allValues");
    if (i === 0) return `< ${f(b[0])}`;
    if (i === b.length) return `≥ ${f(b[b.length - 1])}`;
    return `${f(b[i - 1])} – ${f(b[i])}`;
  };
  const other = t("maps.other");
  return (
    <div className="flex flex-wrap gap-x-8 gap-y-3 text-xs text-slate-700">
      {data.measure && (
        <div>
          <p className="mb-1 font-medium text-slate-900">
            {data.zone_title || t(`maps.measures.${data.measure}`)}
          </p>
          <ul className="space-y-0.5">
            {colors.map((color, i) => (
              <li key={i} className="flex items-center gap-2">
                <span className="h-3 w-5 rounded-sm" style={{ background: color }} aria-hidden />
                {label(i)}
              </li>
            ))}
            <li className="flex items-center gap-2">
              <span className="h-3 w-5 rounded-sm" style={{ background: NO_DATA }} aria-hidden />
              {t("maps.noData")}
            </li>
            {data.zones.some((z) => z.hidden) && (
              <li className="flex items-center gap-2">
                <span
                  className="h-3 w-5 rounded-sm"
                  style={{
                    background: `repeating-linear-gradient(45deg, ${NO_DATA} 0 3px, #b8bec6 3px 5px)`,
                  }}
                  aria-hidden
                />
                {t("maps.hiddenLegend", { count: minCount })}
              </li>
            )}
          </ul>
        </div>
      )}
      {data.layers.map((layer, li) => (
        <div key={li}>
          <p className="mb-1 font-medium text-slate-900">{layer.title}</p>
          <ul className="space-y-0.5">
            {layer.categories.map((c, ci) => {
              const style = categoryStyle(ci, c.label, other);
              const key = `${li}:${c.label}`;
              const off = hidden.has(key);
              return (
                <li key={c.label}>
                  <button
                    type="button"
                    aria-pressed={!off}
                    onClick={() => onToggle(key)}
                    className={`flex items-center gap-2 rounded px-1 hover:bg-slate-100 ${off ? "opacity-40" : ""}`}
                  >
                    <svg width="14" height="14" viewBox="0 0 14 14" aria-hidden>
                      <Marker shape={style.shape} x={7} y={7} r={5} color={style.color} ring={1} />
                    </svg>
                    {c.label}
                    <span className="tabular-nums text-slate-500">
                      {formatNumber(c.count, i18n.language)}
                    </span>
                  </button>
                </li>
              );
            })}
          </ul>
          {layer.truncated && <p className="mt-1 text-slate-500">{t("maps.truncated")}</p>}
        </div>
      ))}
    </div>
  );
}

function ZoneTable({ data }: { data: MapRender }) {
  const { t, i18n } = useTranslation();
  if (!data.measure) return null;
  const rows = [...data.zones].sort((a, b) => (b.value ?? -1) - (a.value ?? -1));
  return (
    <details className="text-sm">
      <summary className="cursor-pointer text-brand-700">{t("maps.table")}</summary>
      <table className="mt-2 w-full text-left text-xs">
        <thead className="text-slate-500">
          <tr>
            <th className="py-1 pr-2 font-medium">{t("maps.zone")}</th>
            <th className="py-1 pr-2 text-right font-medium">
              {data.zone_title || t(`maps.measures.${data.measure}`)}
            </th>
            <th className="py-1 text-right font-medium">{t("maps.responsesColumn")}</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100">
          {rows.map((z) => (
            <tr key={z.name}>
              <td className="py-1 pr-2">{z.name}</td>
              <td className="py-1 pr-2 text-right tabular-nums">
                {z.hidden
                  ? t("maps.hiddenShort")
                  : z.value != null
                    ? `${formatNumber(z.value, i18n.language)}${data.unit ? ` ${data.unit}` : ""}`
                    : "–"}
              </td>
              <td className="py-1 text-right tabular-nums">
                {formatNumber(z.count, i18n.language)}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </details>
  );
}

// --- Éditeur --------------------------------------------------------------------------------

const ofType = (form: CollectionForm | undefined, types: string[]) =>
  (form?.fields ?? []).filter((f: FormField) => types.includes(f.type));

function MapEditor({
  orgId,
  projectId,
  initial,
  onDone,
}: {
  orgId: string;
  projectId: string;
  initial: ProjectMap | null;
  onDone: (saved: ProjectMap | null) => void;
}) {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const [draft, setDraft] = useState<Draft>(
    initial
      ? { title: initial.title, description: initial.description, config: initial.config }
      : EMPTY,
  );
  const [warnings, setWarnings] = useState<string[]>([]);
  const forms = useQuery({
    queryKey: ["orgs", orgId, "projects", projectId, "forms"],
    queryFn: () => formsApi.list(orgId, projectId),
  });
  const boundaries = useQuery({
    queryKey: ["orgs", orgId, "map-boundaries"],
    queryFn: () => mapsApi.boundaries(orgId),
  });
  const config = draft.config;
  const setConfig = (patch: Partial<MapConfig>) =>
    setDraft((d) => ({ ...d, config: { ...d.config, ...patch } }));
  const formList = forms.data ?? [];
  const form = (id: string | undefined) => formList.find((f) => f.id === id);

  const upload = useMutation({
    mutationFn: (files: File[]) => {
      const main = files.find((f) => /\.shp$/i.test(f.name)) ?? files[0];
      return mapsApi.uploadBoundaries(orgId, files, main.name.replace(/\.[a-z0-9]+$/i, ""));
    },
    onSuccess: async (b) => {
      setWarnings(b.warnings ?? []);
      await queryClient.invalidateQueries({ queryKey: ["orgs", orgId, "map-boundaries"] });
      setConfig({ boundary_id: b.id });
    },
  });
  const save = useMutation({
    mutationFn: () =>
      initial
        ? mapsApi.update(orgId, projectId, initial.id, draft)
        : mapsApi.create(orgId, projectId, draft),
    onSuccess: async (saved) => {
      await queryClient.invalidateQueries({
        queryKey: ["orgs", orgId, "projects", projectId, "maps"],
      });
      onDone(saved);
    },
  });

  const zones = config.zones ?? null;
  const setZones = (patch: Partial<ZoneLayer> | null) =>
    setConfig({ zones: patch === null ? null : ({ ...zones, ...patch } as ZoneLayer) });
  const zoneForm = form(zones?.form_id);
  const joinValue = !zones
    ? "pos:"
    : zones.join === "field"
      ? `name:${zones.join_key}`
      : zones.position_key
        ? `gps:${zones.position_key}`
        : "pos:";
  const measureValue = !zones
    ? "count"
    : zones.measure === "count"
      ? "count"
      : `${zones.measure}:${zones.value_key ?? ""}`;
  const valueField = zoneForm?.fields.find((f) => f.key === zones?.value_key);

  const points = config.points ?? [];
  const setPoint = (index: number, patch: Partial<PointLayer>) =>
    setConfig({ points: points.map((p, i) => (i === index ? { ...p, ...patch } : p)) });
  const filters = config.filters ?? [];

  const previewable = !!formList.length && (points.length > 0 || (zones && config.boundary_id));

  return (
    <div className="space-y-4">
      <Card title={initial ? t("maps.editTitle") : t("maps.new")}>
        <div className="grid gap-3 md:grid-cols-2">
          <Field
            label={t("maps.mapTitle")}
            value={draft.title}
            onChange={(e) => setDraft((d) => ({ ...d, title: e.target.value }))}
          />
          <Field
            label={t("maps.description")}
            value={draft.description ?? ""}
            onChange={(e) => setDraft((d) => ({ ...d, description: e.target.value }))}
          />
        </div>
        {forms.isSuccess && !formList.length && (
          <p className="mt-3 text-sm text-amber-800">{t("maps.noForms")}</p>
        )}

        <Section title={t("maps.boundaries")} hint={t("maps.boundariesHint")}>
          <div className="flex flex-wrap items-end gap-3">
            <div className="min-w-56 flex-1">
              <Select
                label={t("maps.boundary")}
                value={config.boundary_id ?? ""}
                onChange={(e) =>
                  setConfig({
                    boundary_id: e.target.value || null,
                    zones: e.target.value ? zones : null,
                  })
                }
              >
                <option value="">{t("maps.noBoundary")}</option>
                {(boundaries.data ?? []).map((b) => (
                  <option key={b.id} value={b.id}>
                    {b.name} ({t("maps.zonesCount", { count: b.feature_count })})
                  </option>
                ))}
              </Select>
            </div>
            <FileButton
              label={upload.isPending ? t("common.loading") : t("maps.importBoundaries")}
              accept=".geojson,.json,.zip,.shp,.shx,.dbf,.prj,.cpg,.gpkg"
              multiple
              disabled={upload.isPending}
              onFiles={(files) => upload.mutate(files)}
            />
          </div>
          {warnings.map((w) => (
            <p key={w} className="text-xs text-amber-800">
              {w}
            </p>
          ))}
          <ErrorText error={upload.error} />
        </Section>

        <Section title={t("maps.zoneLayer")} hint={t("maps.zoneLayerHint")}>
          <label className="flex items-center gap-2 text-sm">
            <input
              type="checkbox"
              checked={!!zones}
              disabled={!config.boundary_id || !formList.length}
              onChange={(e) =>
                setConfig({
                  zones: e.target.checked
                    ? {
                        form_id: formList[0].id,
                        join: "position",
                        measure: "count",
                        classes: 5,
                        title: "",
                      }
                    : null,
                })
              }
            />
            {t("maps.colorZones")}
          </label>
          {zones && (
            <div className="grid gap-3 md:grid-cols-2">
              <Select
                label={t("maps.form")}
                value={zones.form_id}
                onChange={(e) =>
                  setZones({
                    form_id: e.target.value,
                    join: "position",
                    join_key: null,
                    position_key: null,
                    measure: "count",
                    value_key: null,
                    value_option: null,
                  })
                }
              >
                {formList.map((f) => (
                  <option key={f.id} value={f.id}>
                    {f.title}
                  </option>
                ))}
              </Select>
              <Select
                label={t("maps.join")}
                value={joinValue}
                onChange={(e) => {
                  const [kind, key] = e.target.value.split(":");
                  setZones(
                    kind === "name"
                      ? { join: "field", join_key: key, position_key: null }
                      : { join: "position", join_key: null, position_key: key || null },
                  );
                }}
              >
                <option value="pos:">{t("maps.joinResponse")}</option>
                {ofType(zoneForm, ["geopoint"]).map((f) => (
                  <option key={f.key} value={`gps:${f.key}`}>
                    {t("maps.joinGps", { label: f.label })}
                  </option>
                ))}
                {ofType(zoneForm, ["text", "select"]).map((f) => (
                  <option key={f.key} value={`name:${f.key}`}>
                    {t("maps.joinName", { label: f.label })}
                  </option>
                ))}
              </Select>
              <Select
                label={t("maps.measure")}
                value={measureValue}
                onChange={(e) => {
                  const [measure, key] = e.target.value.split(":") as [
                    ZoneLayer["measure"],
                    string,
                  ];
                  const field = zoneForm?.fields.find((f) => f.key === key);
                  setZones({
                    measure,
                    value_key: key || null,
                    value_option: field && field.type !== "yesno" ? field.options[0] : null,
                  });
                }}
              >
                <option value="count">{t("maps.measures.count")}</option>
                {ofType(zoneForm, ["number", "integer"]).flatMap((f) => [
                  <option key={`s-${f.key}`} value={`sum:${f.key}`}>
                    {t("maps.measureSum", { label: f.label })}
                  </option>,
                  <option key={`m-${f.key}`} value={`mean:${f.key}`}>
                    {t("maps.measureMean", { label: f.label })}
                  </option>,
                ])}
                {ofType(zoneForm, ["select", "multiselect", "yesno"]).map((f) => (
                  <option key={`p-${f.key}`} value={`percent:${f.key}`}>
                    {t("maps.measurePercent", { label: f.label })}
                  </option>
                ))}
              </Select>
              {zones.measure === "percent" && valueField && valueField.type !== "yesno" && (
                <Select
                  label={t("maps.percentOf")}
                  value={zones.value_option ?? ""}
                  onChange={(e) => setZones({ value_option: e.target.value })}
                >
                  {valueField.options.map((o) => (
                    <option key={o} value={o}>
                      {o}
                    </option>
                  ))}
                </Select>
              )}
              <Field
                label={t("maps.legendTitle")}
                value={zones.title ?? ""}
                onChange={(e) => setZones({ title: e.target.value })}
              />
              <Select
                label={t("maps.classes")}
                value={String(zones.classes ?? 5)}
                onChange={(e) => setZones({ classes: Number(e.target.value) })}
              >
                {[2, 3, 4, 5, 6, 7].map((k) => (
                  <option key={k} value={k}>
                    {k}
                  </option>
                ))}
              </Select>
              <Field
                label={t("maps.breaks")}
                hint={t("maps.breaksHint")}
                defaultValue={(zones.breaks ?? []).join(" ; ")}
                onBlur={(e) => {
                  const values = e.target.value
                    .split(/[;\s]+/)
                    .map((v) => Number(v.replace(",", ".")))
                    .filter((v) => v.toString() !== "NaN" && e.target.value.trim() !== "");
                  setZones({ breaks: values.length ? values.slice(0, 6) : null });
                }}
              />
            </div>
          )}
        </Section>

        <Section title={t("maps.pointLayers")} hint={t("maps.pointLayersHint")}>
          {points.map((layer, index) => {
            const f = form(layer.form_id);
            return (
              <div
                key={index}
                className="grid gap-3 rounded-md border border-slate-200 p-3 md:grid-cols-4"
              >
                <Select
                  label={t("maps.form")}
                  value={layer.form_id}
                  onChange={(e) =>
                    setPoint(index, {
                      form_id: e.target.value,
                      position_key: null,
                      category_key: null,
                    })
                  }
                >
                  {formList.map((x) => (
                    <option key={x.id} value={x.id}>
                      {x.title}
                    </option>
                  ))}
                </Select>
                <Select
                  label={t("maps.position")}
                  value={layer.position_key ?? ""}
                  onChange={(e) => setPoint(index, { position_key: e.target.value || null })}
                >
                  <option value="">{t("maps.joinResponse")}</option>
                  {ofType(f, ["geopoint"]).map((x) => (
                    <option key={x.key} value={x.key}>
                      {x.label}
                    </option>
                  ))}
                </Select>
                <Select
                  label={t("maps.colorBy")}
                  value={layer.category_key ?? ""}
                  onChange={(e) => setPoint(index, { category_key: e.target.value || null })}
                >
                  <option value="">{t("maps.noCategory")}</option>
                  {ofType(f, ["select", "multiselect", "yesno"]).map((x) => (
                    <option key={x.key} value={x.key}>
                      {x.label}
                    </option>
                  ))}
                </Select>
                <div className="flex items-end gap-2">
                  <div className="flex-1">
                    <Field
                      label={t("maps.layerTitle")}
                      value={layer.title ?? ""}
                      onChange={(e) => setPoint(index, { title: e.target.value })}
                    />
                  </div>
                  <Button
                    variant="ghost"
                    className="text-red-700"
                    onClick={() => setConfig({ points: points.filter((_, i) => i !== index) })}
                  >
                    {t("common.remove")}
                  </Button>
                </div>
              </div>
            );
          })}
          {points.length < 4 && formList.length > 0 && (
            <Button
              variant="outline"
              onClick={() =>
                setConfig({ points: [...points, { form_id: formList[0].id, title: "" }] })
              }
            >
              + {t("maps.addPoints")}
            </Button>
          )}
        </Section>

        <Section title={t("maps.filters")} hint={t("maps.filtersHint")}>
          {filters.map((spec, index) => (
            <div key={index} className="flex flex-wrap items-end gap-3">
              <div className="min-w-48 flex-1">
                <Select
                  label={t("maps.form")}
                  value={spec.form_id}
                  onChange={(e) => {
                    const first = ofType(form(e.target.value), [
                      "select",
                      "multiselect",
                      "yesno",
                    ])[0];
                    setConfig({
                      filters: filters.map((x, i) =>
                        i === index ? { form_id: e.target.value, key: first?.key ?? "" } : x,
                      ),
                    });
                  }}
                >
                  {formList.map((x) => (
                    <option key={x.id} value={x.id}>
                      {x.title}
                    </option>
                  ))}
                </Select>
              </div>
              <div className="min-w-48 flex-1">
                <Select
                  label={t("maps.filterQuestion")}
                  value={spec.key}
                  onChange={(e) =>
                    setConfig({
                      filters: filters.map((x, i) =>
                        i === index ? { ...x, key: e.target.value } : x,
                      ),
                    })
                  }
                >
                  {ofType(form(spec.form_id), ["select", "multiselect", "yesno"]).map((x) => (
                    <option key={x.key} value={x.key}>
                      {x.label}
                    </option>
                  ))}
                </Select>
              </div>
              <Button
                variant="ghost"
                className="text-red-700"
                onClick={() => setConfig({ filters: filters.filter((_, i) => i !== index) })}
              >
                {t("common.remove")}
              </Button>
            </div>
          ))}
          {filters.length < 4 && formList.length > 0 && (
            <Button
              variant="outline"
              onClick={() => {
                const f = formList.find(
                  (x) => ofType(x, ["select", "multiselect", "yesno"]).length,
                );
                if (f)
                  setConfig({
                    filters: [
                      ...filters,
                      { form_id: f.id, key: ofType(f, ["select", "multiselect", "yesno"])[0].key },
                    ],
                  });
              }}
            >
              + {t("maps.addFilter")}
            </Button>
          )}
        </Section>

        <Section title={t("maps.privacy")} hint={t("maps.privacyHint")}>
          <div className="grid gap-3 md:grid-cols-2">
            <Select
              label={t("maps.precision")}
              value={config.precision ?? "100m"}
              onChange={(e) => setConfig({ precision: e.target.value as MapConfig["precision"] })}
            >
              <option value="100m">{t("maps.precisions.100m")}</option>
              <option value="1km">{t("maps.precisions.1km")}</option>
            </Select>
            <Field
              label={t("maps.minCount")}
              type="number"
              min={1}
              max={50}
              value={config.min_count ?? 1}
              onChange={(e) => setConfig({ min_count: Math.max(1, Number(e.target.value) || 1) })}
            />
          </div>
        </Section>

        <div className="mt-4 flex gap-2">
          <Button
            disabled={draft.title.trim().length < 3 || save.isPending}
            onClick={() => save.mutate()}
          >
            {t("common.save")}
          </Button>
          <Button variant="ghost" onClick={() => onDone(null)}>
            {t("common.cancel")}
          </Button>
        </div>
        <ErrorText error={save.error} />
      </Card>
      {previewable && <MapView orgId={orgId} projectId={projectId} map={draft} />}
    </div>
  );
}

function Section({ title, hint, children }: { title: string; hint: string; children: ReactNode }) {
  return (
    <section className="mt-5 space-y-2 border-t border-slate-100 pt-4">
      <h3 className="text-sm font-semibold text-slate-900">{title}</h3>
      <p className="text-xs text-slate-500">{hint}</p>
      {children}
    </section>
  );
}
