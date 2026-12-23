import Dexie, { liveQuery, type Table } from "dexie";
import { useEffect, useState } from "react";

import {
  accountabilityApi,
  type AnswerValue,
  ApiError,
  type EvidenceInput,
  type ExecutionInput,
  executionsApi,
  type FeedbackIn,
  type SubmissionInput,
} from "./api";
import type { PhotoDraft } from "./forms";
import { formsApi } from "./formsApi";
import { tokenStore } from "./tokens";

/**
 * File d'envoi hors ligne. Toute saisie terrain y est d'abord enregistrée, puis envoyée dès que
 * le réseau le permet. Chaque élément porte un client_uuid : l'API reconnaît un renvoi et ne
 * crée pas de doublon, même si une réponse s'est perdue en route.
 *
 * Chaque élément appartient à l'utilisateur qui l'a saisi (`userId`) : il n'est envoyé et
 * montré qu'à lui, jamais avec le compte d'une autre personne qui se connecte sur le même
 * téléphone. La file est vidée à la déconnexion (données personnelles des plaintes).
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
  }
}

export const outbox = new OutboxDb();

export const newId = () => crypto.randomUUID();

const owner = () => tokenStore.userId() ?? undefined;

/** Élément saisi par l'utilisateur connecté (ou ancien élément sans propriétaire). */
const isMine = (item: { userId?: string }) => !item.userId || item.userId === owner();

const TABLES = ["executions", "evidence", "feedback", "submissions"] as const;

/** Nombre d'éléments en attente sur l'appareil, tous utilisateurs confondus. */
export async function countPending(): Promise<number> {
  const counts = await Promise.all(TABLES.map((table) => outbox[table].count()));
  return counts.reduce((a, b) => a + b, 0);
}

