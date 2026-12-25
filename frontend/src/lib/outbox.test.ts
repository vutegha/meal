import { afterEach, beforeEach, expect, it, vi } from "vitest";

import type { ExecutionInput } from "./api";
import {
  countPending,
  discard,
  executionDraft,
  listOutbox,
  newId,
  outbox,
  purgeOutbox,
  queueAction,
  queueExecution,
  queueFeedback,
  queueRecording,
  retry,
  sendOrQueue,
  syncOutbox,
} from "./outbox";
import { tokenStore } from "./tokens";

const body = (): ExecutionInput => ({
  activity_id: "a1",
  title: "Formation",
  start_date: "2026-03-14",
  end_date: null,
  location: "Kiwanja",
  latitude: null,
  longitude: null,
  participants: { women: 2, men: 1, girls: 0, boys: 0, with_disability: 0 },
  notes: "",
  status: "completed",
  client_uuid: newId(),
});

const photo = () => ({
  file: new Blob(["jpeg"], { type: "image/jpeg" }),
  filename: "photo.jpg",
  meta: { kind: "photo" as const, caption: "", consent_given: true, client_uuid: newId() },
});

beforeEach(async () => {
  tokenStore.set({ access_token: "a", refresh_token: "r" });
  await outbox.executions.clear();
  await outbox.evidence.clear();
  await outbox.feedback.clear();
  await outbox.submissions.clear();
  await outbox.actions.clear();
  await outbox.recordings.clear();
  await outbox.recordingFiles.clear();
});
afterEach(() => vi.restoreAllMocks());

it("keeps entries while offline, then sends execution before its files", async () => {
  const execution = body();
  await queueExecution("o", "p", execution, [photo()]);

  vi.spyOn(globalThis, "fetch").mockRejectedValue(new TypeError("Failed to fetch"));
  expect(await syncOutbox()).toEqual({ sent: 0, rejected: 0, offline: true });
  expect(await outbox.executions.count()).toBe(1);

  const fetch = vi
    .spyOn(globalThis, "fetch")
    .mockResolvedValueOnce(new Response(JSON.stringify({ id: "exe-1" }), { status: 201 }))
    .mockResolvedValueOnce(new Response(JSON.stringify({ id: "ev-1" }), { status: 201 }));
  fetch.mockClear();
  expect(await syncOutbox()).toEqual({ sent: 2, rejected: 0, offline: false });

  const [first, second] = fetch.mock.calls;
  expect(first[0]).toBe("/api/v1/orgs/o/projects/p/executions");
  expect(JSON.parse(first[1]!.body as string).client_uuid).toBe(execution.client_uuid);
  expect(second[0]).toBe("/api/v1/orgs/o/projects/p/executions/exe-1/evidence");
  expect((second[1]!.body as FormData).get("kind")).toBe("photo");
  expect(await outbox.executions.count()).toBe(0);
  expect(await outbox.evidence.count()).toBe(0);
});

it("marks refused entries instead of retrying them forever", async () => {
  await queueExecution("o", "p", body(), []);
  vi.spyOn(globalThis, "fetch").mockResolvedValue(
    new Response(JSON.stringify({ detail: "Seule une activité peut être exécutée" }), {
      status: 422,
    }),
  );
  expect(await syncOutbox()).toEqual({ sent: 0, rejected: 1, offline: false });
  const [entry] = await outbox.executions.toArray();
  expect(entry.error).toBe("Seule une activité peut être exécutée");
  expect(await syncOutbox()).toEqual({ sent: 0, rejected: 0, offline: false });
});

