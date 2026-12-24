import { useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";
import { useTranslation } from "react-i18next";

import { ActivityPicker } from "@/components/ActivityPicker";
import { Button, Field, Select } from "@/components/ui";
import {
  type AttendanceItem,
  CONSENT_METHODS,
  type ConsentMethod,
  type EntryField,
  EVIDENCE_KINDS,
  type EvidenceKind,
  type ExecutionStatus,
  type LogframeNode,
  type Participants,
  type ProposedEntryField,
} from "@/lib/api";
import { flattenTree } from "@/lib/format";
import { mediaKind, preparePhoto } from "@/lib/media";
import { parseLinks } from "@/lib/links";
import {
  type FileToSend,
  newId,
  type PendingExecutionDraft,
  queueAction,
  queueExecution,
  sendOrQueue,
  syncOutbox,
} from "@/lib/outbox";
import { logframeQuery } from "@/lib/queries";

import { AttendanceEditor } from "./AttendanceCard";
import { EvidenceReader, ProposedValues } from "./EvidenceReader";
import { entryOf, type ValueChoice } from "./evidenceProposal";
import { NarrativeField } from "./NarrativeField";

const PARTICIPANT_KEYS: (keyof Participants)[] = [
  "women",
  "men",
  "girls",
  "boys",
  "with_disability",
];
const ACCEPT = "image/*,audio/*,video/*,.pdf,.docx,.xlsx,.txt,.md";

const activitiesOf = (nodes: LogframeNode[]) =>
  flattenTree(nodes).filter((n) => n.level === "activity" || n.level === "sub_activity");

/** Fichiers choisis avant envoi, avec leur type, légende et consentement. */
// Preuves où l'on voit ou entend des personnes : leur consentement est demandé.
const PEOPLE_KINDS: EvidenceKind[] = ["photo", "audio", "video"];

const formatSize = (bytes: number, locale: string) =>
  bytes < 1024 * 1024
    ? new Intl.NumberFormat(locale, { style: "unit", unit: "kilobyte" }).format(
        Math.max(1, Math.round(bytes / 1024)),
      )
    : new Intl.NumberFormat(locale, {
        style: "unit",
        unit: "megabyte",
        maximumFractionDigits: 1,
      }).format(bytes / 1024 / 1024);

export function FilePicker({
  files,
  onChange,
}: {
  files: FileToSend[];
  onChange: (files: FileToSend[]) => void;
}) {
  const { t, i18n } = useTranslation();
  const [preparing, setPreparing] = useState(false);
  const add = async (list: FileList | null) => {
    setPreparing(true);
    try {
      const added = await Promise.all(
        Array.from(list ?? []).map(async (file): Promise<FileToSend> => {
          const kind = mediaKind(file.type, file.name);
          // Photos réduites sur le téléphone : envoi plus rapide, moins de données mobiles.
          const photo = kind === "photo" ? await preparePhoto(file) : null;
          return {
            file: photo?.blob ?? file,
            filename: photo?.filename ?? file.name,
            meta: {
              kind: kind ?? "report",
              caption: "",
              consent_given: false,
              client_uuid: newId(),
              ...photo?.meta,
            },
          };
        }),
      );
      onChange([...files, ...added]);
    } finally {
      setPreparing(false);
    }
  };
  const update = (index: number, meta: Partial<FileToSend["meta"]>) =>
    onChange(files.map((f, i) => (i === index ? { ...f, meta: { ...f.meta, ...meta } } : f)));

  return (
    <div className="space-y-2">
      <div className="flex flex-wrap gap-2">
        <label className="cursor-pointer rounded-md px-3 py-2 text-sm font-medium text-slate-700 hover:bg-slate-100">
          📷 {t("execution.takePhoto")}
          <input
            type="file"
            accept="image/*"
            capture="environment"
            className="sr-only"
            onChange={(e) => {
              void add(e.target.files);
              e.target.value = "";
            }}
          />
        </label>
        <label className="cursor-pointer rounded-md px-3 py-2 text-sm font-medium text-slate-700 hover:bg-slate-100">
          🎥 {t("execution.takeVideo")}
          <input
            type="file"
            accept="video/*"
            capture="environment"
            className="sr-only"
            onChange={(e) => {
              void add(e.target.files);
              e.target.value = "";
            }}
          />
        </label>
        <label className="cursor-pointer rounded-md px-3 py-2 text-sm font-medium text-slate-700 hover:bg-slate-100">
          🎙 {t("execution.recordAudio")}
          <input
            type="file"
            accept="audio/*"
            capture="user"
            className="sr-only"
            onChange={(e) => {
              void add(e.target.files);
              e.target.value = "";
            }}
          />
        </label>
        <label className="cursor-pointer rounded-md px-3 py-2 text-sm font-medium text-slate-700 hover:bg-slate-100">
          📎 {t("execution.addFiles")}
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
      </div>
      {preparing && <p className="text-xs text-slate-500">{t("execution.preparing")}</p>}
      {files.length > 0 && (
        <ul className="divide-y divide-slate-100 rounded-md border border-slate-200">
          {files.map((item, index) => (
            <li
              key={item.meta.client_uuid}
              className="flex flex-wrap items-center gap-2 p-2 text-sm"
            >
              <span className="min-w-0 flex-1 truncate">
                {item.filename}{" "}
                <span className="text-xs text-slate-500">
                  {formatSize(item.file.size, i18n.language)}
                </span>
              </span>
              <select
                aria-label={t("execution.kind")}
                className="rounded border border-slate-300 px-1.5 py-1 text-xs"
                value={item.meta.kind}
                onChange={(e) => update(index, { kind: e.target.value as EvidenceKind })}
              >
                {EVIDENCE_KINDS.map((kind) => (
                  <option key={kind} value={kind}>
                    {t(`execution.kinds.${kind}`)}
                  </option>
                ))}
              </select>
              <input
                aria-label={t("execution.caption")}
                placeholder={t("execution.caption")}
                className="w-40 rounded border border-slate-300 px-1.5 py-1 text-xs"
                value={item.meta.caption}
                onChange={(e) => update(index, { caption: e.target.value })}
              />
              {PEOPLE_KINDS.includes(item.meta.kind) && (
                <label className="flex items-center gap-1 text-xs">
                  <input
                    type="checkbox"
                    checked={item.meta.consent_given}
                    onChange={(e) =>
                      update(index, {
                        consent_given: e.target.checked,
                        consent_method: e.target.checked ? "oral" : undefined,
                      })
                    }
                  />
                  {t("execution.consent")}
                </label>
              )}
              {PEOPLE_KINDS.includes(item.meta.kind) && item.meta.consent_given && (
                <select
                  aria-label={t("execution.consentMethod")}
                  className="rounded border border-slate-300 px-1 py-1 text-xs"
                  value={item.meta.consent_method ?? "oral"}
                  onChange={(e) =>
                    update(index, { consent_method: e.target.value as ConsentMethod })
                  }
                >
                  {CONSENT_METHODS.map((method) => (
                    <option key={method} value={method}>
                      {t(`execution.consentMethods.${method}`)}
                    </option>
                  ))}
                </select>
              )}
              <button
                type="button"
                className="text-xs text-red-700"
                onClick={() => onChange(files.filter((_, i) => i !== index))}
              >
                ✕
              </button>
            </li>
          ))}
        </ul>
      )}
      {files.some((f) => PEOPLE_KINDS.includes(f.meta.kind)) && (
        <p className="text-xs text-slate-500">{t("execution.consentHint")}</p>
      )}
    </div>
  );
}

export function ParticipantsFields({
  value,
  onChange,
}: {
  value: Participants;
  onChange: (value: Participants) => void;
}) {
  const { t } = useTranslation();
  return (
    <fieldset>
      <legend className="mb-1 text-sm font-medium text-slate-700">
        {t("execution.participants")}
      </legend>
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-5">
        {PARTICIPANT_KEYS.map((key) => (
          <Field
            key={key}
            label={t(`execution.people.${key}`)}
            type="number"
            min={0}
            inputMode="numeric"
            value={String(value[key])}
            onChange={(e) =>
              onChange({ ...value, [key]: Math.max(0, Number(e.target.value) || 0) })
            }
          />
        ))}
      </div>
    </fieldset>
  );
}

const today = () => new Date().toISOString().slice(0, 10);

export function ExecutionForm({
  orgId,
  projectId,
  activity,
  draft,
  onDone,
}: {
  orgId: string;
  projectId: string;
  /** Exécution de cette activité seulement : le choix de l'activité est fixé. */
  activity?: string;
  /** Saisie refusée par le serveur, reprise pour être corrigée. */
  draft?: PendingExecutionDraft;
  onDone: (outcome: "sent" | "queued" | null) => void;
}) {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const logframe = useQuery(logframeQuery(orgId, projectId));
  const all = activitiesOf(logframe.data ?? []);
  const activities = activity ? all.filter((a) => a.id === activity) : all;
  const [activityId, setActivityId] = useState(activity ?? draft?.body.activity_id ?? "");
  const [title, setTitle] = useState(draft?.body.title ?? "");
  const [startDate, setStartDate] = useState(draft?.body.start_date ?? today);
  const [endDate, setEndDate] = useState(draft?.body.end_date ?? "");
  const [location, setLocation] = useState(draft?.body.location ?? "");
  const [position, setPosition] = useState<{ latitude: number; longitude: number } | null>(
    draft?.body.latitude != null && draft.body.longitude != null
      ? { latitude: draft.body.latitude, longitude: draft.body.longitude }
      : null,
  );
  const [locating, setLocating] = useState(false);
  const [participants, setParticipants] = useState<Participants>(
    draft?.body.participants ?? { women: 0, men: 0, girls: 0, boys: 0, with_disability: 0 },
  );
  const [attendance, setAttendance] = useState<AttendanceItem[]>(draft?.attendance ?? []);
  const [notes, setNotes] = useState(draft?.body.notes ?? "");
  const [status, setStatus] = useState<ExecutionStatus>(draft?.body.status ?? "completed");
  const [files, setFiles] = useState<FileToSend[]>(draft?.files ?? []);
  const [linksText, setLinksText] = useState(() =>
    (draft?.body.links ?? []).map((l) => l.url).join("\n"),
  );
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);
  // Lecture de documents en cours : enregistrer maintenant perdrait la proposition.
  const [reading, setReading] = useState(false);
  // Micro ouvert ou rapport de déroulement en cours de rédaction.
  const [narrating, setNarrating] = useState(false);
  const [values, setValues] = useState<ValueChoice[]>([]);
  // Identifiant d'envoi gardé d'un essai à l'autre : corriger une erreur ne crée pas de doublon.
  const [clientUuid] = useState(() => draft?.body.client_uuid ?? newId());
  const [startTouched, setStartTouched] = useState(!!draft);
  const dates = { start: startDate, end: endDate || startDate };

  const current: Partial<Record<EntryField, string>> = {
    title,
    start_date: startTouched ? startDate : "",
    end_date: endDate,
    location,
    notes,
    ...Object.fromEntries(PARTICIPANT_KEYS.map((key) => [key, String(participants[key] || "")])),
  };
  const applyFields = (fields: ProposedEntryField[]) => {
    const proposed = new Map(fields.map((f) => [f.field, f.value]));
    const text = (field: EntryField, set: (value: string) => void) => {
      const value = proposed.get(field);
      if (value !== undefined) set(value);
    };
    text("title", setTitle);
    text("start_date", (value) => {
      setStartDate(value);
      setStartTouched(true);
    });
    text("end_date", setEndDate);
    text("location", setLocation);
    text("notes", setNotes);
    setParticipants((now) => {
      const next = { ...now };
      for (const key of PARTICIPANT_KEYS)
        if (proposed.has(key)) next[key] = Number(proposed.get(key));
      return next;
    });
  };

  /** Valeurs d'indicateurs cochées. Un refus du serveur s'affiche avant d'enregistrer la suite. */
  const saveValues = async () => {
    const label = ({ proposal }: ValueChoice) => `${proposal.code} ${proposal.name}`.trim();
    const chosen = values
      .filter((v) => v.selected && !v.saved)
      .map((choice) => ({ choice, entry: entryOf(choice, dates) }));
    const incomplete = chosen.find(({ entry }) => !entry);
    if (incomplete)
      throw new Error(t("execution.fromDocuments.periodError", { name: label(incomplete.choice) }));
    for (const { choice, entry } of chosen) {
      try {
        await sendOrQueue({
          client_uuid: choice.id,
          orgId,
          projectId,
          label: label(choice),
          payload: { kind: "value", indicatorId: choice.proposal.indicator_id, entry: entry! },
        });
      } catch (e) {
        throw new Error(
          t("execution.fromDocuments.valueError", {
            name: label(choice),
            error: e instanceof Error ? e.message : String(e),
          }),
          { cause: e },
        );
      }
      setValues((all) => all.map((v) => (v.id === choice.id ? { ...v, saved: true } : v)));
    }
  };

  const locate = () => {
    setLocating(true);
    navigator.geolocation.getCurrentPosition(
      ({ coords }) => {
        setPosition({
          latitude: Number(coords.latitude.toFixed(6)),
          longitude: Number(coords.longitude.toFixed(6)),
        });
        setLocating(false);
      },
      () => {
        setError(t("execution.noPosition"));
        setLocating(false);
      },
      { enableHighAccuracy: true, timeout: 15_000 },
    );
  };

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    const total = participants.women + participants.men + participants.girls + participants.boys;
    if (participants.with_disability > total) return setError(t("execution.disabilityError"));
    if (endDate && endDate < startDate) return setError(t("execution.datesError"));
    const { links, invalidLine } = parseLinks(linksText);
    if (invalidLine) return setError(t("execution.links.invalid", { line: invalidLine }));
    setError("");
    setSaving(true);
    try {
      await saveValues();
      // La liste d'abord : l'exécution, une fois envoyée, lui donne sa destination.
      if (attendance.length || draft?.attendanceUuid)
        await queueAction({
          client_uuid: draft?.attendanceUuid,
          orgId,
          projectId,
          label: title || (all.find((a) => a.id === activityId)?.title ?? ""),
          payload: {
            kind: "attendance",
            executionClientUuid: clientUuid,
            items: attendance,
            updateCounts: true,
          },
        });
      await queueExecution(
        orgId,
        projectId,
        {
          activity_id: activityId,
          title,
          start_date: startDate,
          end_date: endDate || null,
          location,
          latitude: position?.latitude ?? null,
          longitude: position?.longitude ?? null,
          participants,
          notes,
          status,
          client_uuid: clientUuid,
          ...(links.length ? { links } : {}),
        },
        files,
      );
      const result = navigator.onLine ? await syncOutbox() : { offline: true };
      await queryClient.invalidateQueries({ queryKey: ["orgs", orgId, "projects", projectId] });
      onDone(result.offline ? "queued" : "sent");
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setSaving(false);
    }
  };

  return (
    <form onSubmit={submit} className="space-y-4">
      {!draft && (
        <EvidenceReader
          orgId={orgId}
          projectId={projectId}
          activityId={activityId}
          files={files}
          current={current}
          onFiles={setFiles}
          onApply={applyFields}
          onValues={setValues}
          onBusy={setReading}
        />
      )}
      <div className="grid gap-3 sm:grid-cols-2">
        <ActivityPicker
          label={t("execution.activity")}
          activities={activities}
          required
          value={activityId}
          disabled={!!activity || reading || narrating}
          onChange={(id) => {
            setActivityId(id);
            // Les indicateurs proposés sont ceux de l'activité analysée.
            if (id !== activityId) setValues([]);
          }}
        />
        <Field
          label={t("execution.title")}
          placeholder={t("execution.titlePlaceholder")}
          value={title}
          onChange={(e) => setTitle(e.target.value)}
        />
        <Field
          label={t("execution.start")}
          type="date"
          required
          value={startDate}
          onChange={(e) => {
            setStartDate(e.target.value);
            setStartTouched(true);
          }}
        />
        <Field
          label={t("execution.end")}
          type="date"
          value={endDate}
          onChange={(e) => setEndDate(e.target.value)}
        />
        <Field
          label={t("execution.location")}
          value={location}
          onChange={(e) => setLocation(e.target.value)}
        />
        <div className="flex items-end gap-2">
          <Button type="button" variant="ghost" onClick={locate} disabled={locating}>
            📍 {locating ? t("execution.locating") : t("execution.usePosition")}
          </Button>
          {position && (
            <span className="pb-2 text-xs text-slate-600">
              {position.latitude}, {position.longitude}
            </span>
          )}
        </div>
      </div>
      <ParticipantsFields value={participants} onChange={setParticipants} />
      <details className="rounded-md border border-slate-200 p-3" open={attendance.length > 0}>
        <summary className="cursor-pointer text-sm font-medium text-slate-700">
          {t("attendance.title")}
          {attendance.length > 0 && ` (${attendance.length})`}
        </summary>
        <p className="my-2 text-xs text-slate-500">{t("attendance.inForm")}</p>
        <AttendanceEditor rows={attendance} onChange={setAttendance} />
      </details>
      <NarrativeField
        orgId={orgId}
        projectId={projectId}
        activityId={activityId}
        value={notes}
        entry={{
          start_date: startDate || null,
          end_date: endDate || null,
          location,
          participants,
        }}
        onChange={setNotes}
        onBusy={setNarrating}
      />
      <Select
        label={t("execution.statusLabel")}
        value={status}
        onChange={(e) => setStatus(e.target.value as ExecutionStatus)}
      >
        <option value="completed">{t("execution.status.completed")}</option>
        <option value="in_progress">{t("execution.status.in_progress")}</option>
      </Select>
      <div>
        <p className="mb-1 text-sm font-medium text-slate-700">{t("execution.evidence")}</p>
        <FilePicker files={files} onChange={setFiles} />
      </div>
      <label className="block text-sm font-medium text-slate-700">
        {t("execution.links.formLabel")}
        <textarea
          className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 font-mono text-xs font-normal"
          rows={2}
          inputMode="url"
          placeholder={t("execution.links.urlPlaceholder")}
          value={linksText}
          onChange={(e) => setLinksText(e.target.value)}
        />
        <span className="mt-1 block text-xs font-normal text-slate-500">
          {t("execution.links.formHelp")}
        </span>
      </label>
      {values.length > 0 && <ProposedValues values={values} dates={dates} onChange={setValues} />}
      {error && (
        <p role="alert" className="text-sm text-red-700">
          {error}
        </p>
      )}
      <div className="flex gap-2">
        <Button type="submit" disabled={saving || reading || narrating || !activityId}>
          {t("execution.save")}
        </Button>
        <Button type="button" variant="ghost" onClick={() => onDone(null)}>
          {t("common.cancel")}
        </Button>
      </div>
    </form>
  );
}
