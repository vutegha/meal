import { type PointerEvent, type ReactNode, useMemo, useRef, useState } from "react";
import { useTranslation } from "react-i18next";

import { formatNumber } from "@/lib/format";
import type { MapRender } from "@/lib/mapsApi";
import { categoryStyle, classColors, NO_DATA, type SHAPES } from "@/lib/mapStyle";

/**
 * Carte multicouche dessinée en SVG, sans fond de carte externe (aucune position ne part vers un
 * service tiers) : zones colorées par classe de valeur, points par catégorie, zoom et
 * déplacement, info-bulle, zones cliquables pour filtrer.
 */

export function Marker({
  shape,
  x,
  y,
  r,
  color,
  ring,
}: {
  shape: (typeof SHAPES)[number];
  x: number;
  y: number;
  r: number;
  color: string;
  ring: number;
}) {
  const common = { fill: color, stroke: "#ffffff", strokeWidth: ring };
  if (shape === "square")
    return <rect x={x - r * 0.9} y={y - r * 0.9} width={r * 1.8} height={r * 1.8} {...common} />;
  if (shape === "triangle")
    return (
      <polygon
        points={`${x},${y - r * 1.15} ${x + r * 1.05},${y + r * 0.75} ${x - r * 1.05},${y + r * 0.75}`}
        {...common}
      />
    );
  if (shape === "diamond")
    return (
      <polygon
        points={`${x},${y - r * 1.2} ${x + r * 1.2},${y} ${x},${y + r * 1.2} ${x - r * 1.2},${y}`}
        {...common}
      />
    );
  return <circle cx={x} cy={y} r={r} {...common} />;
}

type Coords = number[][][][];

const WIDTH = 800;
const MAX_HEIGHT = 640;
const MIN_HEIGHT = 320;

interface Hover {
  x: number;
  y: number;
  content: ReactNode;
}

/** Ordonnée Web Mercator, en « degrés » pour garder la même échelle que la longitude. */
function mercatorY(lat: number): number {
  const clamped = Math.max(Math.min(lat, 85.0511), -85.0511);
  return (Math.log(Math.tan(Math.PI / 4 + (clamped * Math.PI) / 360)) * 180) / Math.PI;
}

