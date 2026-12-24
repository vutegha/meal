import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type ReactNode, useEffect, useMemo, useRef, useState } from "react";
import { useTranslation } from "react-i18next";

import { Button, ErrorText, Field, FileButton, Select } from "@/components/ui";
import { useCurrentOrg } from "@/features/orgs/useCurrentOrg";
import { AGENT_APP } from "@/lib/agentApp";
import {
  type ActivityRecording,
  fetchBlob,
  type LogframeNode,
  recordingsApi,
  tasksApi,
} from "@/lib/api";
import { clock } from "@/lib/clock";
import { formatDate } from "@/lib/format";
import { canWriteTasks } from "@/lib/mentions";
import {
  discard,
  newId,
  type PendingRecording,
  queueRecording,
  retry,
  syncOutbox,
  usePendingRecordings,
} from "@/lib/outbox";
import { projectKey, recordingsQuery } from "@/lib/queries";
import { keepAwake } from "@/lib/wakeLock";

/** Langues proposées pour la transcription (vide : détectée par Trasséo). */
const LANGUAGES = ["", "fr", "en", "sw", "ln", "pt"] as const;

const recordingsKey = (orgId: string, projectId: string, activityId: string) =>
  recordingsQuery(orgId, projectId, activityId).queryKey;

/** Durée acceptée par le serveur (90 minutes), avec un peu de marge. */
const MAX_SECONDS = 90 * 60 - 30;
/** Assez pour une voix claire : 90 minutes tiennent dans une vingtaine de Mo. */
const VOICE_BITRATE = 32_000;

function busy(recording: ActivityRecording): boolean {
  return (
    recording.status === "pending" ||
    recording.status === "transcribing" ||
    recording.analysis_status === "pending" ||
    recording.analysis_status === "running"
  );
}

function today(): string {
  const now = new Date();
  now.setMinutes(now.getMinutes() - now.getTimezoneOffset());
  return now.toISOString().slice(0, 10);
}

/**
 * Enregistrements audio de l'activité, à la manière d'Otter : enregistrer ou téléverser, puis
 * Trasséo transcrit (sur le serveur) et vous propose une analyse reprise dans les rapports.
 */
export function ActivityRecordings({
  orgId,
  projectId,
  activity,
  onUnsaved,
}: {
  orgId: string;
  projectId: string;
  activity: LogframeNode;
  /** Un enregistrement est en cours ou pas encore gardé : quitter l'écran le perdrait. */
  onUnsaved?: (unsaved: boolean) => void;
}) {
  const { t } = useTranslation();
  const { role } = useCurrentOrg();
  const canWrite = canWriteTasks(role);
  const [adding, setAdding] = useState(false);
  const [openId, setOpenId] = useState<string | null>(null);
  const recordings = useQuery({
    ...recordingsQuery(orgId, projectId, activity.id),
    // Transcription ou analyse en cours : la liste se met à jour seule.
    refetchInterval: (q) => (q.state.data?.some(busy) ? 4000 : false),
  });
  const list = recordings.data ?? [];
  const waiting = usePendingRecordings(activity.id);
  // Un enregistrement qui vient d'être envoyé s'ouvre dès que le serveur l'a reçu.
  const isOpen = (r: ActivityRecording) =>
    openId !== null && (r.id === openId || r.client_uuid === openId);

  return (
    <section className="space-y-3 rounded-lg border border-slate-200 p-3">
      <div className="flex items-start gap-2">
        <div className="min-w-0 flex-1">
          <h3 className="text-sm font-semibold">{t("recordings.title")}</h3>
          <p className="text-xs text-slate-500">{t("recordings.intro")}</p>
        </div>
        {canWrite && !adding && (
          <Button variant="outline" size="sm" onClick={() => setAdding(true)}>
            {t("recordings.add")}
          </Button>
        )}
      </div>
      {adding && (
        <NewRecording
          orgId={orgId}
          projectId={projectId}
          activity={activity}
          onUnsaved={onUnsaved}
          onDone={(sent) => {
            setAdding(false);
            if (sent) setOpenId(sent);
          }}
        />
      )}
      {recordings.isError && <ErrorText error={recordings.error} />}
      {list.length === 0 && waiting.length === 0 && !adding && !recordings.isLoading && (
        <p className="text-xs text-slate-500">{t("recordings.empty")}</p>
      )}
      <ul className="space-y-2">
        {waiting.map((recording) => (
          <WaitingRecording
            key={recording.client_uuid}
            orgId={orgId}
            projectId={projectId}
            activity={activity}
            recording={recording}
          />
        ))}
        {list.map((recording) => (
          <RecordingItem
            key={recording.id}
            orgId={orgId}
            projectId={projectId}
            activity={activity}
            recording={recording}
            open={isOpen(recording)}
            onToggle={() => setOpenId(isOpen(recording) ? null : recording.id)}
          />
        ))}
      </ul>
    </section>
  );
}

/** Envoie la file, puis relit la liste : l'enregistrement reçu y remplace celui en attente. */
function useSend(orgId: string, projectId: string, activityId: string) {
  const queryClient = useQueryClient();
  return async () => {
    await syncOutbox();
    await queryClient.invalidateQueries({ queryKey: recordingsKey(orgId, projectId, activityId) });
  };
}

