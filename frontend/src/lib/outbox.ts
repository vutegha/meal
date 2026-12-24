import Dexie, { liveQuery, type Table } from "dexie";
import { useEffect, useState } from "react";

import {
  accountabilityApi,
  type AnswerValue,
  ApiError,
  type AttendanceItem,
  type CommentTarget,
  type EvidenceInput,
  type ExecutionInput,
  executionsApi,
  type FeedbackIn,
  projectsApi,
  type RecordingInput,
  recordingsApi,
  type SubmissionInput,
  type TaskComment,
  tasksApi,
  type TaskStatus,
} from "./api";
import type { PhotoDraft } from "./forms";
import { formsApi } from "./formsApi";
import { tokenStore } from "./tokens";
import { openRow, sealRow } from "./vault";

/**
 * File d'envoi hors ligne. Toute saisie terrain y est d'abord enregistrée, puis envoyée dès que
 * le réseau le permet. Chaque élément porte un client_uuid : l'API reconnaît un renvoi et ne
 * crée pas de doublon, même si une réponse s'est perdue en route.
 *
 * Chaque élément appartient à l'utilisateur qui l'a saisi (`userId`) : il n'est envoyé et
 * montré qu'à lui, jamais avec le compte d'une autre personne qui se connecte sur le même
 * téléphone. La file est vidée à la déconnexion (données personnelles des plaintes).
 *
 * Dans l'application mobile, ce qui a été saisi est chiffré sur le téléphone (lib/vault.ts) :
 * `write` et `read` sont les seuls passages pour le contenu, les autres champs restent lisibles.
 */

export interface PendingExecution {
  client_uuid: string;
  /** Absent sur les éléments mis en file avant cette règle : envoyés par qui se connecte. */
  userId?: string;
  orgId: string;
  projectId: string;
  body: ExecutionInput;
  createdAt: number;
  error?: string;
}

export interface PendingEvidence {
  client_uuid: string;
  /** Absent sur les éléments mis en file avant cette règle : envoyés par qui se connecte. */
  userId?: string;
  orgId: string;
  projectId: string;
  // L'une ou l'autre : l'exécution peut elle-même attendre d'être envoyée.
  execution_client_uuid?: string;
  execution_id?: string;
  // Contenu brut plutôt qu'un Blob : certains navigateurs stockent mal les Blob en IndexedDB.
  data: ArrayBuffer;
  type: string;
  size: number;
  filename: string;
  meta: EvidenceInput;
  createdAt: number;
  error?: string;
}

export interface PendingFeedback {
  client_uuid: string;
  /** Absent sur les éléments mis en file avant cette règle : envoyés par qui se connecte. */
  userId?: string;
  orgId: string;
  projectId: string;
  body: FeedbackIn;
  createdAt: number;
  error?: string;
}

export interface PendingSubmission {
  client_uuid: string;
  /** Absent sur les éléments mis en file avant cette règle : envoyés par qui se connecte. */
  userId?: string;
  orgId: string;
  projectId: string;
  formId: string;
  body: SubmissionInput;
  /** Photos des questions « photo », déposées avant la réponse. */
  photos?: PhotoDraft[];
  createdAt: number;
  error?: string;
}

export interface StoredFile {
  data: ArrayBuffer;
  type: string;
  filename: string;
}

type IndicatorEntry = Parameters<typeof projectsApi.addEntry>[3];

/** Ce que fait une action différée ; `kind` sert aussi de nature d'envoi à l'écran « Envois ». */
export type ActionPayload =
  | { kind: "comment"; target: CommentTarget; text: string; mentionIds: string[] }
  | {
      kind: "task";
      taskId: string;
      result: string;
      files: StoredFile[];
      consent: boolean;
      hours: number | null;
    }
  | { kind: "progress"; activityId: string; status: TaskStatus; hours: number | null }
  | { kind: "value"; indicatorId: string; entry: IndicatorEntry }
  | {
      kind: "attendance";
      executionId?: string;
      /** L'exécution peut elle-même attendre d'être envoyée. */
      executionClientUuid?: string;
      items: AttendanceItem[];
      updateCounts: boolean;
    };
export type ActionKind = ActionPayload["kind"];

