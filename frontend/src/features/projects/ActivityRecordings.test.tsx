import "fake-indexeddb/auto";

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";

import * as api from "@/lib/api";
import { type ActivityRecording, type LogframeNode, recordingsApi, tasksApi } from "@/lib/api";
import { clock } from "@/lib/clock";
import { purgeOutbox } from "@/lib/outbox";

import { ActivityRecordings } from "./ActivityRecordings";

vi.mock("@/features/orgs/useCurrentOrg", () => ({
  useCurrentOrg: () => ({ role: "field_agent", me: { id: "u1" } }),
}));

const activity = { id: "a1", code: "A1.1.1", title: "Former 30 AVEC" } as LogframeNode;

const recording: ActivityRecording = {
  id: "r1",
  activity_id: "a1",
  title: "Réunion de lancement",
  recorded_on: "2026-03-10",
  filename: "reunion.webm",
  content_type: "audio/webm",
  size_bytes: 1200,
  duration_seconds: 125,
  language: "",
  detected_language: "fr",
  status: "transcribed",
  error: "",
  transcript: "Bonjour à toutes. Nous sommes 32 participantes.",
  segments: [
    { start: 0, end: 2.5, text: "Bonjour à toutes." },
    { start: 62, end: 70, text: "Nous sommes 32 participantes." },
  ],
  transcript_edited_at: null,
  analyze_after: true,
  analysis_status: "done",
  analysis: {
    minutes:
      "## Objet de la rencontre\nLancement des AVEC.\n## Décisions prises\n- Cotisation de 500 FC",
    summary: "Réunion de lancement des AVEC avec 32 participantes.",
    key_points: ["Réunion chaque semaine"],
    decisions: ["Cotisation de 500 FC"],
    action_items: [{ title: "Acheter les kits AVEC", owner_role: "Animateur", due: "" }],
    figures: [{ label: "participantes", value: "32", indicator_ref: "I1" }],
    indicator_observations: [],
    issues: [],
    community_feedback: ["Séances le samedi"],
    quotes: [],
    report_paragraph: "La réunion a réuni 32 participantes.",
  },
  analysis_error: "",
  analyzed_at: "2026-03-10T12:00:00Z",
  uploaded_by_name: "Amani",
  created_at: "2026-03-10T11:00:00Z",
  indicator_refs: { I1: "IR1 AVEC fonctionnelles" },
  minutes_edited: false,
  minutes_validated_at: null,
  minutes_validated_by_name: null,
  audio_deleted_at: null,
  client_uuid: null,
  can_edit: true,
};

// jsdom ne crée pas d'URL pour un Blob.
URL.createObjectURL = () => "blob:test";
URL.revokeObjectURL = () => undefined;

afterEach(async () => {
  vi.restoreAllMocks();
  await purgeOutbox();
});

function renderSection() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <ActivityRecordings orgId="o1" projectId="p1" activity={activity} />
    </QueryClientProvider>,
  );
}

it("formats recording instants", () => {
  expect(clock(5)).toBe("00:05");
  expect(clock(125.7)).toBe("02:05");
  expect(clock(3725)).toBe("1:02:05");
});

it("shows the analysis, turns an action into a task and searches the transcript", async () => {
  vi.spyOn(recordingsApi, "list").mockResolvedValue([recording]);
  vi.spyOn(api, "fetchBlob").mockResolvedValue(new Blob(["x"], { type: "audio/webm" }));
  const create = vi.spyOn(tasksApi, "create").mockResolvedValue({} as never);
  renderSection();
  fireEvent.click(await screen.findByText("Réunion de lancement"));
  expect(screen.getByText("Compte rendu prêt")).toBeInTheDocument();
  // Le compte rendu s'ouvre en premier, avec ses titres.
  expect(screen.getByRole("heading", { name: "Décisions prises" })).toBeInTheDocument();
  expect(screen.getByText("• Cotisation de 500 FC")).toBeInTheDocument();
  fireEvent.click(screen.getByRole("tab", { name: "Analyse" }));
  expect(screen.getByText(/avec 32 participantes\./)).toBeInTheDocument();
  expect(screen.getByText(/IR1 AVEC fonctionnelles/)).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Créer la tâche" }));
  await waitFor(() => expect(create).toHaveBeenCalled());
  expect(create.mock.calls[0][2]).toEqual({ title: "Acheter les kits AVEC", activity_id: "a1" });
  expect(await screen.findByText("Tâche créée")).toBeInTheDocument();

  fireEvent.click(screen.getByRole("tab", { name: "Transcription" }));
  expect(screen.getByRole("button", { name: "Écouter à partir de 01:02" })).toBeInTheDocument();
  fireEvent.change(screen.getByRole("searchbox"), { target: { value: "bonjour" } });
  expect(screen.queryByText(/32 participantes/)).not.toBeInTheDocument();
  expect(screen.getByText("Bonjour")).toBeInTheDocument();
});