it("sends feedback recorded offline once the network is back", async () => {
  const feedback = {
    received_on: "2026-03-17",
    channel: "community_meeting" as const,
    category: "complaint" as const,
    description: "Les séances commencent trop tard.",
    location: "Kiwanja",
    activity_id: null,
    anonymous: true,
    contact: "",
    client_uuid: newId(),
  };
  await queueFeedback("o", "p", feedback);
  vi.spyOn(globalThis, "fetch").mockRejectedValue(new TypeError("Failed to fetch"));
  expect(await syncOutbox()).toEqual({ sent: 0, rejected: 0, offline: true });
  expect(await outbox.feedback.count()).toBe(1);

  const fetch = vi
    .spyOn(globalThis, "fetch")
    .mockResolvedValueOnce(new Response(JSON.stringify({ id: "f-1" }), { status: 201 }));
  fetch.mockClear();
  expect(await syncOutbox()).toEqual({ sent: 1, rejected: 0, offline: false });
  expect(fetch.mock.calls[0][0]).toBe("/api/v1/orgs/o/projects/p/feedback");
  expect(JSON.parse(fetch.mock.calls[0][1]!.body as string).client_uuid).toBe(feedback.client_uuid);
  expect(await outbox.feedback.count()).toBe(0);
});

/** Jeton d'accès au format JWT dont seul le champ `sub` compte ici. */
const tokensFor = (userId: string) => ({
  access_token: `h.${btoa(JSON.stringify({ sub: userId }))}.s`,
  refresh_token: "r",
});

it("never sends one agent's entries with another agent's account", async () => {
  tokenStore.set(tokensFor("agent-a"));
  await queueExecution("o", "p", body(), [photo()]);
  expect((await outbox.executions.toArray())[0].userId).toBe("agent-a");

  tokenStore.set(tokensFor("agent-b"));
  const fetch = vi.spyOn(globalThis, "fetch");
  expect(await syncOutbox()).toEqual({ sent: 0, rejected: 0, offline: false });
  expect(fetch).not.toHaveBeenCalled();
  expect(await outbox.executions.count()).toBe(1);

  tokenStore.set(tokensFor("agent-a"));
  fetch
    .mockResolvedValueOnce(new Response(JSON.stringify({ id: "exe-1" }), { status: 201 }))
    .mockResolvedValueOnce(new Response(JSON.stringify({ id: "ev-1" }), { status: 201 }));
  expect(await syncOutbox()).toEqual({ sent: 2, rejected: 0, offline: false });
});

it("empties the whole queue when the session ends", async () => {
  await queueExecution("o", "p", body(), [photo()]);
  await queueFeedback("o", "p", {
    received_on: "2026-03-17",
    channel: "hotline",
    category: "fraud",
    description: "Signalement",
    location: "",
    activity_id: null,
    anonymous: false,
    contact: "+243 000 000",
    client_uuid: newId(),
  });
  expect(await countPending()).toBe(3);
  await purgeOutbox();
  expect(await countPending()).toBe(0);
});

it("lists the queue without the content of complaints, and retries a refused entry", async () => {
  await queueFeedback("o", "p", {
    received_on: "2026-03-17",
    channel: "hotline",
    category: "fraud",
    description: "Signalement confidentiel",
    location: "",
    activity_id: null,
    anonymous: true,
    contact: "",
    client_uuid: "fb-1",
  });
  await outbox.feedback.update("fb-1", { error: "Projet archivé" });
  const [item] = await listOutbox();
  expect(item).toMatchObject({ kind: "feedback", id: "fb-1", error: "Projet archivé" });
  expect(JSON.stringify(item)).not.toContain("confidentiel");
  await retry("feedback", "fb-1");
  expect((await listOutbox())[0].error).toBeUndefined();
});

const comment = {
  orgId: "o",
  projectId: "p",
  label: "École fermée",
  payload: {
    kind: "comment" as const,
    target: { task_id: "t1" },
    text: "École fermée",
    mentionIds: [],
  },
};