export function MapCanvas({
  data,
  hiddenCategories,
  selectedZones,
  onToggleZone,
  svgRef,
}: {
  data: MapRender;
  hiddenCategories: Set<string>;
  selectedZones: string[];
  onToggleZone: (name: string) => void;
  svgRef?: React.Ref<SVGSVGElement>;
}) {
  const { t, i18n } = useTranslation();
  const [view, setView] = useState({ k: 1, x: 0, y: 0 });
  const [hover, setHover] = useState<Hover | null>(null);
  const drag = useRef<{ x: number; y: number; vx: number; vy: number; moved: boolean } | null>(
    null,
  );
  const box = useRef<HTMLDivElement>(null);

  const geometry = useMemo(() => {
    const lons: number[] = [];
    const lats: number[] = [];
    if (data.boundary) {
      const [w, s, e, n] = data.boundary.bbox;
      lons.push(w, e);
      lats.push(s, n);
    } else {
      for (const layer of data.layers)
        for (const p of layer.points) {
          lons.push(p.lon);
          lats.push(p.lat);
        }
    }
    if (!lons.length) return null;
    const pad = data.boundary ? 0 : 0.02;
    const west = Math.min(...lons) - pad;
    const east = Math.max(...lons) + pad;
    const south = Math.min(...lats) - pad;
    const north = Math.max(...lats) + pad;
    // Projection Web Mercator (EPSG:3857), celle des cartes web : les limites sont gardées en
    // WGS 84 (longitude / latitude, norme GeoJSON) et projetées seulement à l'affichage.
    const top = mercatorY(north);
    const spanX = Math.max(east - west, 0.01);
    const spanY = Math.max(top - mercatorY(south), 0.01);
    // La carte entière tient dans le cadre : largeur fixe, hauteur bornée.
    const scale = Math.min(WIDTH / spanX, MAX_HEIGHT / spanY);
    const height = Math.max(spanY * scale, MIN_HEIGHT);
    const offsetX = (WIDTH - spanX * scale) / 2;
    const offsetY = (height - spanY * scale) / 2;
    const project = (lon: number, lat: number): [number, number] => [
      (lon - west) * scale + offsetX,
      (top - mercatorY(lat)) * scale + offsetY,
    ];
    const path = (coords: Coords) =>
      coords
        .map((poly) =>
          poly
            .map(
              (ring) =>
                "M" +
                ring
                  .map(([lon, lat]) => {
                    const [x, y] = project(lon, lat);
                    return `${x.toFixed(1)},${y.toFixed(1)}`;
                  })
                  .join("L") +
                "Z",
            )
            .join(""),
        )
        .join("");
    const zones = (data.boundary?.features ?? []).map((f) => {
      const coords = (f.geometry as { coordinates: Coords }).coordinates;
      const outer = coords.flatMap((poly) => poly[0]);
      // Point d'étiquette : centre de l'emprise du plus grand anneau.
      const biggest = coords.map((poly) => poly[0]).sort((a, b) => b.length - a.length)[0];
      const xs = biggest.map(([lon]) => lon);
      const ys = biggest.map(([, lat]) => lat);
      return {
        name: f.name,
        d: path(coords),
        label: project(
          (Math.min(...xs) + Math.max(...xs)) / 2,
          (Math.min(...ys) + Math.max(...ys)) / 2,
        ),
        size: outer.length,
      };
    });
    return { height, project, zones };
  }, [data]);

  if (!geometry)
    return (
      <div className="flex h-64 items-center justify-center rounded-lg bg-slate-50 text-sm text-slate-500">
        {t("maps.nothing")}
      </div>
    );

  const values = new Map(data.zones.map((z) => [z.name, z]));
  const colors = classColors(data.breaks.length + 1);
  const number = (value: number) =>
    `${formatNumber(Math.round(value * 10) / 10, i18n.language)}${data.unit ? ` ${data.unit}` : ""}`;
  const other = t("maps.other");
  const { height, project, zones } = geometry;

  const toLocal = (event: { clientX: number; clientY: number }) => {
    const rect = box.current!.getBoundingClientRect();
    return {
      x: ((event.clientX - rect.left) / rect.width) * WIDTH,
      y: ((event.clientY - rect.top) / rect.height) * height,
      px: event.clientX - rect.left,
      py: event.clientY - rect.top,
    };
  };
  const zoomAt = (factor: number, cx = WIDTH / 2, cy = height / 2) =>
    setView((v) => {
      const k = Math.min(40, Math.max(1, v.k * factor));
      const ratio = k / v.k;
      return k === 1
        ? { k: 1, x: 0, y: 0 }
        : { k, x: cx - (cx - v.x) * ratio, y: cy - (cy - v.y) * ratio };
    });
  const onPointerDown = (event: PointerEvent) => {
    drag.current = { x: event.clientX, y: event.clientY, vx: view.x, vy: view.y, moved: false };
  };
  const onPointerMove = (event: PointerEvent) => {
    const d = drag.current;
    if (!d) return;
    const rect = box.current!.getBoundingClientRect();
    const dx = ((event.clientX - d.x) / rect.width) * WIDTH;
    const dy = ((event.clientY - d.y) / rect.height) * height;
    if (Math.abs(dx) + Math.abs(dy) > 3) {
      d.moved = true;
      setHover(null);
      setView((v) => ({ ...v, x: d.vx + dx, y: d.vy + dy }));
    }
  };
  const endDrag = () => {
    setTimeout(() => (drag.current = null), 0);
  };
  const tip = (event: { clientX: number; clientY: number }, content: ReactNode) => {
    if (drag.current?.moved) return;
    const { px, py } = toLocal(event);
    setHover({ x: px, y: py, content });
  };
  const ring = 2 / view.k;
  const radius = 7 / view.k;

  return (
    <div className="relative" ref={box}>
      <svg
        ref={svgRef}
        viewBox={`0 0 ${WIDTH} ${height}`}
        className="w-full touch-none select-none rounded-lg bg-slate-50"
        role="img"
        aria-label={t("maps.canvasLabel")}
        onWheel={(event) => {
          const { x, y } = toLocal(event);
          zoomAt(event.deltaY < 0 ? 1.25 : 0.8, x, y);
        }}
        onPointerDown={onPointerDown}
        onPointerMove={onPointerMove}
        onPointerUp={endDrag}
        onPointerLeave={() => {
          endDrag();
          setHover(null);
        }}
      >
        <defs>
          <pattern
            id="map-hatch"
            width="6"
            height="6"
            patternUnits="userSpaceOnUse"
            patternTransform="rotate(45)"
          >
            <rect width="6" height="6" fill={NO_DATA} />
            <line x1="0" y1="0" x2="0" y2="6" stroke="#b8bec6" strokeWidth="2" />
          </pattern>
        </defs>
        <g transform={`translate(${view.x} ${view.y}) scale(${view.k})`}>
          {zones.map((zone) => {
            const z = values.get(zone.name);
            const fill = z?.hidden
              ? "url(#map-hatch)"
              : z?.value != null && z.cls != null
                ? colors[z.cls]
                : NO_DATA;
            const selected = selectedZones.includes(zone.name);
            const dimmed = selectedZones.length > 0 && !selected;
            return (
              <path
                key={zone.name}
                d={zone.d}
                fill={fill}
                fillOpacity={dimmed ? 0.35 : 1}
                stroke={selected ? "#0f172a" : "#ffffff"}
                strokeWidth={(selected ? 2 : 1) / view.k}
                className="cursor-pointer"
                onClick={() => !drag.current?.moved && onToggleZone(zone.name)}
                onMouseMove={(event) =>
                  tip(
                    event,
                    <>
                      <p className="font-medium text-slate-900">{zone.name}</p>
                      {data.measure && (
                        <p className="text-slate-700">
                          {z?.hidden
                            ? t("maps.hiddenValue")
                            : z?.value != null
                              ? `${data.zone_title || t(`maps.measures.${data.measure}`)} : ${number(z.value)}`
                              : t("maps.noData")}
                        </p>
                      )}
                      <p className="text-slate-500">
                        {t("maps.responses", { count: z?.count ?? 0 })}
                      </p>
                    </>,
                  )
                }
              />
            );
          })}
          {(view.k >= 2.5 || zones.length <= 30) &&
            zones.map((zone) => (
              <text
                key={`l-${zone.name}`}
                x={zone.label[0]}
                y={zone.label[1]}
                fontSize={11 / view.k}
                textAnchor="middle"
                className="pointer-events-none fill-slate-700"
                style={{ paintOrder: "stroke", stroke: "#ffffff", strokeWidth: 3 / view.k }}
              >
                {zone.name}
              </text>
            ))}
          {data.layers.map((layer, li) =>
            layer.points.map((p, pi) => {
              const index = layer.categories.findIndex((c) => c.label === p.category);
              if (hiddenCategories.has(`${li}:${p.category}`)) return null;
              const style = categoryStyle(index, p.category, other);
              const [x, y] = project(p.lon, p.lat);
              return (
                <g
                  key={`${li}-${pi}`}
                  onMouseMove={(event) =>
                    tip(
                      event,
                      <>
                        <p className="font-medium text-slate-900">{p.category}</p>
                        <p className="text-slate-600">{layer.title}</p>
                        {p.zone && <p className="text-slate-500">{p.zone}</p>}
                        <p className="text-slate-500">
                          {new Intl.DateTimeFormat(i18n.language).format(new Date(p.date))}
                        </p>
                      </>,
                    )
                  }
                >
                  <Marker
                    shape={style.shape}
                    x={x}
                    y={y}
                    r={radius}
                    color={style.color}
                    ring={ring}
                  />
                  <circle cx={x} cy={y} r={radius * 2} fill="transparent" />
                </g>
              );
            }),
          )}
        </g>
      </svg>
      <div className="absolute right-2 top-2 flex flex-col overflow-hidden rounded-md border border-slate-200 bg-white text-slate-700 shadow-sm">
        <button
          type="button"
          className="px-2.5 py-1 text-lg leading-none hover:bg-slate-50"
          onClick={() => zoomAt(1.5)}
          aria-label={t("maps.zoomIn")}
        >
          +
        </button>
        <button
          type="button"
          className="border-t border-slate-200 px-2.5 py-1 text-lg leading-none hover:bg-slate-50"
          onClick={() => zoomAt(1 / 1.5)}
          aria-label={t("maps.zoomOut")}
        >
          −
        </button>
        <button
          type="button"
          className="border-t border-slate-200 px-2.5 py-1 text-xs hover:bg-slate-50"
          onClick={() => setView({ k: 1, x: 0, y: 0 })}
          aria-label={t("maps.zoomReset")}
          title={t("maps.zoomReset")}
        >
          ⤢
        </button>
      </div>
      {hover && (
        <div
          className="pointer-events-none absolute z-10 max-w-60 rounded-md border border-slate-200 bg-white px-2 py-1 text-xs shadow"
          style={{ left: hover.x, top: hover.y, transform: "translate(-50%, calc(-100% - 12px))" }}
        >
          {hover.content}
        </div>
      )}
    </div>
  );
}