/** Gardé sur l'appareil : il part tout seul au retour du réseau. */
function WaitingRecording({
  orgId,
  projectId,
  activity,
  recording,
}: {
  orgId: string;
  projectId: string;
  activity: LogframeNode;
  recording: PendingRecording;
}) {
  const { t } = useTranslation();
  const send = useSend(orgId, projectId, activity.id);
  const { meta, error, client_uuid } = recording;
  return (
    <li className="rounded-md border border-mango-100 bg-mango-50 p-2 text-sm">
      <p className="truncate font-medium">{meta.title || meta.filename}</p>
      <p role={error ? "alert" : "status"} className={`text-xs ${error ? "text-red-700" : ""}`}>
        {error || t("recordings.waiting")}
      </p>
      <div className="mt-1 flex gap-3 text-xs">
        {error && (
          <button
            type="button"
            className="min-h-8 text-slate-700 underline"
            onClick={() => void retry("recordings", client_uuid).then(send)}
          >
            {t("agent.outbox.retry")}
          </button>
        )}
        <button
          type="button"
          className="min-h-8 text-red-700 underline"
          onClick={() => {
            if (window.confirm(t("recordings.confirmDiscard")))
              void discard("recordings", client_uuid);
          }}
        >
          {t("recordings.discard")}
        </button>
      </div>
    </li>
  );
}

// --- Nouvel enregistrement : dans la fiche (micro) ou fichier téléversé ------------------------

type Captured = { blob: Blob; filename: string; seconds?: number };

function recorderType(): string {
  if (typeof MediaRecorder === "undefined") return "";
  for (const type of ["audio/webm;codecs=opus", "audio/webm", "audio/mp4", "audio/ogg"]) {
    if (MediaRecorder.isTypeSupported?.(type)) return type;
  }
  return "";
}

function Recorder({
  onCaptured,
  onActive,
}: {
  onCaptured: (captured: Captured) => void;
  onActive: (active: boolean) => void;
}) {
  const { t } = useTranslation();
  const [state, setState] = useState<"idle" | "recording" | "paused">("idle");
  const [seconds, setSeconds] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [interrupted, setInterrupted] = useState(false);
  const recorder = useRef<MediaRecorder | null>(null);
  const stream = useRef<MediaStream | null>(null);
  const chunks = useRef<Blob[]>([]);
  const elapsed = useRef(0);

  useEffect(() => {
    if (state !== "recording") return;
    const timer = window.setInterval(() => {
      elapsed.current += 1;
      setSeconds(elapsed.current);
      if (elapsed.current >= MAX_SECONDS) {
        recorder.current?.stop();
        setState("idle");
      }
    }, 1000);
    const sleep = keepAwake();
    // Application quittée (appel, autre application) : le téléphone coupe le micro. En pause,
    // la personne voit au retour qu'il faut reprendre, plutôt que d'enregistrer du silence.
    const onHidden = () => {
      if (!AGENT_APP || !document.hidden || recorder.current?.state !== "recording") return;
      recorder.current.pause();
      setInterrupted(true);
      setState("paused");
    };
    document.addEventListener("visibilitychange", onHidden);
    return () => {
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", onHidden);
      sleep();
    };
  }, [state]);
  useEffect(() => onActive(state !== "idle"), [state, onActive]);

  // Fiche fermée pendant l'enregistrement : le micro est libéré.
  useEffect(
    () => () => {
      if (recorder.current?.state !== "inactive") recorder.current?.stop();
      stream.current?.getTracks().forEach((track) => track.stop());
    },
    [],
  );

  const start = async () => {
    setError(null);
    if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined") {
      setError(t("recordings.recorder.unsupported"));
      return;
    }
    try {
      stream.current = await navigator.mediaDevices.getUserMedia({ audio: true });
    } catch {
      setError(t("recordings.recorder.denied"));
      return;
    }
    const type = recorderType();
    const media = new MediaRecorder(stream.current, {
      ...(type && { mimeType: type }),
      audioBitsPerSecond: VOICE_BITRATE,
    });
    chunks.current = [];
    elapsed.current = 0;
    setSeconds(0);
    media.ondataavailable = (event) => {
      if (event.data.size) chunks.current.push(event.data);
    };
    media.onstop = () => {
      stream.current?.getTracks().forEach((track) => track.stop());
      const mime = media.mimeType || type || "audio/webm";
      const blob = new Blob(chunks.current, { type: mime });
      const extension = mime.includes("mp4") ? "m4a" : mime.includes("ogg") ? "ogg" : "webm";
      if (blob.size)
        onCaptured({
          blob,
          filename: `enregistrement-${today()}.${extension}`,
          seconds: elapsed.current,
        });
    };
    // Morceaux réguliers : rien n'est perdu si l'onglet se ferme brutalement en fin de réunion.
    media.start(5000);
    recorder.current = media;
    setState("recording");
  };

  return (
    <div className="flex flex-wrap items-center gap-2">
      {state === "idle" ? (
        <Button type="button" onClick={() => void start()}>
          <span aria-hidden className="mr-1 inline-block size-2.5 rounded-full bg-red-500" />
          {t("recordings.recorder.start")}
        </Button>
      ) : (
        <>
          <span
            className="flex items-center gap-2 rounded-md bg-red-50 px-2 py-1 font-mono text-sm text-red-700"
            role="timer"
            aria-live="off"
          >
            <span
              aria-hidden
              className={`inline-block size-2.5 rounded-full bg-red-500 ${state === "recording" ? "animate-pulse" : ""}`}
            />
            {clock(seconds)}
          </span>
          {state === "recording" ? (
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={() => {
                recorder.current?.pause();
                setState("paused");
              }}
            >
              {t("recordings.recorder.pause")}
            </Button>
          ) : (
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={() => {
                recorder.current?.resume();
                setInterrupted(false);
                setState("recording");
              }}
            >
              {t("recordings.recorder.resume")}
            </Button>
          )}
          <Button
            type="button"
            size="sm"
            onClick={() => {
              recorder.current?.stop();
              setState("idle");
            }}
          >
            {t("recordings.recorder.stop")}
          </Button>
        </>
      )}
      {state !== "idle" && (
        <p
          role={interrupted ? "alert" : undefined}
          className={`w-full text-xs ${interrupted ? "text-red-700" : "text-slate-500"}`}
        >
          {t(interrupted ? "recordings.recorder.interrupted" : "recordings.recorder.hint")}
        </p>
      )}
      {error && (
        <p role="alert" className="w-full text-xs text-red-700">
          {error}
        </p>
      )}
    </div>
  );
}

