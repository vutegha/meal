import { useMutation } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";

import { Button, ErrorText } from "@/components/ui";
import {
  type EntryField,
  type EvidenceProposal,
  executionsApi,
  type ProposedEntryField,
} from "@/lib/api";
import { mediaKind, preparePhoto } from "@/lib/media";
import { type FileToSend, newId } from "@/lib/outbox";
import { useOnline } from "@/lib/useOnline";

import {
  breakdownKept,
  isRatio,
  sourceLabel,
  tickedByDefault,
  type ValueChoice,
  valueChoices,
} from "./evidenceProposal";
import { JobProgress } from "./JobProgress";
import { useJob } from "./useJob";

const ACCEPT = ".pdf,.docx,.xlsx,.txt,.md,.csv,image/jpeg,image/png,image/webp";
const MAX_FILES = 5;
const MAX_MB = 25;

const FIELD_LABELS: Record<EntryField, string> = {
  title: "execution.title",
  start_date: "execution.start",
  end_date: "execution.end",
  location: "execution.location",
  women: "execution.people.women",
  men: "execution.people.men",
  girls: "execution.people.girls",
  boys: "execution.people.boys",
  with_disability: "execution.people.with_disability",
  notes: "execution.notes",
};

/** Passage du document qui appuie une proposition, et s'il a pu être retrouvé. */
function Source({
  item,
  label,
}: {
  item: { source_quote: string; verified: boolean; scanned: boolean };
  label: string;
}) {
  const { t } = useTranslation();
  const state = item.verified ? "verified" : item.scanned ? "scanned" : "unverified";
  return (
    <span className="block text-xs text-slate-500">
      {item.source_quote && <span className="italic">« {item.source_quote} » </span>}
      {label && <span>({label}) </span>}
      <span className={item.verified ? "text-emerald-700" : "text-amber-700"}>
        {item.verified ? "✓" : "⚠"} {t(`execution.fromDocuments.${state}`)}
      </span>
    </span>
  );
}

function ProposedFields({
  proposal,
  current,
  onApply,
}: {
  proposal: EvidenceProposal;
  current: Partial<Record<EntryField, string>>;
  onApply: (fields: ProposedEntryField[]) => void;
}) {
  const { t, i18n } = useTranslation();
  const [ticked, setTicked] = useState(
    () => new Set(proposal.fields.filter((f) => tickedByDefault(f, current)).map((f) => f.field)),
  );
  const [applied, setApplied] = useState(false);
  const dates = new Intl.DateTimeFormat(i18n.language, { dateStyle: "medium", timeZone: "UTC" });
  const shown = (field: EntryField, value: string) =>
    field === "start_date" || field === "end_date" ? dates.format(new Date(value)) : value;
  const toggle = (field: EntryField) => {
    const next = new Set(ticked);
    if (!next.delete(field)) next.add(field);
    setTicked(next);
    setApplied(false);
  };
  return (
    <fieldset className="space-y-2">
      <legend className="text-sm font-medium text-slate-700">
        {t("execution.fromDocuments.fieldsTitle")}
      </legend>
      <ul className="divide-y divide-slate-100 rounded-md border border-slate-200 bg-white">
        {proposal.fields.map((item) => (
          <li key={item.field} className="p-2 text-sm">
            <label className="flex gap-2">
              <input
                type="checkbox"
                className="mt-1 shrink-0"
                checked={ticked.has(item.field)}
                onChange={() => toggle(item.field)}
              />
              <span className="min-w-0">
                <span className="text-slate-600">{t(FIELD_LABELS[item.field])} : </span>
                <span className="font-medium whitespace-pre-line">
                  {shown(item.field, item.value)}
                </span>
                {!applied && current[item.field] && current[item.field] !== item.value && (
                  <span className="block text-xs text-amber-700">
                    {t("execution.fromDocuments.current", {
                      value: shown(item.field, current[item.field]!),
                    })}
                  </span>
                )}
                <Source
                  item={item}
                  label={sourceLabel(proposal, item, (name, page) =>
                    t("execution.fromDocuments.page", { name, page }),
                  )}
                />
              </span>
            </label>
          </li>
        ))}
      </ul>
      <Button
        type="button"
        variant="outline"
        disabled={ticked.size === 0}
        onClick={() => {
          onApply(proposal.fields.filter((f) => ticked.has(f.field)));
          setApplied(true);
        }}
      >
        {t("execution.fromDocuments.apply")}
      </Button>
      {applied && (
        <p role="status" className="text-sm text-brand-800">
          {t("execution.fromDocuments.applied")}
        </p>
      )}
    </fieldset>
  );
}

