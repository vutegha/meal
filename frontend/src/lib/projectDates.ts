/**
 * Durée d'un projet : la date de fin se déduit de la date de début et de la durée, et
 * inversement. Un projet de 12 mois qui commence le 1er janvier finit le 31 décembre
 * (le dernier jour est compté), comme dans les conventions de financement.
 */
export type DurationUnit = "months" | "days";
export interface Duration {
  value: number;
  unit: DurationUnit;
}

const DAY = 86_400_000;

function parse(iso: string): Date | null {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso);
  if (!match) return null;
  const date = new Date(Date.UTC(+match[1], +match[2] - 1, +match[3]));
  return Number.isNaN(date.getTime()) ? null : date;
}

function format(date: Date): string {
  return date.toISOString().slice(0, 10);
}

/** Ajoute des mois en restant dans le mois visé (31 janvier + 1 mois = 28 ou 29 février). */
function addMonths(date: Date, months: number): Date {
  const year = date.getUTCFullYear();
  const month = date.getUTCMonth() + months;
  const last = new Date(Date.UTC(year, month + 1, 0)).getUTCDate();
  return new Date(Date.UTC(year, month, Math.min(date.getUTCDate(), last)));
}

/** Date de fin (incluse) d'un projet qui commence `start` et dure `duration`. */
export function endDateFrom(start: string, duration: Duration): string | null {
  const from = parse(start);
  if (!from || !Number.isInteger(duration.value) || duration.value < 1) return null;
  const after =
    duration.unit === "months"
      ? addMonths(from, duration.value)
      : new Date(from.getTime() + duration.value * DAY);
  return format(new Date(after.getTime() - DAY));
}

/**
 * Durée entre deux dates (fin incluse) : en mois quand la fin tombe juste, sinon en jours.
 * Rien si la fin précède le début.
 */
export function durationBetween(start: string, end: string): Duration | null {
  const from = parse(start);
  const to = parse(end);
  if (!from || !to || to < from) return null;
  const next = new Date(to.getTime() + DAY);
  const months =
    (next.getUTCFullYear() - from.getUTCFullYear()) * 12 + next.getUTCMonth() - from.getUTCMonth();
  if (months >= 1 && format(addMonths(from, months)) === format(next))
    return { value: months, unit: "months" };
  return { value: Math.round((next.getTime() - from.getTime()) / DAY), unit: "days" };
}