function NewRecording({
  orgId,
  projectId,
  activity,
  onUnsaved,
  onDone,
}: {
  orgId: string;
  projectId: string;
  activity: LogframeNode;
  onUnsaved?: (unsaved: boolean) => void;
  /** Reçoit l'identifiant de l'enregistrement gardé, ou rien si l'on renonce. */
  onDone: (sent?: string) => void;
}) {
  const { t } = useTranslation();
  const send = useSend(orgId, projectId, activity.id);
  const [recording, setRecording] = useState(false);
  const [captured, setCaptured] = useState<Captured | null>(null);
  const [title, setTitle] = useState("");
  const [recordedOn, setRecordedOn] = useState(today());
  const [language, setLanguage] = useState("");
  const [consent, setConsent] = useState(false);
  const [analyze, setAnalyze] = useState(true);
  const preview = useMemo(() => (captured ? URL.createObjectURL(captured.blob) : null), [captured]);
  useEffect(() => () => (preview ? URL.revokeObjectURL(preview) : undefined), [preview]);

  const unsaved = recording || captured !== null;
  useEffect(() => {
    onUnsaved?.(unsaved);
    return () => onUnsaved?.(false);
  }, [unsaved, onUnsaved]);

  const save = useMutation({
    networkMode: "always",
    mutationFn: async () => {
      const input = {
        client_uuid: newId(),
        file: captured!.blob,
        filename: captured!.filename,
        title,
        recorded_on: recordedOn,
        language,
        consent_given: consent,
        analyze_after: analyze,
        duration_seconds: captured!.seconds,
      };
      try {
        // Gardé sur l'appareil d'abord : une coupure pendant l'envoi ne perd rien.
        await queueRecording(orgId, projectId, activity.id, input);
      } catch (error) {
        // Plus de place sur l'appareil : envoi direct, si le réseau est là.
        if (!navigator.onLine) throw error;
        await recordingsApi.add(orgId, projectId, activity.id, input);
      }
      return input.client_uuid;
    },
    onSuccess: (sent) => {
      void send();
      onDone(sent);
    },
  });

  return (
    <form
      className="space-y-3 rounded-md bg-slate-50 p-3"
      onSubmit={(event) => {
        event.preventDefault();
        if (captured && consent) save.mutate();
      }}
    >
      {captured ? (
        <div className="space-y-1">
          {preview && <audio src={preview} controls className="w-full" />}
          <p className="text-xs text-slate-500">
            {captured.filename}
            {captured.seconds !== undefined ? ` · ${clock(captured.seconds)}` : ""}{" "}
            <button
              type="button"
              className="underline"
              onClick={() => setCaptured(null)}
              disabled={save.isPending}
            >
              {t("recordings.form.replace")}
            </button>
          </p>
        </div>
      ) : (
        <div className="space-y-2">
          <Recorder onCaptured={setCaptured} onActive={setRecording} />
          <div className="flex items-center gap-2 text-xs text-slate-500">
            <span>{t("recordings.form.or")}</span>
            <FileButton
              label={t("recordings.form.upload")}
              accept="audio/*,video/mp4,video/webm,video/quicktime,.m4a,.mp3,.wav,.ogg,.amr,.3gp"
              onFile={(file) => {
                setCaptured({ blob: file, filename: file.name });
                if (!title) setTitle(file.name.replace(/\.[^.]+$/, ""));
              }}
            />
          </div>
        </div>
      )}
      <Field
        label={t("recordings.form.title")}
        placeholder={t("recordings.form.titlePlaceholder")}
        value={title}
        maxLength={200}
        onChange={(event) => setTitle(event.target.value)}
      />
      <div className="grid grid-cols-2 gap-2">
        <Field
          label={t("recordings.form.date")}
          type="date"
          value={recordedOn}
          required
          onChange={(event) => setRecordedOn(event.target.value)}
        />
        <Select
          label={t("recordings.form.language")}
          value={language}
          onChange={(event) => setLanguage(event.target.value)}
        >
          {LANGUAGES.map((code) => (
            <option key={code} value={code}>
              {t(`recordings.languages.${code || "auto"}`)}
            </option>
          ))}
        </Select>
      </div>
      <label className="flex items-start gap-2 text-sm">
        <input
          type="checkbox"
          className="mt-1"
          checked={consent}
          onChange={(event) => setConsent(event.target.checked)}
        />
        <span>{t("recordings.form.consent")}</span>
      </label>
      <label className="flex items-start gap-2 text-sm">
        <input
          type="checkbox"
          className="mt-1"
          checked={analyze}
          onChange={(event) => setAnalyze(event.target.checked)}
        />
        <span>{t("recordings.form.analyze")}</span>
      </label>
      <ErrorText error={save.error} />
      <div className="flex gap-2">
        <Button type="submit" disabled={!captured || !consent || save.isPending}>
          {save.isPending ? t("recordings.form.sending") : t("recordings.form.save")}
        </Button>
        <Button type="button" variant="ghost" onClick={() => onDone()} disabled={save.isPending}>
          {t("recordings.form.cancel")}
        </Button>
      </div>
    </form>
  );
}