/** Commentaire, tâche terminée, avancement, valeur d'indicateur ou liste de présence. */
export interface PendingAction {
  client_uuid: string;
  userId?: string;
  orgId: string;
  projectId: string;
  /** Ce que la personne reconnaît dans la liste : titre de la tâche, nom de l'indicateur… */
  label: string;
  payload: ActionPayload;
  /** Présences d'une exécution qui attend encore elle-même d'être envoyée. */
  execution_client_uuid?: string;
  /** Exécution reçue par le serveur depuis. */
  execution_id?: string;
  createdAt: number;
  error?: string;
}

/** Enregistrement audio d'une activité ; le son est à part, dans `recordingFiles`. */
export interface PendingRecording {
  client_uuid: string;
  userId?: string;
  orgId: string;
  projectId: string;
  activityId: string;
  meta: Omit<RecordingInput, "file" | "client_uuid"> & { type: string };
  createdAt: number;
  error?: string;
}

/** Jusqu'à 90 minutes de son : lu seulement au moment de l'envoi, jamais pour les listes. */
interface RecordingFile {
  client_uuid: string;
  data: ArrayBuffer;
}

/** Remplace, dans les réponses, chaque photo en attente par l'identifiant reçu du serveur. */
function withPhotoIds(value: AnswerValue, ids: Map<string, string>): AnswerValue {
  if (Array.isArray(value) && value.length && typeof value[0] === "object")
    return (value as Record<string, AnswerValue>[]).map((entry) => withPhotoIdsIn(entry, ids));
  if (value && typeof value === "object" && "photo_client_uuid" in value)
    return { photo_id: ids.get(value.photo_client_uuid) ?? value.photo_client_uuid };
  return value;
}

function withPhotoIdsIn(
  answers: Record<string, AnswerValue>,
  ids: Map<string, string>,
): Record<string, AnswerValue> {
  return Object.fromEntries(
    Object.entries(answers).map(([key, value]) => [key, withPhotoIds(value, ids)]),
  );
}

class OutboxDb extends Dexie {
  executions!: Table<PendingExecution, string>;
  evidence!: Table<PendingEvidence, string>;
  feedback!: Table<PendingFeedback, string>;
  submissions!: Table<PendingSubmission, string>;
  actions!: Table<PendingAction, string>;
  recordings!: Table<PendingRecording, string>;
  recordingFiles!: Table<RecordingFile, string>;

  constructor() {
    super("wemeal-outbox");
    this.version(1).stores({
      executions: "client_uuid, projectId",
      evidence: "client_uuid, projectId, execution_client_uuid, execution_id",
    });
    // Plaintes et retours recueillis sans réseau (réunion communautaire, visite de terrain).
    this.version(2).stores({ feedback: "client_uuid, projectId" });
    // Réponses aux formulaires de collecte (enquêtes, suivi post-distribution).
    this.version(3).stores({ submissions: "client_uuid, projectId, formId" });
    // Chaque saisie est liée à la personne qui l'a faite.
    this.version(4).stores({
      executions: "client_uuid, projectId, userId",
      evidence: "client_uuid, projectId, execution_client_uuid, execution_id, userId",
      feedback: "client_uuid, projectId, userId",
      submissions: "client_uuid, projectId, formId, userId",
    });
    // Tâches, commentaires, avancement, valeurs et présences saisis sans réseau.
    this.version(5).stores({ actions: "client_uuid, projectId, userId" });
    // Enregistrements audio des activités.
    this.version(6).stores({
      recordings: "client_uuid, projectId, userId",
      recordingFiles: "client_uuid",
    });
  }
}

export const outbox = new OutboxDb();

interface Rows {
  executions: PendingExecution;
  evidence: PendingEvidence;
  feedback: PendingFeedback;
  submissions: PendingSubmission;
  actions: PendingAction;
  recordings: PendingRecording;
}

/** Ce qui a été saisi : chiffré sur le téléphone. */
const CONTENT: { [T in keyof Rows]: (keyof Rows[T])[] } = {
  executions: ["body"],
  evidence: ["data", "filename", "meta"],
  feedback: ["body"],
  submissions: ["body", "photos"],
  actions: ["label", "payload"],
  recordings: ["meta"],
};

const write = <T extends keyof Rows>(table: T, row: Rows[T]) => sealRow(row, CONTENT[table]);

