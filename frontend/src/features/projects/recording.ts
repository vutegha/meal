import type { ActivityRecording } from "@/lib/api";

/** Transcription ou analyse en cours sur le serveur. */
export function recordingBusy(recording: ActivityRecording): boolean {
  return (
    recording.status === "pending" ||
    recording.status === "transcribing" ||
    recording.analysis_status === "pending" ||
    recording.analysis_status === "running"
  );
}

/** Date du jour, à l'heure locale. */
export function today(): string {
  const now = new Date();
  now.setMinutes(now.getMinutes() - now.getTimezoneOffset());
  return now.toISOString().slice(0, 10);
}