// --- Un enregistrement : écoute, transcription horodatée, analyse --------------------------

function StatusBadge({ recording }: { recording: ActivityRecording }) {
  const { t } = useTranslation();
  let key: string = recording.status;
  if (recording.status === "transcribed") {
    if (recording.analysis_status === "pending" || recording.analysis_status === "running")
      key = "analyzing";
    else if (recording.minutes_validated_at) key = "validated";
    else if (recording.analysis_status === "done") key = "analyzed";
  }
  const tone =
    key === "failed"
      ? "bg-red-50 text-red-700"
      : ["validated", "analyzed", "transcribed"].includes(key)
        ? "bg-emerald-50 text-emerald-700"
        : "bg-amber-50 text-amber-800";
  return (
    <span className={`rounded px-1.5 py-0.5 text-[11px] font-medium ${tone}`}>
      {t(`recordings.status.${key}`)}
    </span>
  );
}

function RecordingItem({
  orgId,
  projectId,
  activity,
  recording,
  open,
  onToggle,
}: {
  orgId: string;
  projectId: string;
  activity: LogframeNode;
  recording: ActivityRecording;
  open: boolean;
  onToggle: () => void;
}) {
  const { i18n } = useTranslation();
  const day = new Date(`${recording.recorded_on}T12:00:00`).toLocaleDateString(i18n.language, {
    day: "numeric",
    month: "short",
    year: "numeric",
  });
  return (
    <li className="rounded-md border border-slate-200">
      <button
        type="button"
        className="flex w-full items-start gap-2 p-2 text-left hover:bg-slate-50"
        aria-expanded={open}
        onClick={onToggle}
      >
        <span aria-hidden className="mt-0.5 text-base">
          🎙
        </span>
        <span className="min-w-0 flex-1">
          <span className="block truncate text-sm font-medium">{recording.title}</span>
          <span className="block text-xs text-slate-500">
            {day}
            {recording.duration_seconds ? ` · ${clock(recording.duration_seconds)}` : ""}
            {recording.uploaded_by_name ? ` · ${recording.uploaded_by_name}` : ""}
          </span>
        </span>
        <StatusBadge recording={recording} />
      </button>
      {open && (
        <RecordingDetail
          orgId={orgId}
          projectId={projectId}
          activity={activity}
          recording={recording}
        />
      )}
    </li>
  );
}