/** Efface toute la file d'envoi de l'appareil. */
export async function purgeOutbox(): Promise<void> {
  await outbox.transaction("rw", [...TABLES.map((table) => outbox[table])], async () => {
    await Promise.all(TABLES.map((table) => outbox[table].clear()));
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
  const stored = await Promise.all(files.map(toStored));
  await outbox.transaction("rw", outbox.executions, outbox.evidence, async () => {
    await outbox.executions.put({
      client_uuid: body.client_uuid,
      userId,
      orgId,
      projectId,
      body,
      createdAt,
    });
    await outbox.evidence.bulkPut(
      stored.map((item) => ({
        ...item,
        userId,
        orgId,
        projectId,
        execution_client_uuid: body.client_uuid,
        createdAt,
      })),
    );
  });
}

export async function queueEvidence(
  orgId: string,
  projectId: string,
  executionId: string,
  files: FileToSend[],
): Promise<void> {
  const createdAt = Date.now();
  const stored = await Promise.all(files.map(toStored));
  await outbox.evidence.bulkPut(
    stored.map((item) => ({
      ...item,
      userId: owner(),
      orgId,
      projectId,
      execution_id: executionId,
      createdAt,
    })),
  );
}

export async function queueFeedback(orgId: string, projectId: string, body: FeedbackIn) {
  await outbox.feedback.put({
    client_uuid: body.client_uuid,
    userId: owner(),
    orgId,
    projectId,
    body,
    createdAt: Date.now(),
  });
}

export async function queueSubmission(
  orgId: string,
  projectId: string,
  formId: string,
  body: SubmissionInput,
  photos: PhotoDraft[] = [],
) {
  await outbox.submissions.put({
    client_uuid: body.client_uuid,
    userId: owner(),
    orgId,
    projectId,
    formId,
    body,
    photos,
    createdAt: Date.now(),
  });
}

/** Erreur définitive (données refusées) : inutile de réessayer telle quelle. */
const isRejected = (error: unknown) =>
  error instanceof ApiError && error.status >= 400 && error.status < 500 && error.status !== 401;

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

  const byAge = <T extends { createdAt: number }>(items: T[]) =>
    items.sort((a, b) => a.createdAt - b.createdAt);

  for (const item of byAge(await outbox.feedback.toArray())) {
    if (item.error || !isMine(item)) continue;
    const ok = await attempt(
      async () => {
        await accountabilityApi.addFeedback(item.orgId, item.projectId, item.body);
        await outbox.feedback.delete(item.client_uuid);
      },
      (message) => outbox.feedback.update(item.client_uuid, { error: message }),
    );
    if (!ok) return result;
  }

  for (const item of byAge(await outbox.submissions.toArray())) {
    if (item.error || !isMine(item)) continue;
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

  for (const item of byAge(await outbox.executions.toArray())) {
    if (item.error || !isMine(item)) continue;
    const ok = await attempt(
      async () => {
        const created = await executionsApi.create(item.orgId, item.projectId, item.body);
        await outbox.transaction("rw", outbox.executions, outbox.evidence, async () => {
          await outbox.evidence
            .where("execution_client_uuid")
            .equals(item.client_uuid)
            .modify({ execution_id: created.id });
          await outbox.executions.delete(item.client_uuid);
        });
      },
      (message) => outbox.executions.update(item.client_uuid, { error: message }),
    );
    if (!ok) return result;
  }

  for (const item of byAge(await outbox.evidence.toArray())) {
    if (item.error || !item.execution_id || !isMine(item)) continue;
    const executionId = item.execution_id;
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
  return result;
}

/** Envoie tout ce qui attend ; un seul envoi à la fois. */
export function syncOutbox(): Promise<SyncResult> {
  running ??= runSync().finally(() => {
    running = null;
  });
  return running;
}

export async function discard(
  table: "executions" | "evidence" | "feedback" | "submissions",
  clientUuid: string,
) {
  if (table === "feedback" || table === "submissions") {
    await outbox[table].delete(clientUuid);
  } else if (table === "executions") {
    await outbox.transaction("rw", outbox.executions, outbox.evidence, async () => {
      await outbox.evidence.where("execution_client_uuid").equals(clientUuid).delete();
      await outbox.executions.delete(clientUuid);
    });
  } else {
    await outbox.evidence.delete(clientUuid);
  }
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
    const subscription = liveQuery(async () => ({
      executions: (await outbox.executions.where("projectId").equals(projectId).toArray()).filter(
        isMine,
      ),
      evidence: (await outbox.evidence.where("projectId").equals(projectId).toArray()).filter(
        isMine,
      ),
      feedback: (await outbox.feedback.where("projectId").equals(projectId).toArray()).filter(
        isMine,
      ),
      submissions: (await outbox.submissions.where("projectId").equals(projectId).toArray()).filter(
        isMine,
      ),
    })).subscribe({ next: setPending, error: () => undefined });
    return () => subscription.unsubscribe();
  }, [projectId]);
  return pending;
}

export type OutboxKind = (typeof TABLES)[number];

/** Un envoi en attente, tel que l'écran « Envois » de l'application mobile le montre. */
export interface OutboxItem {
  kind: OutboxKind;
  id: string;
  projectId: string;
  /** Titre ou nom de fichier ; jamais le contenu d'une plainte. */
  label: string;
  createdAt: number;
  error?: string;
}

/** Tous les envois en attente de la personne connectée, tous projets confondus. */
export async function listOutbox(): Promise<OutboxItem[]> {
  const row = (
    kind: OutboxKind,
    item: { client_uuid: string; projectId: string; createdAt: number; error?: string },
    label = "",
  ): OutboxItem => ({
    kind,
    id: item.client_uuid,
    projectId: item.projectId,
    label,
    createdAt: item.createdAt,
    error: item.error,
  });
  const [executions, evidence, feedback, submissions] = await Promise.all([
    outbox.executions.toArray(),
    outbox.evidence.toArray(),
    outbox.feedback.toArray(),
    outbox.submissions.toArray(),
  ]);
  return [
    ...executions
      .filter(isMine)
      .map((i) => row("executions", i, i.body.title || i.body.location || i.body.start_date)),
    ...evidence.filter(isMine).map((i) => row("evidence", i, i.filename)),
    ...feedback.filter(isMine).map((i) => row("feedback", i)),
    ...submissions.filter(isMine).map((i) => row("submissions", i)),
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
export async function retry(kind: OutboxKind, id: string): Promise<void> {
  await outbox[kind].update(id, { error: undefined });
}