/** Une saisie en attente, déchiffrée. */
export async function readEntry<T extends keyof Rows>(
  table: T,
  id: string,
): Promise<Rows[T] | undefined> {
  const row = await (outbox[table] as unknown as Table<Rows[T], string>).get(id);
  return row && openRow(row);
}

const openMine = <R extends { userId?: string }>(rows: R[]): Promise<R[]> =>
  Promise.all(rows.filter(isMine).map(openRow));

export const newId = () => crypto.randomUUID();

const owner = () => tokenStore.userId() ?? undefined;

/** Élément saisi par l'utilisateur connecté (ou ancien élément sans propriétaire). */
const isMine = (item: { userId?: string }) => !item.userId || item.userId === owner();

const TABLES = [
  "executions",
  "evidence",
  "feedback",
  "submissions",
  "actions",
  "recordings",
] as const;

/** Nombre d'éléments en attente sur l'appareil, tous utilisateurs confondus. */
export async function countPending(): Promise<number> {
  const counts = await Promise.all(TABLES.map((table) => outbox[table].count()));
  return counts.reduce((a, b) => a + b, 0);
}

/** Efface toute la file d'envoi de l'appareil. */
export async function purgeOutbox(): Promise<void> {
  const tables = [...TABLES.map((table) => outbox[table]), outbox.recordingFiles];
  await outbox.transaction("rw", tables, async () => {
    await Promise.all(tables.map((table) => table.clear()));
  });
}

export interface FileToSend {
  file: Blob;
  filename: string;
  meta: EvidenceInput;
}

async function toStored(item: FileToSend) {
  return {
    client_uuid: item.meta.client_uuid,
    data: await readAsArrayBuffer(item.file),
    type: item.file.type,
    size: item.file.size,
    filename: item.filename,
    meta: item.meta,
  };
}

function readAsArrayBuffer(blob: Blob): Promise<ArrayBuffer> {
  if (typeof blob.arrayBuffer === "function") return blob.arrayBuffer();
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result as ArrayBuffer);
    reader.onerror = () => reject(reader.error);
    reader.readAsArrayBuffer(blob);
  });
}

export async function queueExecution(
  orgId: string,
  projectId: string,
  body: ExecutionInput,
  files: FileToSend[],
): Promise<void> {
  const createdAt = Date.now();
  const userId = owner();
  // Chiffré avant la transaction, qui se fermerait en attendant.
  const [execution, stored] = await Promise.all([
    write("executions", {
      client_uuid: body.client_uuid,
      userId,
      orgId,
      projectId,
      body,
      createdAt,
    }),
    Promise.all(
      files.map(async (file) =>
        write("evidence", {
          ...(await toStored(file)),
          userId,
          orgId,
          projectId,
          execution_client_uuid: body.client_uuid,
          createdAt,
        }),
      ),
    ),
  ]);
  await outbox.transaction("rw", outbox.executions, outbox.evidence, async () => {
    // Exécution corrigée : ses pièces sont celles du formulaire, pas celles d'avant.
    await outbox.evidence.where("execution_client_uuid").equals(body.client_uuid).delete();
    await outbox.executions.put(execution);
    await outbox.evidence.bulkPut(stored);
  });
}

export async function queueEvidence(
  orgId: string,
  projectId: string,
  executionId: string,
  files: FileToSend[],
): Promise<void> {
  const createdAt = Date.now();
  const userId = owner();
  await outbox.evidence.bulkPut(
    await Promise.all(
      files.map(async (file) =>
        write("evidence", {
          ...(await toStored(file)),
          userId,
          orgId,
          projectId,
          execution_id: executionId,
          createdAt,
        }),
      ),
    ),
  );
}

export async function queueFeedback(orgId: string, projectId: string, body: FeedbackIn) {
  await outbox.feedback.put(
    await write("feedback", {
      client_uuid: body.client_uuid,
      userId: owner(),
      orgId,
      projectId,
      body,
      createdAt: Date.now(),
    }),
  );
}

export async function queueSubmission(
  orgId: string,
  projectId: string,
  formId: string,
  body: SubmissionInput,
  photos: PhotoDraft[] = [],
) {
  await outbox.submissions.put(
    await write("submissions", {
      client_uuid: body.client_uuid,
      userId: owner(),
      orgId,
      projectId,
      formId,
      body,
      photos,
      createdAt: Date.now(),
    }),
  );
}