function RecordingDetail({
  orgId,
  projectId,
  activity,
  recording,
}: {
  orgId: string;
  projectId: string;
  activity: LogframeNode;
  recording: ActivityRecording;
}) {
  const { t, i18n } = useTranslation();
  const queryClient = useQueryClient();
  const player = useRef<HTMLAudioElement>(null);
  // Le compte rendu d'abord : la transcription brute reste à côté, pour vérifier un passage.
  const [tab, setTab] = useState<"minutes" | "analysis" | "transcript">(
    recording.analysis || recording.analyze_after ? "minutes" : "transcript",
  );
  const [position, setPosition] = useState(0);
  const refresh = () =>
    queryClient.invalidateQueries({ queryKey: recordingsKey(orgId, projectId, activity.id) });
  const path = recordingsApi.filePath(orgId, projectId, recording.id);
  const blob = useQuery({
    queryKey: ["blob", path],
    queryFn: () => fetchBlob(path),
    staleTime: Infinity,
    enabled: !recording.audio_deleted_at,
  });
  const [url, setUrl] = useState<string>();
  useEffect(() => {
    if (!blob.data) return;
    const objectUrl = URL.createObjectURL(blob.data);
    // eslint-disable-next-line react-hooks/set-state-in-effect -- l'URL dépend d'une ressource externe à libérer
    setUrl(objectUrl);
    return () => URL.revokeObjectURL(objectUrl);
  }, [blob.data]);

  const seek = recording.audio_deleted_at
    ? undefined
    : (seconds: number) => {
        const audio = player.current;
        if (!audio) return;
        audio.currentTime = seconds;
        void audio.play().catch(() => undefined);
      };
  const analyze = useMutation({
    mutationFn: () => recordingsApi.analyze(orgId, projectId, recording.id),
    onSettled: refresh,
  });
  const transcribe = useMutation({
    mutationFn: () => recordingsApi.transcribe(orgId, projectId, recording.id),
    onSettled: refresh,
  });
  const validate = useMutation({
    mutationFn: (deleteAudio: boolean) =>
      recordingsApi.validate(orgId, projectId, recording.id, deleteAudio),
    onSuccess: async (updated) => {
      await refresh();
      if (!updated.audio_deleted_at) return;
      queryClient.removeQueries({ queryKey: ["blob", path] });
      // Copie gardée par une version précédente du site.
      if ("caches" in window)
        await caches
          .open("api")
          .then((cache) => cache.delete(path, { ignoreVary: true }))
          .catch(() => false);
    },
  });
  const remove = useMutation({
    mutationFn: () => recordingsApi.remove(orgId, projectId, recording.id),
    onSuccess: refresh,
  });
  const analyzing =
    recording.analysis_status === "pending" || recording.analysis_status === "running";
  const transcribing = recording.status === "pending" || recording.status === "transcribing";

  return (
    <div className="space-y-3 border-t border-slate-100 p-2">
      {recording.audio_deleted_at ? (
        <p className="rounded bg-slate-50 p-2 text-xs text-slate-600">
          {t("recordings.audioDeleted", {
            date: formatDate(recording.audio_deleted_at, i18n.language),
          })}
        </p>
      ) : url ? (
        <audio
          ref={player}
          src={url}
          controls
          className="w-full"
          onTimeUpdate={(event) => setPosition(event.currentTarget.currentTime)}
        />
      ) : (
        <div className="h-10 w-full animate-pulse rounded bg-slate-100" />
      )}
      <ErrorText error={blob.error} />

      {transcribing && (
        <p className="rounded bg-amber-50 p-2 text-xs text-amber-900">
          {t("recordings.transcribing")}
        </p>
      )}
      {recording.status === "failed" && (
        <p role="alert" className="rounded bg-red-50 p-2 text-xs text-red-800">
          {recording.error || t("recordings.status.failed")}
        </p>
      )}

      {recording.status === "transcribed" && (
        <>
          <div role="tablist" className="flex gap-1 border-b border-slate-200 text-sm">
            {(["minutes", "analysis", "transcript"] as const).map((key) => (
              <button
                key={key}
                role="tab"
                type="button"
                aria-selected={tab === key}
                className={`-mb-px border-b-2 px-2 py-1 ${tab === key ? "border-brand-600 font-semibold text-slate-900" : "border-transparent text-slate-500"}`}
                onClick={() => setTab(key)}
              >
                {t(`recordings.tabs.${key}`)}
              </button>
            ))}
          </div>
          {tab === "transcript" ? (
            <Transcript
              orgId={orgId}
              projectId={projectId}
              recording={recording}
              position={position}
              onSeek={seek}
              onSaved={refresh}
            />
          ) : tab === "minutes" && recording.analysis && !analyzing && !analyze.isPending ? (
            <Minutes
              orgId={orgId}
              projectId={projectId}
              recording={recording}
              onSaved={refresh}
              onRedo={() => analyze.mutate()}
              validating={validate.isPending}
              onValidate={(deleteAudio) => validate.mutate(deleteAudio)}
            />
          ) : (
            <Analysis
              orgId={orgId}
              projectId={projectId}
              activity={activity}
              recording={recording}
              analyzing={analyzing || analyze.isPending}
              onAnalyze={() => analyze.mutate()}
              onSeek={seek}
            />
          )}
        </>
      )}
      <ErrorText error={validate.error ?? analyze.error ?? transcribe.error ?? remove.error} />
      {recording.can_edit && (
        <div className="flex flex-wrap gap-3 text-xs">
          {!transcribing && !recording.audio_deleted_at && (
            <button
              type="button"
              className="text-slate-500 underline"
              disabled={transcribe.isPending}
              onClick={() => transcribe.mutate()}
            >
              {t("recordings.retranscribe")}
            </button>
          )}
          <button
            type="button"
            className="text-red-700 underline"
            disabled={remove.isPending}
            onClick={() => {
              if (window.confirm(t("recordings.confirmDelete"))) remove.mutate();
            }}
          >
            {t("recordings.delete")}
          </button>
        </div>
      )}
    </div>
  );
}

