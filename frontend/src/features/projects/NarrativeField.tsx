import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type ReactNode, useCallback, useEffect, useState } from "react";
import { useTranslation } from "react-i18next";

import { Button, ErrorText, FileButton } from "@/components/ui";
import {
  type ActivityRecording,
  executionsApi,
  type NarrativeRequest,
  recordingsApi,
} from "@/lib/api";
import { clock } from "@/lib/clock";
import { formatDate } from "@/lib/format";
import {
  discard,
  newId,
  queueRecording,
  retry,
  syncOutbox,
  usePendingRecordings,
} from "@/lib/outbox";
import { recordingsQuery } from "@/lib/queries";
import { useOnline } from "@/lib/useOnline";

import { type Captured, Recorder } from "./AudioRecorder";
import { JobProgress } from "./JobProgress";
import { recordingBusy, today } from "./recording";
import { useJob } from "./useJob";

const append = (text: string, added: string) =>
  [text.trim(), added.trim()].filter(Boolean).join("\n\n");

/** Une synthèse orale : son texte, à insérer dans le champ dès qu'il est prêt. */
function Dictation({
  recording,
  inserted,
  onInsert,
}: {
  recording: ActivityRecording;
  inserted: boolean;
  onInsert: () => void;
}) {
  const { t, i18n } = useTranslation();
  const ready = recording.status === "transcribed" && recording.transcript.trim() !== "";
  return (
    <li className="space-y-1 rounded-md bg-white p-2 text-sm">
      <p className="text-xs text-slate-500">
        🎙 {recording.title} · {formatDate(recording.recorded_on, i18n.language)}
        {recording.duration_seconds ? ` · ${clock(recording.duration_seconds)}` : ""}
      </p>
      {ready ? (
        <>
          <p className="max-h-40 overflow-y-auto whitespace-pre-line">{recording.transcript}</p>
          <Button type="button" size="sm" variant="outline" onClick={onInsert}>
            {t(inserted ? "execution.dictation.insertAgain" : "execution.dictation.insert")}
          </Button>
        </>
      ) : recording.status === "failed" ? (
        <p role="alert" className="text-xs text-red-700">
          {recording.error}
        </p>
      ) : (
        <p role="status" className="text-xs text-amber-800">
          {t("execution.dictation.transcribing")}
        </p>
      )}
    </li>
  );
}

function DictationPanel({
  orgId,
  projectId,
  activityId,
  onInsert,
  onRecording,
}: {
  orgId: string;
  projectId: string;
  activityId: string;
  onInsert: (text: string) => void;
  onRecording: (active: boolean) => void;
}) {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const query = recordingsQuery(orgId, projectId, activityId);
  const recordings = useQuery({
    ...query,
    refetchInterval: (q) => (q.state.data?.some(recordingBusy) ? 4000 : false),
  });
  const [mine, setMine] = useState<string[]>([]);
  const [inserted, setInserted] = useState<string[]>([]);
  const [consent, setConsent] = useState(false);
  const waiting = usePendingRecordings(activityId).filter((r) => mine.includes(r.client_uuid));

  const send = async () => {
    await syncOutbox();
    await queryClient.invalidateQueries({ queryKey: query.queryKey });
  };
  const keep = useMutation({
    networkMode: "always",
    mutationFn: async ({ blob, filename, seconds }: Captured) => {
      const input = {
        client_uuid: newId(),
        file: blob,
        filename,
        title: t("execution.dictation.recordingTitle"),
        recorded_on: today(),
        language: "",
        consent_given: true,
        // La synthèse sert à remplir ce champ : pas de compte rendu ni de crédit.
        analyze_after: false,
        duration_seconds: seconds,
      };
      setMine((ids) => [...ids, input.client_uuid]);
      try {
        // Gardée sur l'appareil d'abord : une coupure pendant l'envoi ne perd rien.
        await queueRecording(orgId, projectId, activityId, input);
      } catch (error) {
        if (!navigator.onLine) throw error;
        await recordingsApi.add(orgId, projectId, activityId, input);
      }
    },
    onSuccess: () => void send(),
  });

  const list = recordings.data ?? [];
  const isMine = (r: ActivityRecording) => !!r.client_uuid && mine.includes(r.client_uuid);
  // Dans l'ordre où elles ont été dictées.
  const current = list
    .filter(isMine)
    .sort((a, b) => mine.indexOf(a.client_uuid!) - mine.indexOf(b.client_uuid!));
  const others = list.filter((r) => !isMine(r) && r.status !== "failed");
  const row = (recording: ActivityRecording) => (
    <Dictation
      key={recording.id}
      recording={recording}
      inserted={inserted.includes(recording.id)}
      onInsert={() => {
        onInsert(recording.transcript);
        setInserted((ids) => [...ids, recording.id]);
      }}
    />
  );

  return (
    <div className="space-y-3 rounded-md border border-brand-200 bg-brand-50/40 p-3">
      <p className="text-xs text-slate-600">{t("execution.dictation.hint")}</p>
      <label className="flex items-start gap-2 text-sm">
        <input
          type="checkbox"
          className="mt-1"
          checked={consent}
          onChange={(e) => setConsent(e.target.checked)}
        />
        <span>{t("execution.dictation.consent")}</span>
      </label>
      {consent && (
        <div className="flex flex-wrap items-center gap-2">
          <Recorder
            startLabel={t(
              mine.length ? "execution.dictation.recordAnother" : "execution.dictation.record",
            )}
            onCaptured={(captured) => keep.mutate(captured)}
            onActive={onRecording}
          />
          <FileButton
            label={t("execution.dictation.upload")}
            accept="audio/*,.m4a,.mp3,.wav,.ogg,.opus,.amr,.3gp"
            onFile={(file) => keep.mutate({ blob: file, filename: file.name })}
          />
        </div>
      )}
      <ErrorText error={keep.error ?? recordings.error} />
      {(waiting.length > 0 || current.length > 0) && (
        <ul className="space-y-2">
          {current.map(row)}
          {waiting.map(({ client_uuid, error }) => (
            <li key={client_uuid} className="rounded-md bg-white p-2 text-xs">
              <p role={error ? "alert" : "status"} className={error ? "text-red-700" : ""}>
                {error || t("recordings.waiting")}
              </p>
              {error && (
                <p className="mt-1 flex gap-3">
                  <button
                    type="button"
                    className="underline"
                    onClick={() => void retry("recordings", client_uuid).then(send)}
                  >
                    {t("agent.outbox.retry")}
                  </button>
                  <button
                    type="button"
                    className="text-red-700 underline"
                    onClick={() => {
                      if (window.confirm(t("recordings.confirmDiscard")))
                        void discard("recordings", client_uuid);
                    }}
                  >
                    {t("recordings.discard")}
                  </button>
                </p>
              )}
            </li>
          ))}
        </ul>
      )}
      {others.length > 0 && (
        <details>
          <summary className="cursor-pointer text-xs font-medium text-slate-700">
            {t("execution.dictation.others", { count: others.length })}
          </summary>
          <ul className="mt-2 space-y-2">{others.map(row)}</ul>
        </details>
      )}
    </div>
  );
}