it("keeps an action when the network drops, and resends it under the same identity", async () => {
  const fetch = vi.spyOn(globalThis, "fetch").mockRejectedValue(new TypeError("Failed to fetch"));
  expect(await sendOrQueue(comment)).toEqual({ sent: false });
  const first = JSON.parse(fetch.mock.calls[0][1]!.body as string);
  expect((await listOutbox())[0]).toMatchObject({ kind: "comment", label: "École fermée" });

  fetch.mockClear();
  fetch.mockResolvedValue(new Response(JSON.stringify({ id: "c1" }), { status: 200 }));
  expect(await syncOutbox()).toEqual({ sent: 1, rejected: 0, offline: false });
  const again = JSON.parse(fetch.mock.calls[0][1]!.body as string);
  expect(again.client_uuid).toBe(first.client_uuid);
  expect(await countPending()).toBe(0);
});

it("shows a refusal at once, but keeps the entry when the server is only busy", async () => {
  const answer = (status: number) =>
    vi
      .spyOn(globalThis, "fetch")
      .mockResolvedValue(new Response(JSON.stringify({ detail: "Refusé" }), { status }));
  answer(422);
  await expect(sendOrQueue(comment)).rejects.toThrow("Refusé");
  expect(await countPending()).toBe(0);
  answer(429);
  expect(await sendOrQueue(comment)).toEqual({ sent: false });
  await syncOutbox();
  expect((await listOutbox())[0].error).toBeUndefined();
});

it("sends an attendance list once its execution has reached the server", async () => {
  const execution = body();
  const attendance = {
    orgId: "o",
    projectId: "p",
    label: "Formation",
    payload: {
      kind: "attendance" as const,
      executionClientUuid: execution.client_uuid,
      items: [{ code: "KW-1", category: "women" as const, with_disability: false }],
      updateCounts: true,
    },
  };
  await queueAction(attendance);
  await queueExecution("o", "p", execution, [photo()]);
  const draft = await executionDraft(execution.client_uuid);
  expect(draft).toMatchObject({ attendance: attendance.payload.items, body: execution });
  expect(draft?.files).toHaveLength(1);

  const fetch = vi
    .spyOn(globalThis, "fetch")
    .mockImplementation(async () => new Response(JSON.stringify({ id: "exe-1" }), { status: 201 }));
  expect(await syncOutbox()).toMatchObject({ sent: 3 });
  expect(fetch.mock.calls.map(([url]) => url).at(-1)).toBe(
    "/api/v1/orgs/o/projects/p/executions/exe-1/attendance",
  );

  await queueAction(attendance);
  await queueExecution("o", "p", execution, []);
  await discard("executions", execution.client_uuid);
  expect(await countPending()).toBe(0);
});

it("sends a recording made offline, then frees the phone", async () => {
  const id = newId();
  await queueRecording("o", "p", "a1", {
    client_uuid: id,
    file: new Blob(["son"], { type: "audio/webm" }),
    filename: "reunion.webm",
    title: "Comité",
    recorded_on: "2026-03-10",
    language: "",
    consent_given: true,
    analyze_after: true,
    duration_seconds: 12,
  });
  expect((await listOutbox())[0]).toMatchObject({ kind: "recordings", label: "Comité" });
  const fetch = vi.spyOn(globalThis, "fetch").mockRejectedValue(new TypeError("Failed to fetch"));
  expect(await syncOutbox()).toMatchObject({ offline: true });
  expect(await countPending()).toBe(1);

  fetch.mockClear();
  fetch.mockResolvedValue(new Response(JSON.stringify({ id: "r1" }), { status: 201 }));
  expect(await syncOutbox()).toEqual({ sent: 1, rejected: 0, offline: false });
  expect(fetch.mock.calls[0][0]).toBe("/api/v1/orgs/o/projects/p/activities/a1/recordings");
  const sent = fetch.mock.calls[0][1]!.body as FormData;
  expect(sent.get("client_uuid")).toBe(id);
  expect((sent.get("file") as File).size).toBe(3);
  expect(await outbox.recordings.count()).toBe(0);
  expect(await outbox.recordingFiles.count()).toBe(0);
});
