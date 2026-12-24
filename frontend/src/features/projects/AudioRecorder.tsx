import { useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";

import { Button } from "@/components/ui";
import { AGENT_APP } from "@/lib/agentApp";
import { clock } from "@/lib/clock";
import { keepAwake } from "@/lib/wakeLock";

import { today } from "./recording";

/** Durée acceptée par le serveur (90 minutes), avec un peu de marge. */
const MAX_SECONDS = 90 * 60 - 30;
/** Assez pour une voix claire : 90 minutes tiennent dans une vingtaine de Mo. */
const VOICE_BITRATE = 32_000;

export type Captured = { blob: Blob; filename: string; seconds?: number };

function recorderType(): string {
  if (typeof MediaRecorder === "undefined") return "";
  for (const type of ["audio/webm;codecs=opus", "audio/webm", "audio/mp4", "audio/ogg"]) {
    if (MediaRecorder.isTypeSupported?.(type)) return type;
  }
  return "";
}

/** Enregistrement au micro : démarrer, pause, reprendre, terminer. */
export function Recorder({
  onCaptured,
  onActive,
  startLabel,
}: {
  onCaptured: (captured: Captured) => void;
  onActive: (active: boolean) => void;
  startLabel?: string;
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
          {startLabel ?? t("recordings.recorder.start")}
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