export async function queueRecording(
  orgId: string,
  projectId: string,
  activityId: string,
  { file, client_uuid, ...input }: RecordingInput,
): Promise<void> {
  const [recording, sound] = await Promise.all([
    write("recordings", {
      client_uuid,
      userId: owner(),
      orgId,
      projectId,
      activityId,
      meta: { ...input, type: file.type },
      createdAt: Date.now(),
    }),
    sealRow<RecordingFile>({ client_uuid, data: await readAsArrayBuffer(file) }, ["data"]),
  ]);
  await outbox.transaction("rw", outbox.recordings, outbox.recordingFiles, async () => {
    await outbox.recordings.put(recording);
    await outbox.recordingFiles.put(sound);
  });
}

const dropRecording = (id: string) =>
  outbox.transaction("rw", outbox.recordings, outbox.recordingFiles, async () => {
    await outbox.recordings.delete(id);
    await outbox.recordingFiles.delete(id);
  });

// Refus passagers : session à renouveler, délai dépassé, trop d'envois à la fois.
const TEMPORARY = [401, 408, 425, 429];

/** Erreur définitive (données refusées) : inutile de réessayer telle quelle. */
const isRejected = (error: unknown) =>
  error instanceof ApiError &&
  error.status >= 400 &&
  error.status < 500 &&
  !TEMPORARY.includes(error.status);

function perform(
  { orgId, projectId, client_uuid }: Pick<PendingAction, "orgId" | "projectId" | "client_uuid">,
  payload: ActionPayload,
): Promise<unknown> {
  switch (payload.kind) {
    case "comment":
      return tasksApi.comment(
        orgId,
        projectId,
        payload.target,
        payload.text,
        payload.mentionIds,
        client_uuid,
      );
    case "task":
      return tasksApi.complete(
        orgId,
        projectId,
        payload.taskId,
        payload.result,
        payload.files.map((f) => new File([f.data], f.filename, { type: f.type })),
        payload.consent,
        payload.hours,
        client_uuid,
      );
    case "progress":
      return projectsApi.updateProgress(
        orgId,
        projectId,
        payload.activityId,
        payload.status,
        payload.hours,
      );
    case "value":
      return projectsApi.addEntry(orgId, projectId, payload.indicatorId, {
        ...payload.entry,
        client_uuid,
      });
    case "attendance":
      return executionsApi.setAttendance(
        orgId,
        projectId,
        payload.executionId!,
        payload.items,
        payload.updateCounts,
      );
  }
}

/** Au-delà, l'action est gardée sur l'appareil : l'écran ne reste pas bloqué par le réseau. */
const ACTION_TIMEOUT_MS = 20_000;

export interface ActionInput {
  /** Repris d'une action refusée que l'on corrige ; sinon une nouvelle action. */
  client_uuid?: string;
  orgId: string;
  projectId: string;
  label: string;
  payload: ActionPayload;
}

export async function toStoredFiles(files: File[]): Promise<StoredFile[]> {
  return Promise.all(
    files.map(async (file) => ({
      data: await readAsArrayBuffer(file),
      type: file.type,
      filename: file.name,
    })),
  );
}

/** Garde une action sur l'appareil ; elle partira avec la file. */
export async function queueAction(input: ActionInput): Promise<void> {
  const { payload } = input;
  await outbox.actions.put(
    await write("actions", {
      ...input,
      ...(payload.kind === "attendance" && {
        execution_client_uuid: payload.executionClientUuid,
        execution_id: payload.executionId,
      }),
      client_uuid: input.client_uuid ?? newId(),
      userId: owner(),
      createdAt: Date.now(),
    }),
  );
}

/**
 * Envoie une action tout de suite si le réseau répond, sinon la garde sur l'appareil. Un refus
 * du serveur remonte à l'écran, qui peut le faire corriger aussitôt.
 */
export async function sendOrQueue(
  input: ActionInput,
): Promise<{ sent: true; data: unknown } | { sent: false }> {
  const action = { ...input, client_uuid: input.client_uuid ?? newId() };
  if (navigator.onLine) {
    let timer: ReturnType<typeof setTimeout> | undefined;
    const late = new Promise<never>((_, reject) => {
      timer = setTimeout(() => reject(new Error("timeout")), ACTION_TIMEOUT_MS);
    });
    try {
      const data = await Promise.race([perform(action, action.payload), late]);
      await outbox.actions.delete(action.client_uuid);
      return { sent: true, data };
    } catch (error) {
      if (isRejected(error)) throw error;
    } finally {
      clearTimeout(timer);
    }
  }
  await queueAction(action);
  return { sent: false };
}