function Transcript({
  orgId,
  projectId,
  recording,
  position,
  onSeek,
  onSaved,
}: {
  orgId: string;
  projectId: string;
  recording: ActivityRecording;
  position: number;
  onSeek?: (seconds: number) => void;
  onSaved: () => void;
}) {
  const { t } = useTranslation();
  const [query, setQuery] = useState("");
  const [editing, setEditing] = useState(false);
  const [text, setText] = useState(recording.transcript);
  const save = useMutation({
    mutationFn: () => recordingsApi.update(orgId, projectId, recording.id, { transcript: text }),
    onSuccess: () => {
      setEditing(false);
      onSaved();
    },
  });
  const timed = recording.segments.length > 0 && !recording.transcript_edited_at;
  const needle = query.trim().toLowerCase();
  const segments = needle
    ? recording.segments.filter((s) => s.text.toLowerCase().includes(needle))
    : recording.segments;

  if (editing)
    return (
      <div className="space-y-2">
        <textarea
          className="h-60 w-full rounded-md border border-slate-300 p-2 text-sm"
          value={text}
          aria-label={t("recordings.transcript.edit")}
          onChange={(event) => setText(event.target.value)}
        />
        <p className="text-xs text-slate-500">{t("recordings.transcript.editHint")}</p>
        <ErrorText error={save.error} />
        <div className="flex gap-2">
          <Button size="sm" onClick={() => save.mutate()} disabled={save.isPending}>
            {t("recordings.transcript.save")}
          </Button>
          <Button size="sm" variant="ghost" onClick={() => setEditing(false)}>
            {t("recordings.form.cancel")}
          </Button>
        </div>
      </div>
    );

  return (
    <div className="space-y-2">
      <div className="flex items-center gap-2">
        {timed && (
          <input
            type="search"
            className="min-w-0 flex-1 rounded-md border border-slate-300 px-2 py-1 text-sm"
            placeholder={t("recordings.transcript.search")}
            aria-label={t("recordings.transcript.search")}
            value={query}
            onChange={(event) => setQuery(event.target.value)}
          />
        )}
        {recording.can_edit && (
          <button
            type="button"
            className="ml-auto text-xs text-slate-500 underline"
            onClick={() => {
              setText(recording.transcript);
              setEditing(true);
            }}
          >
            {t("recordings.transcript.edit")}
          </button>
        )}
      </div>
      {recording.detected_language && (
        <p className="text-xs text-slate-500">
          {t("recordings.transcript.language", {
            language: t(`recordings.languages.${recording.detected_language}`, {
              defaultValue: recording.detected_language,
            }),
          })}
          {recording.transcript_edited_at ? ` · ${t("recordings.transcript.edited")}` : ""}
        </p>
      )}
      {timed ? (
        <ol className="max-h-80 space-y-1 overflow-y-auto pr-1 text-sm">
          {segments.map((segment) => {
            const current = position >= segment.start && position < segment.end;
            return (
              <li
                key={segment.start}
                className={`flex gap-2 rounded ${current ? "bg-brand-50" : ""}`}
              >
                <button
                  type="button"
                  className="shrink-0 font-mono text-xs text-brand-700 enabled:hover:underline disabled:text-slate-500"
                  disabled={!onSeek}
                  onClick={() => onSeek?.(segment.start)}
                  aria-label={t("recordings.transcript.playFrom", { time: clock(segment.start) })}
                >
                  {clock(segment.start)}
                </button>
                <span>
                  <Highlight text={segment.text} needle={needle} />
                </span>
              </li>
            );
          })}
          {segments.length === 0 && (
            <li className="text-xs text-slate-500">{t("recordings.transcript.noMatch")}</li>
          )}
        </ol>
      ) : (
        <p className="max-h-80 overflow-y-auto whitespace-pre-wrap text-sm">
          {recording.transcript}
        </p>
      )}
    </div>
  );
}

function Highlight({ text, needle }: { text: string; needle: string }) {
  if (!needle) return <>{text}</>;
  const index = text.toLowerCase().indexOf(needle);
  if (index < 0) return <>{text}</>;
  return (
    <>
      {text.slice(0, index)}
      <mark>{text.slice(index, index + needle.length)}</mark>
      {text.slice(index + needle.length)}
    </>
  );
}

