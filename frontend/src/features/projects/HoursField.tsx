import { useState } from "react";
import { useTranslation } from "react-i18next";

import { Button } from "@/components/ui";
import { parseHours } from "@/lib/timesheet";

/** Heures passées sur une tâche ou une activité terminée (timesheet mensuel) : affichées, et
 * modifiables par la personne qui en a le droit. */
export function HoursField({
  value,
  canEdit,
  pending,
  onSave,
}: {
  value: number | null | undefined;
  canEdit: boolean;
  pending: boolean;
  onSave: (hours: number | null) => void;
}) {
  const { t, i18n } = useTranslation();
  const [editing, setEditing] = useState(false);
  const [text, setText] = useState(value ? String(value) : "");
  const shown =
    value != null
      ? t("timesheet.hoursValue", {
          hours: value.toLocaleString(i18n.language, { maximumFractionDigits: 2 }),
        })
      : t("timesheet.notDeclared");
  if (!editing) {
    return (
      <p className="flex flex-wrap items-center gap-2 text-xs text-slate-600">
        <span>
          {t("timesheet.timeSpent")} : <strong className="text-slate-800">{shown}</strong>
        </span>
        {canEdit && (
          <button
            type="button"
            className="text-brand-700 hover:underline"
            onClick={() => setEditing(true)}
          >
            {value != null ? t("timesheet.change") : t("timesheet.declare")}
          </button>
        )}
      </p>
    );
  }
  const hours = parseHours(text);
  return (
    <form
      className="flex flex-wrap items-center gap-2 text-xs"
      onSubmit={(e) => {
        e.preventDefault();
        if (hours !== undefined) {
          onSave(hours);
          setEditing(false);
        }
      }}
    >
      <label className="flex items-center gap-2">
        <span className="text-slate-600">{t("timesheet.hoursLabel")}</span>
        <input
          type="text"
          inputMode="decimal"
          autoFocus
          className="w-20 rounded-md border border-slate-300 bg-white px-2 py-1 text-sm"
          value={text}
          onChange={(e) => setText(e.target.value)}
          placeholder="4,5"
        />
      </label>
      <Button type="submit" size="sm" disabled={hours === undefined || pending}>
        {t("common.save")}
      </Button>
      <Button type="button" size="sm" variant="ghost" onClick={() => setEditing(false)}>
        {t("common.cancel")}
      </Button>
    </form>
  );
}