/**
 * « Déroulement et écarts constatés » : écrit à la main, ou dicté en une ou plusieurs synthèses
 * orales que Trasséo transcrit ; il propose ensuite d'en rédiger le rapport de déroulement.
 */
export function NarrativeField({
  orgId,
  projectId,
  activityId,
  value,
  entry,
  onChange,
  onBusy,
}: {
  orgId: string;
  projectId: string;
  activityId: string;
  value: string;
  /** Dates, lieu et participants de la fiche, pour que le rapport s'accorde avec elle. */
  entry: Omit<NarrativeRequest, "notes">;
  onChange: (update: (value: string) => string) => void;
  /** Micro ouvert ou rédaction en cours : enregistrer maintenant perdrait le travail. */
  onBusy: (busy: boolean) => void;
}): ReactNode {
  const { t } = useTranslation();
  const online = useOnline();
  const [open, setOpen] = useState(false);
  const [recording, setRecording] = useState(false);
  const [proposal, setProposal] = useState<{ content: string; missing: string[] } | null>(null);
  const job = useJob(orgId, (done) =>
    setProposal({
      content: String(done.result.content ?? ""),
      missing: (done.result.missing_information as string[] | undefined) ?? [],
    }),
  );
  const write = useMutation({
    mutationFn: () =>
      executionsApi.draftNarrative(orgId, projectId, activityId, { ...entry, notes: value }),
    onSuccess: (started) => {
      setProposal(null);
      job.start(started);
    },
  });
  const writing = write.isPending || job.running;
  const busy = recording || writing;
  useEffect(() => {
    onBusy(busy);
    return () => onBusy(false);
  }, [busy, onBusy]);
  const insert = useCallback(
    (text: string) => onChange((current) => append(current, text)),
    [onChange],
  );
  const take = (mode: "replace" | "append") => {
    const { content } = proposal!;
    onChange((current) => (mode === "replace" ? content : append(current, content)));
    setProposal(null);
  };

  return (
    <div className="space-y-2">
      <label className="block text-sm font-medium text-slate-700">
        {t("execution.notes")}
        <textarea
          className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm font-normal"
          rows={value.length > 400 ? 12 : 4}
          maxLength={20_000}
          placeholder={t("execution.notesPlaceholder")}
          value={value}
          onChange={(e) => {
            const text = e.target.value;
            onChange(() => text);
          }}
        />
      </label>
      <div className="flex flex-wrap gap-2">
        <Button
          type="button"
          variant="outline"
          aria-expanded={open}
          disabled={!activityId || recording}
          onClick={() => setOpen(!open)}
        >
          🎙 {t("execution.dictation.open")}
        </Button>
        <Button
          type="button"
          variant="outline"
          disabled={!activityId || !online || !value.trim() || busy}
          onClick={() => write.mutate()}
        >
          ✨ {t("execution.dictation.write")}
        </Button>
      </div>
      {writing && <JobProgress label={t("execution.dictation.writing")} job={job.job} stay />}
      <ErrorText error={write.error ?? job.error} />
      {proposal && !writing && (
        <div className="space-y-2 rounded-md border border-brand-200 bg-brand-50/40 p-3">
          <p className="text-xs font-medium text-brand-800">{t("execution.dictation.proposal")}</p>
          <p className="max-h-96 overflow-auto rounded-md bg-white p-3 text-sm whitespace-pre-line">
            {proposal.content}
          </p>
          {proposal.missing.length > 0 && (
            <p className="text-xs text-amber-800">
              {t("execution.dictation.missing", { items: proposal.missing.join(" ; ") })}
            </p>
          )}
          <div className="flex flex-wrap gap-2">
            <Button type="button" onClick={() => take("replace")}>
              {t("execution.dictation.replace")}
            </Button>
            <Button type="button" variant="outline" onClick={() => take("append")}>
              {t("tor.elaborateAppend")}
            </Button>
            <Button type="button" variant="ghost" onClick={() => setProposal(null)}>
              {t("tor.elaborateDiscard")}
            </Button>
          </div>
        </div>
      )}
      {open && activityId && (
        <DictationPanel
          key={activityId}
          orgId={orgId}
          projectId={projectId}
          activityId={activityId}
          onInsert={insert}
          onRecording={setRecording}
        />
      )}
    </div>
  );
}