export const sentComment = (result: { sent: boolean; data?: unknown }) =>
  result.sent ? (result.data as TaskComment) : null;

export interface SyncResult {
  sent: number;
  rejected: number;
  offline: boolean;
}

let running: Promise<SyncResult> | null = null;

async function runSync(): Promise<SyncResult> {
  const result: SyncResult = { sent: 0, rejected: 0, offline: false };
  const attempt = async (
    send: () => Promise<void>,
    markError: (message: string) => Promise<unknown>,
  ) => {
    try {
      await send();
      result.sent += 1;
      return true;
    } catch (error) {
      if (isRejected(error)) {
        result.rejected += 1;
        await markError((error as ApiError).message);
        return true;
      }
      // Réseau coupé, serveur injoignable ou session expirée : on réessaiera plus tard.
      result.offline = true;
      return false;
    }
  };

  // Triés avant d'être déchiffrés : un seul contenu (photo, vidéo) en mémoire à la fois.
  const byAge = <T extends { createdAt: number }>(items: T[]) =>
    items.sort((a, b) => a.createdAt - b.createdAt);

  for (const row of byAge(await outbox.feedback.toArray())) {
    if (row.error || !isMine(row)) continue;
    const item = await openRow(row);
    const ok = await attempt(
      async () => {
        await accountabilityApi.addFeedback(item.orgId, item.projectId, item.body);
        await outbox.feedback.delete(item.client_uuid);
      },
      (message) => outbox.feedback.update(item.client_uuid, { error: message }),
    );
    if (!ok) return result;
  }

  for (const row of byAge(await outbox.submissions.toArray())) {
    if (row.error || !isMine(row)) continue;
    const item = await openRow(row);
    const ok = await attempt(
      async () => {
        const ids = new Map<string, string>();
        for (const photo of item.photos ?? []) {
          const sent = await formsApi.uploadPhoto(item.orgId, item.projectId, item.formId, photo);
          ids.set(photo.client_uuid, sent.id);
        }
        const body = ids.size
          ? { ...item.body, answers: withPhotoIdsIn(item.body.answers, ids) }
          : item.body;
        await formsApi.submit(item.orgId, item.projectId, item.formId, body);
        await outbox.submissions.delete(item.client_uuid);
      },
      (message) => outbox.submissions.update(item.client_uuid, { error: message }),
    );
    if (!ok) return result;
  }

  for (const row of byAge(await outbox.executions.toArray())) {
    if (row.error || !isMine(row)) continue;
    const item = await openRow(row);
    const ok = await attempt(
      async () => {
        const created = await executionsApi.create(item.orgId, item.projectId, item.body);
        await outbox.transaction(
          "rw",
          [outbox.executions, outbox.evidence, outbox.actions],
          async () => {
            await outbox.evidence
              .where("execution_client_uuid")
              .equals(item.client_uuid)
              .modify({ execution_id: created.id });
            await outbox.actions
              .filter((action) => action.execution_client_uuid === item.client_uuid)
              .modify({ execution_id: created.id });
            await outbox.executions.delete(item.client_uuid);
          },
        );
      },
      (message) => outbox.executions.update(item.client_uuid, { error: message }),
    );
    if (!ok) return result;
  }

  for (const row of byAge(await outbox.evidence.toArray())) {
    if (row.error || !row.execution_id || !isMine(row)) continue;
    const item = await openRow(row);
    const executionId = row.execution_id;
    const ok = await attempt(
      async () => {
        await executionsApi.upload(
          item.orgId,
          item.projectId,
          executionId,
          new Blob([item.data], { type: item.type }),
          item.filename,
          item.meta,
        );
        await outbox.evidence.delete(item.client_uuid);
      },
      (message) => outbox.evidence.update(item.client_uuid, { error: message }),
    );
    if (!ok) return result;
  }

  for (const row of byAge(await outbox.actions.toArray())) {
    // Présences d'une exécution pas encore reçue par le serveur : au prochain passage.
    if (row.error || !isMine(row) || (row.execution_client_uuid && !row.execution_id)) continue;
    const item = await openRow(row);
    const ok = await attempt(
      async () => {
        const { payload } = item;
        await perform(
          item,
          payload.kind === "attendance" && item.execution_id
            ? { ...payload, executionId: item.execution_id }
            : payload,
        );
        await outbox.actions.delete(item.client_uuid);
      },
      (message) => outbox.actions.update(item.client_uuid, { error: message }),
    );
    if (!ok) return result;
  }

  // En dernier : les plus lourds ne retardent pas le reste.
  for (const row of byAge(await outbox.recordings.toArray())) {
    if (row.error || !isMine(row)) continue;
    const { client_uuid, orgId, projectId, activityId, meta } = await openRow(row);
    const ok = await attempt(
      async () => {
        const stored = await outbox.recordingFiles.get(client_uuid);
        // Retiré de la file entre-temps.
        if (!stored) return dropRecording(client_uuid);
        const { data } = await openRow(stored);
        const { type, ...input } = meta;
        const file = new Blob([data], { type });
        await recordingsApi.add(orgId, projectId, activityId, { ...input, file, client_uuid });
        await dropRecording(client_uuid);
      },
      (message) => outbox.recordings.update(client_uuid, { error: message }),
    );
    if (!ok) return result;
  }
  return result;
}

