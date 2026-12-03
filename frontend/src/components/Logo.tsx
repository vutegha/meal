import { cn } from "@/lib/utils";

/** Sous-titre du nom, identique dans toutes les langues. */
export const SUBTITLE = "MEAL Tracking System";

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

/** Logo complet : icône et nom « Suivéo » (le é en accent mangue).
 * `tone="light"` pour un fond sombre ; `subtitle` ajoute « MEAL Tracking System » sous le nom. */
export function Logo({
  className,
  tone = "dark",
  mono = false,
  subtitle = false,
}: {
  className?: string;
  tone?: "dark" | "light";
  mono?: boolean;
  subtitle?: boolean;
}) {
  const name = (
    <span className={tone === "light" ? "text-white" : "text-brand-700"}>
      Suiv<span className={tone === "light" ? "text-mango-300" : "text-mango-600"}>é</span>o
    </span>
  );
  return (
    <span
      className={cn(
        "inline-flex items-center gap-2 font-display text-lg font-extrabold tracking-tight",
        tone === "light" ? "text-white" : "text-slate-900",
        className,
      )}
    >
      <LogoMark mono={mono} className={mono ? "text-mango-500" : undefined} />
      {subtitle ? (
        <span className="flex flex-col leading-none">
          {name}
          <span
            className={cn(
              "mt-1 font-sans text-[0.5em] font-semibold uppercase tracking-[0.14em]",
              tone === "light" ? "text-white/70" : "text-slate-500",
            )}
          >
            {SUBTITLE}
          </span>
        </span>
      ) : (
        name
      )}
    </span>
  );
}
