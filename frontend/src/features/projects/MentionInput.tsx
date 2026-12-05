import { type ChangeEvent, type KeyboardEvent, useId, useMemo, useRef, useState } from "react";
import { useTranslation } from "react-i18next";

import type { ProjectPerson } from "@/lib/api";
import { suggest, TRIGGER } from "@/lib/mentions";
import { cn } from "@/lib/utils";

/** Zone de texte où « @ » propose les personnes de l'équipe du projet. */
export function MentionInput({
  value,
  onChange,
  people,
  multiline = false,
  placeholder,
  label,
  onSubmit,
  disabled,
  maxLength,
}: {
  value: string;
  onChange: (value: string) => void;
  people: ProjectPerson[];
  multiline?: boolean;
  placeholder?: string;
  label: string;
  /** Entrée (une ligne) ou Ctrl+Entrée (plusieurs lignes). */
  onSubmit?: () => void;
  disabled?: boolean;
  maxLength?: number;
}) {
  const { t } = useTranslation();
  const listId = useId();
  const ref = useRef<HTMLTextAreaElement & HTMLInputElement>(null);
  const [query, setQuery] = useState<string | null>(null);
  const [active, setActive] = useState(0);
  const options = useMemo(() => (query === null ? [] : suggest(people, query)), [people, query]);
  const open = query !== null && options.length > 0;

  const track = (text: string, caret: number) => {
    const match = TRIGGER.exec(text.slice(0, caret));
    setQuery(match ? match[1] : null);
    setActive(0);
  };

  const pick = (person: ProjectPerson) => {
    const el = ref.current;
    const caret = el?.selectionStart ?? value.length;
    const before = value.slice(0, caret);
    const match = TRIGGER.exec(before);
    if (!match) return;
    const start = caret - match[1].length - 1;
    const inserted = `@${person.full_name} `;
    const next = value.slice(0, start) + inserted + value.slice(caret);
    onChange(next);
    setQuery(null);
    requestAnimationFrame(() => {
      el?.focus();
      el?.setSelectionRange(start + inserted.length, start + inserted.length);
    });
  };

  const onInput = (e: ChangeEvent<HTMLTextAreaElement | HTMLInputElement>) => {
    onChange(e.target.value);
    track(e.target.value, e.target.selectionStart ?? e.target.value.length);
  };

  const onKeyDown = (e: KeyboardEvent<HTMLTextAreaElement | HTMLInputElement>) => {
    if (open) {
      if (e.key === "ArrowDown" || e.key === "ArrowUp") {
        e.preventDefault();
        const step = e.key === "ArrowDown" ? 1 : -1;
        setActive((i) => (i + step + options.length) % options.length);
        return;
      }
      if (e.key === "Enter" || e.key === "Tab") {
        e.preventDefault();
        pick(options[active]);
        return;
      }
      if (e.key === "Escape") {
        e.preventDefault();
        setQuery(null);
        return;
      }
    }
    if (e.key === "Enter" && onSubmit && (!multiline || e.ctrlKey || e.metaKey)) {
      e.preventDefault();
      onSubmit();
    }
  };

  const common = {
    ref,
    value,
    disabled,
    maxLength,
    placeholder,
    "aria-label": label,
    "aria-autocomplete": "list" as const,
    "aria-expanded": open,
    "aria-controls": open ? listId : undefined,
    role: "combobox",
    onChange: onInput,
    onKeyDown,
    onBlur: () => setTimeout(() => setQuery(null), 150),
    onClick: (e: { currentTarget: HTMLTextAreaElement | HTMLInputElement }) =>
      track(e.currentTarget.value, e.currentTarget.selectionStart ?? 0),
    className:
      "w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm focus:border-brand-600 focus:outline-none focus:ring-1 focus:ring-brand-600",
  };

  return (
    <div className="relative">
      {multiline ? <textarea rows={3} {...common} /> : <input type="text" {...common} />}
      {open && (
        <ul
          id={listId}
          role="listbox"
          aria-label={t("tasks.mentionList")}
          className="absolute z-20 mt-1 max-h-60 w-full max-w-sm overflow-auto rounded-md border border-slate-200 bg-white py-1 shadow-lg"
        >
          {options.map((person, index) => (
            <li
              key={person.user_id}
              role="option"
              aria-selected={index === active}
              onMouseDown={(e) => {
                e.preventDefault();
                pick(person);
              }}
              onMouseEnter={() => setActive(index)}
              className={cn(
                "flex cursor-pointer items-center justify-between gap-3 px-3 py-1.5 text-sm",
                index === active ? "bg-brand-50 text-brand-900" : "text-slate-800",
              )}
            >
              <span>{person.full_name}</span>
              <span className="text-xs text-slate-500">{t(`roles.${person.role}`)}</span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