it("requires consent before sending a recording", async () => {
  vi.spyOn(recordingsApi, "list").mockResolvedValue([]);
  const add = vi.spyOn(recordingsApi, "add").mockResolvedValue(recording);
  renderSection();
  fireEvent.click(await screen.findByRole("button", { name: "Nouvel enregistrement" }));
  const input = document.querySelector<HTMLInputElement>('input[type="file"]')!;
  fireEvent.change(input, {
    target: { files: [new File(["abc"], "atelier.m4a", { type: "audio/mp4" })] },
  });
  const send = screen.getByRole("button", { name: "Enregistrer et transcrire" });
  expect(send).toBeDisabled();
  fireEvent.click(screen.getByLabelText(/ont donné leur accord/));
  fireEvent.click(send);
  await waitFor(() => expect(add).toHaveBeenCalled());
  expect(add.mock.calls[0][3]).toMatchObject({
    filename: "atelier.m4a",
    title: "atelier",
    consent_given: true,
    analyze_after: true,
    language: "",
  });
});

it("keeps a recording on the device when the network is down", async () => {
  vi.spyOn(recordingsApi, "list").mockResolvedValue([]);
  const add = vi.spyOn(recordingsApi, "add").mockRejectedValue(new TypeError("Failed to fetch"));
  renderSection();
  fireEvent.click(await screen.findByRole("button", { name: "Nouvel enregistrement" }));
  fireEvent.change(document.querySelector<HTMLInputElement>('input[type="file"]')!, {
    target: { files: [new File(["abc"], "village.m4a", { type: "audio/mp4" })] },
  });
  fireEvent.click(screen.getByLabelText(/ont donné leur accord/));
  fireEvent.click(screen.getByRole("button", { name: "Enregistrer et transcrire" }));
  expect(await screen.findByText("village")).toBeInTheDocument();
  expect(screen.getByText(/en attente du réseau/)).toBeInTheDocument();
  await waitFor(() => expect(add).toHaveBeenCalled());
});

it("validates the minutes and erases the audio once confirmed", async () => {
  const done = {
    ...recording,
    minutes_validated_at: "2026-03-11T10:00:00Z",
    minutes_validated_by_name: "Amani",
    audio_deleted_at: "2026-03-11T10:00:00Z",
  };
  const list = vi.spyOn(recordingsApi, "list").mockResolvedValue([recording]);
  vi.spyOn(api, "fetchBlob").mockResolvedValue(new Blob(["x"], { type: "audio/webm" }));
  const validate = vi.spyOn(recordingsApi, "validate").mockResolvedValue(done);
  const confirm = vi.spyOn(window, "confirm").mockReturnValue(false);
  renderSection();
  fireEvent.click(await screen.findByText("Réunion de lancement"));
  const button = screen.getByRole("button", { name: "Valider le compte rendu" });
  fireEvent.click(button);
  expect(validate).not.toHaveBeenCalled();

  confirm.mockReturnValue(true);
  list.mockResolvedValue([done]);
  fireEvent.click(button);
  await waitFor(() => expect(validate).toHaveBeenCalledWith("o1", "p1", "r1", true));
  expect(await screen.findByText(/Audio effacé le/)).toBeInTheDocument();
  expect(screen.getByText(/Validé par Amani/)).toBeInTheDocument();
  expect(document.querySelector("audio")).toBeNull();
  expect(screen.queryByText("Relancer la transcription")).not.toBeInTheDocument();
  fireEvent.click(screen.getByRole("tab", { name: "Transcription" }));
  expect(screen.getByRole("button", { name: "Écouter à partir de 01:02" })).toBeDisabled();
});