/** Envoie tout ce qui attend ; un seul envoi à la fois. */
export function syncOutbox(): Promise<SyncResult> {
  running ??= runSync().finally(() => {
    running = null;
  });
  return running;
}

export type OutboxTable = (typeof TABLES)[number];

export async function discard(table: OutboxTable, clientUuid: string) {
  if (table === "recordings") {
    await dropRecording(clientUuid);
    return;
  }
  if (table !== "executions") {
    await outbox[table].delete(clientUuid);
    return;
  }
  // Une exécution part avec ses pièces et sa liste de présence.
  await outbox.transaction("rw", [outbox.executions, outbox.evidence, outbox.actions], async () => {
    await outbox.evidence.where("execution_client_uuid").equals(clientUuid).delete();
    await outbox.actions.filter((action) => action.execution_client_uuid === clientUuid).delete();
    await outbox.executions.delete(clientUuid);
  });
}

export interface Pending {
  executions: PendingExecution[];
  evidence: PendingEvidence[];
  feedback: PendingFeedback[];
  submissions: PendingSubmission[];
}

/** Éléments en attente pour un projet, mis à jour en direct. */
export function usePending(projectId: string): Pending {
  const [pending, setPending] = useState<Pending>({
    executions: [],
    evidence: [],
    feedback: [],
    submissions: [],
  });
  useEffect(() => {
    const subscription = liveQuery(async () => {
      // Tout est lu d'abord : après un déchiffrement, Dexie ne suivrait plus les lectures.
      const [executions, evidence, feedback, submissions] = await Promise.all([
        outbox.executions.where("projectId").equals(projectId).toArray(),
        outbox.evidence.where("projectId").equals(projectId).toArray(),
        outbox.feedback.where("projectId").equals(projectId).toArray(),
        outbox.submissions.where("projectId").equals(projectId).toArray(),
      ]);
      return {
        executions: await openMine(executions),
        evidence: await openMine(evidence),
        feedback: await openMine(feedback),
        submissions: await openMine(submissions),
      };
    }).subscribe({ next: setPending, error: () => undefined });
    return () => subscription.unsubscribe();
  }, [projectId]);
  return pending;
}

/** Nature d'un envoi, telle qu'on la nomme à l'écran. */
export type OutboxKind = Exclude<OutboxTable, "actions"> | ActionKind;

/** Un envoi en attente, tel que l'écran « Envois » de l'application mobile le montre. */
export interface OutboxItem {
  kind: OutboxKind;
  table: OutboxTable;
  id: string;
  orgId: string;
  projectId: string;
  /** Titre ou nom de fichier ; jamais le contenu d'une plainte. */
  label: string;
  createdAt: number;
  error?: string;
}