/** Valeurs d'indicateurs proposées, corrigeables ; les cochées partent avec l'exécution. */
export function ProposedValues({
  values,
  dates,
  onChange,
}: {
  values: ValueChoice[];
  /** Dates de l'exécution, quand le document ne dit pas la période. */
  dates: { start: string; end: string };
  onChange: (values: ValueChoice[]) => void;
}) {
  const { t, i18n } = useTranslation();
  const format = new Intl.DateTimeFormat(i18n.language, { dateStyle: "medium", timeZone: "UTC" });
  const update = (id: string, patch: Partial<ValueChoice>) =>
    onChange(values.map((v) => (v.id === id ? { ...v, ...patch } : v)));
  const input = "rounded border border-slate-300 px-2 py-1 text-sm disabled:bg-slate-100";
  return (
    <fieldset className="space-y-2 rounded-md border border-brand-200 bg-brand-50/40 p-3">
      <legend className="px-1 text-sm font-medium text-slate-700">
        {t("execution.fromDocuments.valuesTitle")}
      </legend>
      <p className="text-xs text-slate-600">{t("execution.fromDocuments.valuesHint")}</p>
      <ul className="space-y-3">
        {values.map((choice) => {
          const { proposal: item } = choice;
          const name = `${item.code} ${item.name}`.trim();
          const field = (key: "value" | "numerator" | "denominator", label: string) => (
            <label className="text-xs text-slate-600">
              {label}
              <input
                type="number"
                step="any"
                disabled={choice.saved}
                className={`${input} mt-0.5 block w-28 text-right tabular-nums`}
                value={choice[key]}
                onChange={(e) => update(choice.id, { [key]: e.target.value })}
              />
            </label>
          );
          const day = (key: "period_start" | "period_end", label: string, fallback: string) => (
            <label className="text-xs text-slate-600">
              {label}
              <input
                type="date"
                disabled={choice.saved}
                className={`${input} mt-0.5 block`}
                value={choice[key] || fallback}
                onChange={(e) => update(choice.id, { [key]: e.target.value })}
              />
            </label>
          );
          return (
            <li key={choice.id} className="space-y-2 rounded-md bg-white p-2 text-sm">
              <label className="flex gap-2 font-medium">
                <input
                  type="checkbox"
                  className="mt-1 shrink-0"
                  checked={choice.selected}
                  disabled={choice.saved}
                  onChange={(e) => update(choice.id, { selected: e.target.checked })}
                />
                <span>
                  {name}
                  {choice.saved && (
                    <span className="ml-2 font-normal text-emerald-700">
                      ✓ {t("execution.fromDocuments.saved")}
                    </span>
                  )}
                </span>
              </label>
              <div className="flex flex-wrap items-end gap-2">
                {isRatio(choice) ? (
                  <>
                    {field("numerator", t("indicators.numerator"))}
                    {field("denominator", t("indicators.denominator"))}
                  </>
                ) : (
                  field("value", `${t("indicators.value")}${item.unit ? ` (${item.unit})` : ""}`)
                )}
                {day("period_start", t("indicators.periodStart"), dates.start)}
                {day("period_end", t("indicators.periodEnd"), dates.end)}
              </div>
              {Object.entries(item.breakdown).map(([dimension, categories]) => (
                <p
                  key={dimension}
                  className={`text-xs ${breakdownKept(choice) ? "text-slate-600" : "text-slate-400 line-through"}`}
                >
                  {dimension} :{" "}
                  {Object.entries(categories)
                    .map(([category, value]) => `${category} ${value}`)
                    .join(" · ")}
                </p>
              ))}
              {Object.keys(item.breakdown).length > 0 && !breakdownKept(choice) && (
                <p className="text-xs text-amber-700">
                  {t("execution.fromDocuments.breakdownDropped")}
                </p>
              )}
              {item.recorded.length > 0 && !choice.saved && (
                <p className="text-xs text-amber-700">
                  ⚠{" "}
                  {t("execution.fromDocuments.recorded", {
                    values: item.recorded
                      .map(
                        (r) =>
                          `${r.value} (${format.format(new Date(r.period_start))} – ${format.format(new Date(r.period_end))})`,
                      )
                      .join(", "),
                  })}
                </p>
              )}
              {item.comment && <p className="text-xs text-slate-600">{item.comment}</p>}
              <Source item={item} label={choice.source} />
            </li>
          );
        })}
      </ul>
    </fieldset>
  );
}

