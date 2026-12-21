import { useId, useState } from "react";
import { useTranslation } from "react-i18next";

import { Field } from "@/components/ui";
import { Input, NativeSelect } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { type DurationUnit, durationBetween, endDateFrom } from "@/lib/projectDates";

export interface ProjectDates {
  start_date: string;
  end_date: string;
}

/**
 * Début, durée et fin d'un projet : la fin se calcule depuis le début et la durée ; saisie à
 * la main, elle recalcule la durée (en mois quand elle tombe juste, sinon en jours).
 */
export function ProjectDatesFields({
  value,
  onChange,
}: {
  value: ProjectDates;
  onChange: (next: ProjectDates) => void;
}) {
  const { t } = useTranslation();
  const id = useId();
  const initial = durationBetween(value.start_date, value.end_date);
  const [amount, setAmount] = useState(initial ? String(initial.value) : "");
  const [unit, setUnit] = useState<DurationUnit>(initial?.unit ?? "months");

  const recompute = (start: string, nextAmount: string, nextUnit: DurationUnit) => {
    const end = endDateFrom(start, { value: Number(nextAmount), unit: nextUnit });
    onChange({ start_date: start, end_date: end ?? value.end_date });
  };

  const setEnd = (end: string) => {
    onChange({ start_date: value.start_date, end_date: end });
    const duration = durationBetween(value.start_date, end);
    if (duration) {
      setAmount(String(duration.value));
      setUnit(duration.unit);
    } else if (!end) setAmount("");
  };

  return (
    <div className="grid gap-3 sm:grid-cols-3">
      <Field
        label={t("projects.startDate")}
        type="date"
        value={value.start_date}
        onChange={(e) => recompute(e.target.value, amount, unit)}
      />
      <div className="space-y-1">
        <Label htmlFor={id}>{t("projects.duration")}</Label>
        <div className="flex gap-2">
          <Input
            id={id}
            type="number"
            min={1}
            step={1}
            inputMode="numeric"
            className="w-20"
            value={amount}
            onChange={(e) => {
              setAmount(e.target.value);
              recompute(value.start_date, e.target.value, unit);
            }}
          />
          <NativeSelect
            aria-label={t("projects.durationUnit")}
            value={unit}
            onChange={(e) => {
              const next = e.target.value as DurationUnit;
              setUnit(next);
              recompute(value.start_date, amount, next);
            }}
          >
            <option value="months">{t("projects.months")}</option>
            <option value="days">{t("projects.days")}</option>
          </NativeSelect>
        </div>
      </div>
      <Field
        label={t("projects.endDate")}
        type="date"
        min={value.start_date || undefined}
        hint={t("projects.endDateHint")}
        value={value.end_date}
        onChange={(e) => setEnd(e.target.value)}
      />
    </div>
  );
}