/** Compte rendu rédigé par Trasséo à partir de la transcription : titres « ## », corrigeable. */
function Minutes({
  orgId,
  projectId,
  recording,
  onSaved,
  onRedo,
  validating,
  onValidate,
}: {
  orgId: string;
  projectId: string;
  recording: ActivityRecording;
  onSaved: () => void;
  onRedo: () => void;
  validating: boolean;
  onValidate: (deleteAudio: boolean) => void;
}) {
  const { t, i18n } = useTranslation();
  const [deleteAudio, setDeleteAudio] = useState(true);
  const erasing = !recording.audio_deleted_at && deleteAudio;
  const validate = (withAudio: boolean) => {
    if (!withAudio || window.confirm(t("recordings.minutes.confirmErase"))) onValidate(withAudio);
  };
  const minutes = recording.analysis?.minutes ?? "";
  const [editing, setEditing] = useState(false);
  const [text, setText] = useState(minutes);
  const [copied, setCopied] = useState(false);
  const save = useMutation({
    mutationFn: () => recordingsApi.update(orgId, projectId, recording.id, { minutes: text }),
    onSuccess: () => {
      setEditing(false);
      onSaved();
    },
  });
  if (editing)
    return (
      <div className="space-y-2">
        <textarea
          className="h-80 w-full rounded-md border border-slate-300 p-2 text-sm"
          value={text}
          aria-label={t("recordings.minutes.edit")}
          onChange={(event) => setText(event.target.value)}
        />
        <p className="text-xs text-slate-500">{t("recordings.minutes.editHint")}</p>
        <ErrorText error={save.error} />
        <div className="flex gap-2">
          <Button size="sm" onClick={() => save.mutate()} disabled={save.isPending}>
            {t("recordings.minutes.save")}
          </Button>
          <Button size="sm" variant="ghost" onClick={() => setEditing(false)}>
            {t("recordings.form.cancel")}
          </Button>
        </div>
      </div>
    );
  if (!minutes.trim())
    return (
      <div className="space-y-2">
        <p className="text-xs text-slate-500">{t("recordings.minutes.missing")}</p>
        {recording.can_edit && (
          <Button size="sm" onClick={onRedo}>
            {t("recordings.minutes.run")}
          </Button>
        )}
      </div>
    );
  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-center gap-3 text-xs">
        <span className="min-w-52 flex-1 text-slate-500">
          {recording.minutes_edited
            ? t("recordings.minutes.edited")
            : t("recordings.minutes.proposed")}
        </span>
        <button
          type="button"
          className="text-brand-700 underline"
          onClick={() => {
            void navigator.clipboard?.writeText(minutes);
            setCopied(true);
          }}
        >
          {copied ? t("recordings.analysis.copied") : t("recordings.analysis.copy")}
        </button>
        {recording.can_edit && (
          <button
            type="button"
            className="text-slate-500 underline"
            onClick={() => {
              setText(minutes);
              setEditing(true);
            }}
          >
            {t("recordings.minutes.edit")}
          </button>
        )}
      </div>
      <article className="space-y-1 text-sm">
        {minutes.split("\n").map((line, index) => {
          const heading = /^#{1,3}\s+(.*)$/.exec(line.trim());
          if (heading)
            return (
              <h4
                key={index}
                className="pt-2 text-xs font-semibold uppercase tracking-wide text-slate-500"
              >
                {heading[1]}
              </h4>
            );
          if (!line.trim()) return null;
          const item = /^[-•]\s+(.*)$/.exec(line.trim());
          return item ? (
            <p key={index} className="pl-3">
              • {item[1]}
            </p>
          ) : (
            <p key={index}>{line}</p>
          );
        })}
      </article>
      {recording.minutes_validated_at ? (
        <p className="flex flex-wrap items-center gap-x-3 rounded-md bg-emerald-50 p-2 text-xs text-emerald-800">
          {t("recordings.minutes.validated", {
            name: recording.minutes_validated_by_name ?? "–",
            date: formatDate(recording.minutes_validated_at, i18n.language),
          })}
          {recording.can_edit && !recording.audio_deleted_at && (
            <button
              type="button"
              className="min-h-8 text-red-700 underline"
              disabled={validating}
              onClick={() => validate(true)}
            >
              {t("recordings.minutes.erase")}
            </button>
          )}
        </p>
      ) : (
        recording.can_edit && (
          <div className="space-y-2 rounded-md bg-slate-50 p-2">
            {!recording.audio_deleted_at && (
              <label className="flex items-start gap-2 text-sm">
                <input
                  type="checkbox"
                  className="mt-1"
                  checked={deleteAudio}
                  onChange={(event) => setDeleteAudio(event.target.checked)}
                />
                <span>{t("recordings.minutes.eraseOption")}</span>
              </label>
            )}
            <Button size="sm" disabled={validating} onClick={() => validate(erasing)}>
              {t("recordings.minutes.validate")}
            </Button>
          </div>
        )
      )}
      {recording.can_edit && (
        <button type="button" className="text-xs text-slate-500 underline" onClick={onRedo}>
          {t("recordings.minutes.again")}
        </button>
      )}
    </div>
  );
}

function List({ title, items }: { title: string; items: ReactNode[] }) {
  if (!items.length) return null;
  return (
    <div>
      <h4 className="text-xs font-semibold uppercase tracking-wide text-slate-500">{title}</h4>
      <ul className="mt-1 list-disc space-y-0.5 pl-5 text-sm">
        {items.map((item, index) => (
          <li key={index}>{item}</li>
        ))}
      </ul>
    </div>
  );
}