/**
 * « Remplir à partir de documents » : les documents chargés sont lus par Trasséo, qui propose la
 * saisie de l'exécution et des valeurs d'indicateurs ; ils sont joints comme preuves.
 */
export function EvidenceReader({
  orgId,
  projectId,
  activityId,
  files,
  current,
  onFiles,
  onApply,
  onValues,
  onBusy,
}: {
  orgId: string;
  projectId: string;
  activityId: string;
  /** Preuves du formulaire : les documents chargés ici s'y ajoutent. */
  files: FileToSend[];
  /** Ce que la personne a déjà saisi : jamais remplacé sans qu'elle le coche. */
  current: Partial<Record<EntryField, string>>;
  onFiles: (update: (files: FileToSend[]) => FileToSend[]) => void;
  onApply: (fields: ProposedEntryField[]) => void;
  onValues: (values: ValueChoice[]) => void;
  onBusy: (busy: boolean) => void;
}) {
  const { t } = useTranslation();
  const online = useOnline();
  const [ids, setIds] = useState<string[]>([]);
  const [sentIds, setSentIds] = useState<string[]>([]);
  const [proposal, setProposal] = useState<EvidenceProposal | null>(null);
  const [notice, setNotice] = useState("");
  const documents = files.filter((f) => ids.includes(f.meta.client_uuid));

  // Une relecture de la tâche (retour sur l'onglet) ne doit pas effacer les corrections.
  const received = useRef("");
  const job = useJob(orgId, (done) => {
    if (received.current === done.id) return;
    received.current = done.id;
    const result = done.result as unknown as EvidenceProposal;
    setProposal(result);
    onValues(
      valueChoices(result, (name, page) => t("execution.fromDocuments.page", { name, page })),
    );
    // Nature et légende des preuves, d'après leur lecture ; une légende saisie est gardée.
    onFiles((all) =>
      all.map((file) => {
        const read = result.documents[sentIds.indexOf(file.meta.client_uuid)];
        return read
          ? {
              ...file,
              meta: {
                ...file.meta,
                kind: read.kind,
                caption: file.meta.caption || read.caption,
              },
            }
          : file;
      }),
    );
  });
  const start = useMutation({
    mutationFn: () => {
      setProposal(null);
      onValues([]);
      setSentIds(documents.map((f) => f.meta.client_uuid));
      return executionsApi.analyzeEvidence(orgId, projectId, activityId, documents);
    },
    onSuccess: job.start,
  });
  const busy = start.isPending || job.running;
  useEffect(() => {
    onBusy(busy);
    return () => onBusy(false);
  }, [busy, onBusy]);

  const add = async (list: FileList | null) => {
    const chosen = Array.from(list ?? []);
    const heavy = chosen.find((f) => f.size > MAX_MB * 1024 * 1024);
    setNotice(
      heavy ? t("execution.fromDocuments.tooLarge", { name: heavy.name, size: MAX_MB }) : "",
    );
    const added = await Promise.all(
      chosen
        .filter((f) => f.size <= MAX_MB * 1024 * 1024)
        .slice(0, MAX_FILES - documents.length)
        .map(async (file): Promise<FileToSend> => {
          const photo =
            mediaKind(file.type, file.name) === "photo" ? await preparePhoto(file) : null;
          return {
            file: photo?.blob ?? file,
            filename: photo?.filename ?? file.name,
            meta: {
              kind: "report",
              caption: "",
              consent_given: false,
              client_uuid: newId(),
              ...photo?.meta,
            },
          };
        }),
    );
    setIds((now) => [...now, ...added.map((f) => f.meta.client_uuid)]);
    onFiles((all) => [...all, ...added]);
  };

  return (
    <section className="space-y-3 rounded-md border border-brand-200 bg-brand-50/40 p-4">
      <div>
        <h3 className="text-sm font-semibold text-slate-800">
          {t("execution.fromDocuments.title")}
        </h3>
        <p className="mt-1 text-xs text-slate-600">{t("execution.fromDocuments.hint")}</p>
      </div>
      {documents.length > 0 && (
        <ul className="space-y-1 text-sm">
          {documents.map((f) => (
            <li key={f.meta.client_uuid} className="flex items-center gap-2">
              <span className="min-w-0 truncate">📄 {f.filename}</span>
              {!busy && (
                <button
                  type="button"
                  className="text-xs text-red-700"
                  aria-label={t("execution.fromDocuments.remove", { name: f.filename })}
                  onClick={() => onFiles((all) => all.filter((other) => other !== f))}
                >
                  ✕
                </button>
              )}
            </li>
          ))}
        </ul>
      )}
      <div className="flex flex-wrap items-center gap-2">
        {documents.length < MAX_FILES && !busy && (
          <label className="cursor-pointer rounded-md border border-slate-300 bg-white px-3 py-2 text-sm font-medium text-slate-700 focus-within:ring-2 focus-within:ring-brand-500 hover:bg-slate-50">
            📎 {t("execution.fromDocuments.add")}
            <input
              type="file"
              multiple
              accept={ACCEPT}
              className="sr-only"
              onChange={(e) => {
                void add(e.target.files);
                e.target.value = "";
              }}
            />
          </label>
        )}
        {documents.length > 0 && !busy && (
          <Button type="button" disabled={!online || !activityId} onClick={() => start.mutate()}>
            {t("execution.fromDocuments.analyze")}{" "}
            <span className="font-normal opacity-80">({t("execution.fromDocuments.credit")})</span>
          </Button>
        )}
      </div>
      {busy && <JobProgress label={t("execution.fromDocuments.running")} job={job.job} stay />}
      {!busy && !proposal && (
        <p className="text-xs text-slate-500">
          {t("execution.fromDocuments.limit", { size: MAX_MB })}{" "}
          {t("execution.fromDocuments.privacy")}
        </p>
      )}
      {documents.length > 0 && !activityId && (
        <p className="text-xs text-amber-700">{t("execution.fromDocuments.chooseActivity")}</p>
      )}
      {!online && <p className="text-xs text-amber-700">{t("execution.fromDocuments.offline")}</p>}
      {notice && (
        <p role="alert" className="text-xs text-amber-700">
          {notice}
        </p>
      )}
      <ErrorText error={start.error ?? job.error} />
      {proposal && !busy && (
        <div className="space-y-3">
          <p className="text-sm text-slate-700">{proposal.summary}</p>
          {proposal.warnings.length > 0 && (
            <div className="rounded-md bg-amber-50 p-2 text-xs text-amber-900">
              <p className="font-medium">{t("execution.fromDocuments.warnings")}</p>
              <ul className="list-disc pl-4">
                {proposal.warnings.map((warning) => (
                  <li key={warning}>{warning}</li>
                ))}
              </ul>
            </div>
          )}
          {proposal.fields.length > 0 ? (
            <ProposedFields proposal={proposal} current={current} onApply={onApply} />
          ) : (
            proposal.indicators.length === 0 && (
              <p className="text-sm text-slate-600">{t("execution.fromDocuments.nothing")}</p>
            )
          )}
        </div>
      )}
    </section>
  );
}