/** Tous les envois en attente de la personne connectée, tous projets confondus. */
export async function listOutbox(): Promise<OutboxItem[]> {
  const row = (
    table: OutboxTable,
    item: {
      client_uuid: string;
      orgId: string;
      projectId: string;
      createdAt: number;
      error?: string;
    },
    label = "",
    kind = table as OutboxKind,
  ): OutboxItem => ({
    kind,
    table,
    id: item.client_uuid,
    orgId: item.orgId,
    projectId: item.projectId,
    label,
    createdAt: item.createdAt,
    error: item.error,
  });
  const [executionRows, evidenceRows, feedback, submissions, actionRows, recordingRows] =
    await Promise.all([
      outbox.executions.toArray(),
      outbox.evidence.toArray(),
      outbox.feedback.toArray(),
      outbox.submissions.toArray(),
      outbox.actions.toArray(),
      outbox.recordings.toArray(),
    ]);
  const executions = await openMine(executionRows);
  const evidence = await openMine(evidenceRows);
  const actions = await openMine(actionRows);
  const recordings = await openMine(recordingRows);
  return [
    ...executions.map((i) =>
      row("executions", i, i.body.title || i.body.location || i.body.start_date),
    ),
    ...evidence.map((i) => row("evidence", i, i.filename)),
    ...feedback.filter(isMine).map((i) => row("feedback", i)),
    ...submissions.filter(isMine).map((i) => row("submissions", i)),
    ...actions.map((i) => row("actions", i, i.label, i.payload.kind)),
    ...recordings.map((i) => row("recordings", i, i.meta.title || i.meta.filename)),
  ].sort((a, b) => a.createdAt - b.createdAt);
}

/** Envois en attente, mis à jour en direct ; `null` pendant la première lecture. */
export function useOutbox(): OutboxItem[] | null {
  const [items, setItems] = useState<OutboxItem[] | null>(null);
  useEffect(() => {
    const subscription = liveQuery(listOutbox).subscribe({
      next: setItems,
      error: () => setItems([]),
    });
    return () => subscription.unsubscribe();
  }, []);
  return items;
}

/** Remet en file un envoi refusé (droit rétabli, projet désarchivé…). */
export async function retry(table: OutboxTable, id: string): Promise<void> {
  await outbox[table].update(id, { error: undefined });
}

/** Actions en attente de la personne (tâches, commentaires, valeurs…), en direct. */
export function usePendingActions(projectId?: string): PendingAction[] {
  const [actions, setActions] = useState<PendingAction[]>([]);
  useEffect(() => {
    const subscription = liveQuery(async () =>
      (
        await openMine(
          (await outbox.actions.toArray()).filter((a) => !projectId || a.projectId === projectId),
        )
      ).sort((a, b) => a.createdAt - b.createdAt),
    ).subscribe({ next: setActions, error: () => undefined });
    return () => subscription.unsubscribe();
  }, [projectId]);
  return actions;
}

/** Enregistrements d'une activité qui attendent le réseau, ou refusés, en direct. */
export function usePendingRecordings(activityId: string): PendingRecording[] {
  const [recordings, setRecordings] = useState<PendingRecording[]>([]);
  useEffect(() => {
    const subscription = liveQuery(async () =>
      openMine((await outbox.recordings.toArray()).filter((r) => r.activityId === activityId)),
    ).subscribe({ next: setRecordings, error: () => undefined });
    return () => subscription.unsubscribe();
  }, [activityId]);
  return recordings;
}

/** Exécution refusée, avec ses pièces et sa liste de présence, prête à être corrigée. */
export interface PendingExecutionDraft {
  body: ExecutionInput;
  files: FileToSend[];
  attendance: AttendanceItem[];
  attendanceUuid?: string;
}

export async function executionDraft(clientUuid: string): Promise<PendingExecutionDraft | null> {
  const item = await readEntry("executions", clientUuid);
  if (!item) return null;
  const files = await openMine(
    await outbox.evidence.where("execution_client_uuid").equals(clientUuid).toArray(),
  );
  const [attendance] = await openMine(
    await outbox.actions.filter((a) => a.execution_client_uuid === clientUuid).toArray(),
  );
  return {
    body: item.body,
    files: files.map((f) => ({
      file: new Blob([f.data], { type: f.type }),
      filename: f.filename,
      meta: f.meta,
    })),
    attendance: attendance?.payload.kind === "attendance" ? attendance.payload.items : [],
    attendanceUuid: attendance?.client_uuid,
  };
}
