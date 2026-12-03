import { cn } from "@/lib/utils";

const ARCS = [-80, 10, 100, 190];

/** Icône « boucle MEAL » : quatre arcs (suivi, évaluation, redevabilité, apprentissage) autour
 * des communautés. `mono` : une seule couleur, celle du texte (fonds sombres, documents). */
export function LogoMark({ className, mono = false }: { className?: string; mono?: boolean }) {
  const colors = mono
    ? ["currentColor", "currentColor", "currentColor", "currentColor"]
    : ["#7FD3C8", "#E59A2F", "#FFFFFF", "#B9E6E0"];
  return (
    <svg viewBox="0 0 64 64" aria-hidden="true" className={cn("size-7 shrink-0", className)}>
      {!mono && <rect width="64" height="64" rx="16" fill="#0F5F58" />}
      <g fill="none" strokeWidth="7" strokeLinecap="round">
        {ARCS.map((angle, i) => (
          <circle
            key={angle}
            cx="32"
            cy="32"
            r="18"
            stroke={colors[i]}
            strokeDasharray="17 96.1"
            transform={`rotate(${angle} 32 32)`}
          />
        ))}
      </g>
      <circle cx="32" cy="32" r="5" fill={mono ? "currentColor" : "#E59A2F"} />
    </svg>
  );
}

/** Logo complet : icône et nom « Tracéo » (le é, accent mangue, rappelle le tracé).
 * `tone="light"` pour un fond sombre. */
export function Logo({
  className,
  tone = "dark",
  mono = false,
}: {
  className?: string;
  tone?: "dark" | "light";
  mono?: boolean;
}) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-2 font-display text-lg font-extrabold tracking-tight",
        tone === "light" ? "text-white" : "text-slate-900",
        className,
      )}
    >
      <LogoMark mono={mono} className={mono ? "text-mango-500" : undefined} />
      <span className={tone === "light" ? "text-white" : "text-brand-700"}>
        Trac<span className={tone === "light" ? "text-mango-300" : "text-mango-600"}>é</span>o
      </span>
    </span>
  );
}
