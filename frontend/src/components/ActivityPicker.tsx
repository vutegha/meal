import { type KeyboardEvent, useEffect, useId, useRef, useState } from "react";
import { useTranslation } from "react-i18next";

import { controlClass } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { searchActivities } from "@/lib/activitySearch";
import { cn } from "@/lib/utils";

export interface PickableActivity {
  id: string;
  code: string;
  title: string;
}

const labelOf = (a: PickableActivity) => `${a.code} ${a.title}`.trim();

/**
 * Choix d'une activité avec recherche : on tape un mot du titre, un code (« A1.1.2 ») ou un
 * numéro de référence (« 1.1.2 ») et la liste se réduit. Remplace la liste déroulante simple,
 * illisible quand le projet compte des dizaines d'activités.
 */
export function ActivityPicker<T extends PickableActivity>({
  activities,
  value,
  onChange,
  label,
  emptyLabel,
  required,
  disabled,
  className,
  describe,
}: {
  activities: T[];
  value: string;
  onChange: (id: string) => void;
  /** Libellé affiché au-dessus ; sans lui, le champ prend place dans un <label> existant. */
  label?: string;
  /** Choix « aucune activité » proposé en tête de liste (champ facultatif). */
  emptyLabel?: string;
  required?: boolean;
  disabled?: boolean;
  className?: string;
  /** Précision ajoutée au libellé d'une activité (« vous êtes responsable »). */
  describe?: (activity: T) => string;
}) {
  const { t } = useTranslation();
  const id = useId();
  const listId = `${id}-list`;
  const input = useRef<HTMLInputElement>(null);
  // null : on n'écrit pas, le champ montre l'activité choisie.
  const [query, setQuery] = useState<string | null>(null);
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(0);

  const selected = activities.find((a) => a.id === value);
  const text = (a: T) => {
    const extra = describe?.(a);
    return extra ? `${labelOf(a)} — ${extra}` : labelOf(a);
  };
  const found = searchActivities(activities, query ?? "");
  const options: (T | null)[] = emptyLabel && !query ? [null, ...found] : found;

  useEffect(() => {
    input.current?.setCustomValidity(required && !value ? t("activitySearch.required") : "");
  }, [required, value, t]);

  const choose = (activity: T | null) => {
    onChange(activity?.id ?? "");
    setQuery(null);
    setOpen(false);
  };
  const onKeyDown = (event: KeyboardEvent<HTMLInputElement>) => {
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      setOpen(true);
      const step = event.key === "ArrowDown" ? 1 : -1;
      setActive((i) => Math.min(Math.max(i + step, 0), Math.max(options.length - 1, 0)));
    } else if (event.key === "Enter" && open) {
      event.preventDefault();
      if (options.length) choose(options[Math.min(active, options.length - 1)] ?? null);
    } else if (event.key === "Escape" && open) {
      event.preventDefault();
      setQuery(null);
      setOpen(false);
    }
  };

  const field = (
    <div className="relative">
      <input
        ref={input}
        id={label ? id : undefined}
        type="text"
        role="combobox"
        autoComplete="off"
        aria-expanded={open}
        aria-controls={listId}
        aria-autocomplete="list"
        aria-activedescendant={open && options.length ? `${id}-${active}` : undefined}
        className={cn(controlClass, "pr-8", className)}
        placeholder={emptyLabel && !selected ? emptyLabel : t("activitySearch.placeholder")}
        value={query ?? (selected ? text(selected) : "")}
        title={selected ? text(selected) : undefined}
        disabled={disabled}
        required={required}
        onFocus={(event) => {
          event.target.select();
          setOpen(true);
        }}
        onClick={() => setOpen(true)}
        onChange={(event) => {
          setQuery(event.target.value);
          setActive(0);
          setOpen(true);
        }}
        onBlur={() => {
          setQuery(null);
          setOpen(false);
        }}
        onKeyDown={onKeyDown}
      />
      <span
        aria-hidden
        className="pointer-events-none absolute top-1/2 right-2.5 -translate-y-1/2 text-xs text-slate-400"
      >
        ▾
      </span>
      {open && !disabled && (
        <ul
          id={listId}
          role="listbox"
          className="absolute z-40 mt-1 max-h-72 w-full min-w-64 overflow-auto rounded-md border border-slate-200 bg-white py-1 text-sm shadow-lg"
        >
          {options.length === 0 && (
            <li className="px-3 py-2 text-slate-500">{t("activitySearch.none")}</li>
          )}
          {options.map((activity, index) => (
            <li
              key={activity?.id ?? "none"}
              id={`${id}-${index}`}
              role="option"
              aria-selected={(activity?.id ?? "") === value}
              // mousedown : choisir avant que le champ ne perde le focus.
              onMouseDown={(event) => {
                event.preventDefault();
                choose(activity);
              }}
              onMouseEnter={() => setActive(index)}
              className={cn(
                "cursor-pointer px-3 py-1.5 leading-snug",
                index === active && "bg-brand-50",
                (activity?.id ?? "") === value && "font-medium text-brand-800",
                !activity && "text-slate-500",
              )}
            >
              {activity ? (
                <>
                  {activity.code && (
                    <span className="mr-1.5 font-mono text-xs text-slate-500">{activity.code}</span>
                  )}
                  {activity.title}
                  {describe?.(activity) && (
                    <span className="text-slate-500"> — {describe(activity)}</span>
                  )}
                </>
              ) : (
                emptyLabel
              )}
            </li>
          ))}
        </ul>
      )}
    </div>
  );

  if (!label) return field;
  return (
    <div className="space-y-1">
      <Label htmlFor={id}>{label}</Label>
      {field}
    </div>
  );
}

/** Champ de recherche au-dessus d'une liste d'activités (titre, code ou numéro). */
export function ActivitySearch({
  value,
  onChange,
  count,
  total,
  className,
}: {
  value: string;
  onChange: (value: string) => void;
  /** Activités trouvées, affiché seulement pendant une recherche. */
  count?: number;
  total?: number;
  className?: string;
}) {
  const { t } = useTranslation();
  return (
    <div className={cn("flex flex-wrap items-center gap-x-3 gap-y-1", className)}>
      <input
        type="search"
        aria-label={t("activitySearch.label")}
        placeholder={t("activitySearch.placeholder")}
        className={cn(controlClass, "max-w-md")}
        value={value}
        onChange={(event) => onChange(event.target.value)}
      />
      {value.trim() && count !== undefined && (
        <span className="text-xs text-slate-500" aria-live="polite">
          {t("activitySearch.count", { count, total })}
        </span>
      )}
    </div>
  );
}