function Analysis({
  orgId,
  projectId,
  activity,
  recording,
  analyzing,
  onAnalyze,
  onSeek,
}: {
  orgId: string;
  projectId: string;
  activity: LogframeNode;
  recording: ActivityRecording;
  analyzing: boolean;
  onAnalyze: () => void;
  onSeek?: (seconds: number) => void;
}) {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const [created, setCreated] = useState<Set<number>>(new Set());
  const [copied, setCopied] = useState(false);
  const addTask = useMutation({
    mutationFn: ({ title }: { index: number; title: string }) =>
      tasksApi.create(orgId, projectId, { title, activity_id: activity.id }),
    onSuccess: (_, { index }) => {
      setCreated((previous) => new Set(previous).add(index));
      void queryClient.invalidateQueries({ queryKey: projectKey(orgId, projectId) });
    },
  });
  const analysis = recording.analysis;
  const refs = recording.indicator_refs ?? {};
  const indicator = (ref: string) => (ref ? (refs[ref] ?? ref) : "");

  if (analyzing)
    return (
      <p className="rounded bg-amber-50 p-2 text-xs text-amber-900">{t("recordings.analyzing")}</p>
    );
  if (!analysis)
    return (
      <div className="space-y-2">
        {recording.analysis_status === "failed" && (
          <p role="alert" className="rounded bg-red-50 p-2 text-xs text-red-800">
            {recording.analysis_error || t("recordings.analysis.failed")}
          </p>
        )}
        <p className="text-xs text-slate-500">{t("recordings.analysis.intro")}</p>
        {recording.can_edit && (
          <Button size="sm" onClick={onAnalyze}>
            {t("recordings.analysis.run")}
          </Button>
        )}
      </div>
    );

  return (
    <div className="space-y-3">
      <p className="text-xs text-slate-500">{t("recordings.analysis.proposed")}</p>
      <p className="text-sm">{analysis.summary}</p>
      <List title={t("recordings.analysis.keyPoints")} items={analysis.key_points ?? []} />
      <List title={t("recordings.analysis.decisions")} items={analysis.decisions ?? []} />
      {(analysis.action_items ?? []).length > 0 && (
        <div>
          <h4 className="text-xs font-semibold uppercase tracking-wide text-slate-500">
            {t("recordings.analysis.actions")}
          </h4>
          <ul className="mt-1 space-y-1 text-sm">
            {(analysis.action_items ?? []).map((item, index) => (
              <li key={index} className="flex items-start gap-2">
                <span className="min-w-0 flex-1">
                  {item.title}
                  {(item.owner_role || item.due) && (
                    <span className="text-xs text-slate-500">
                      {" "}
                      · {[item.owner_role, item.due].filter(Boolean).join(" · ")}
                    </span>
                  )}
                </span>
                {created.has(index) ? (
                  <span className="text-xs text-emerald-700">
                    {t("recordings.analysis.taskCreated")}
                  </span>
                ) : (
                  recording.can_edit && (
                    <button
                      type="button"
                      className="shrink-0 text-xs text-brand-700 underline"
                      disabled={addTask.isPending}
                      onClick={() => addTask.mutate({ index, title: item.title })}
                    >
                      {t("recordings.analysis.createTask")}
                    </button>
                  )
                )}
              </li>
            ))}
          </ul>
          <ErrorText error={addTask.error} />
        </div>
      )}
      <List
        title={t("recordings.analysis.figures")}
        items={(analysis.figures ?? []).map((figure) => (
          <>
            <strong>{figure.value}</strong> {figure.label}
            {figure.indicator_ref && (
              <span className="text-xs text-slate-500"> · {indicator(figure.indicator_ref)}</span>
            )}
          </>
        ))}
      />
      <List
        title={t("recordings.analysis.indicators")}
        items={(analysis.indicator_observations ?? []).map((o) => (
          <>
            <span className="font-medium">{indicator(o.indicator_ref)}</span> : {o.observation}
          </>
        ))}
      />
      <List title={t("recordings.analysis.issues")} items={analysis.issues ?? []} />
      <List title={t("recordings.analysis.feedback")} items={analysis.community_feedback ?? []} />
      <List
        title={t("recordings.analysis.quotes")}
        items={(analysis.quotes ?? []).map((quote) => (
          <>
            « {quote.text} »{" "}
            <button
              type="button"
              className="font-mono text-xs text-brand-700 enabled:hover:underline disabled:text-slate-500"
              disabled={!onSeek}
              onClick={() => onSeek?.(quote.start ?? 0)}
            >
              {clock(quote.start ?? 0)}
            </button>
          </>
        ))}
      />
      {analysis.report_paragraph && (
        <div className="rounded-md bg-slate-50 p-2">
          <div className="flex items-center">
            <h4 className="flex-1 text-xs font-semibold uppercase tracking-wide text-slate-500">
              {t("recordings.analysis.forReport")}
            </h4>
            <button
              type="button"
              className="text-xs text-brand-700 underline"
              onClick={() => {
                void navigator.clipboard?.writeText(analysis.report_paragraph ?? "");
                setCopied(true);
              }}
            >
              {copied ? t("recordings.analysis.copied") : t("recordings.analysis.copy")}
            </button>
          </div>
          <p className="mt-1 text-sm">{analysis.report_paragraph}</p>
          <p className="mt-1 text-xs text-slate-500">{t("recordings.analysis.inReports")}</p>
        </div>
      )}
      {recording.can_edit && (
        <button type="button" className="text-xs text-slate-500 underline" onClick={onAnalyze}>
          {t("recordings.analysis.again")}
        </button>
      )}
    </div>
  );
}
