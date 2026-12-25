import type {
  EntryField,
  EvidenceProposal,
  ProposedEntryField,
  ProposedIndicatorValue,
} from "@/lib/api";
import { percentOf } from "@/lib/indicators";
import { newId } from "@/lib/outbox";

/** Valeur d'indicateur proposée, telle que la personne la garde, la corrige ou l'écarte. */
export interface ValueChoice {
  /** Aussi l'identifiant d'envoi : renvoyer le formulaire ne crée pas de doublon. */
  id: string;
  proposal: ProposedIndicatorValue;
  source: string;
  selected: boolean;
  value: string;
  numerator: string;
  denominator: string;
  period_start: string;
  period_end: string;
  saved: boolean;
}

export function sourceLabel(
  proposal: EvidenceProposal,
  item: { source_document: number | null; source_page: number | null },
  page: (name: string, page: number) => string,
): string {
  const name = proposal.documents[(item.source_document ?? 0) - 1]?.filename;
  return name ? page(name, item.source_page ?? 1) : "";
}

/** Coché d'office : le champ est encore vide et la proposition s'appuie sur un document. */
export const tickedByDefault = (
  item: ProposedEntryField,
  current: Partial<Record<EntryField, string>>,
) =>
  !current[item.field] &&
  (item.verified || item.scanned || item.field === "title" || item.field === "notes");

export const valueChoices = (
  proposal: EvidenceProposal,
  page: (name: string, page: number) => string,
): ValueChoice[] =>
  proposal.indicators.map((item) => ({
    id: newId(),
    proposal: item,
    source: sourceLabel(proposal, item, page),
    // Un doublon fausserait le cumul : à la personne de dire si la valeur s'ajoute.
    selected: item.recorded.length === 0 && (item.verified || item.scanned),
    value: item.value,
    numerator: item.numerator ?? "",
    denominator: item.denominator ?? "",
    period_start: item.period_start,
    period_end: item.period_end,
    saved: false,
  }));

export const isRatio = (choice: ValueChoice) => choice.proposal.numerator !== null;

export const breakdownKept = (choice: ValueChoice) =>
  isRatio(choice)
    ? choice.numerator === choice.proposal.numerator &&
      choice.denominator === choice.proposal.denominator
    : Number(choice.value) === Number(choice.proposal.value);

/** Corps de la saisie, ou null si la valeur ou la période est incomplète. */
export function entryOf(choice: ValueChoice, dates: { start: string; end: string }) {
  const ratio = isRatio(choice) ? percentOf(choice.numerator, choice.denominator) : null;
  const value = isRatio(choice) ? (ratio == null ? "" : String(ratio)) : choice.value.trim();
  const period_start = choice.period_start || dates.start;
  const period_end = choice.period_end || dates.end;
  if (!value || Number.isNaN(Number(value)) || !period_start || period_end < period_start)
    return null;
  return {
    period_start,
    period_end,
    value,
    source: choice.source,
    breakdown: breakdownKept(choice) ? choice.proposal.breakdown : {},
    ...(isRatio(choice) && { numerator: choice.numerator, denominator: choice.denominator }),
  };
}
