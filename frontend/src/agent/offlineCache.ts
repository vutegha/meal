import Dexie, { type Table } from "dexie";

import { tokenStore } from "@/lib/tokens";
import type { Transport } from "@/lib/transport";
import { openRow, sealRow } from "@/lib/vault";

import { renewKey } from "./secure";

/**
 * Hors connexion de l'application mobile : chaque lecture réussie de l'API est gardée sur le
 * téléphone et resservie quand le réseau manque. Même règle que le service worker du site
 * (vite.config.ts) ; un changement ici est à reporter là-bas, et inversement. Le contenu des
 * réponses est chiffré sur le téléphone (lib/vault.ts).
 */

interface CachedResponse {
  key: string;
  userId: string;
  body: string;
  contentType: string;
  at: number;
}

/** Projet téléchargé avant une sortie : ce qui est prêt, et depuis quand. */
export interface PreparedProject {
  key: string;
  userId: string;
  projectId: string;
  at: number;
  activities: number;
  forms: number;
  tasks: number;
  indicators: number;
}

class CacheDb extends Dexie {
  responses!: Table<CachedResponse, string>;
  prepared!: Table<PreparedProject, string>;

  constructor() {
    super("trasseo-agent-cache");
    this.version(1).stores({ responses: "key, userId, at" });
    this.version(2).stores({ prepared: "key, userId" });
  }
}

export const cacheDb = new CacheDb();

/** Une réponse gardée sert au plus 30 jours : la durée d'une longue mission sans réseau. */
export const MAX_AGE_MS = 30 * 24 * 3600 * 1000;
/** Réseau trop lent : au-delà, la copie du téléphone s'affiche. */
const TIMEOUT_MS = 6000;

// Jamais gardés sur le téléphone, qui peut être perdu ou partagé : exports, preuves (photos,
// audios), plaintes et contacts, recherches de personnes, SMS.
const NEVER = ["/export", "/evidence/", "/recordings/", "/feedback", "/personal-data", "/sms"];

export function cacheable(method: string, url: string): boolean {
  const { pathname } = new URL(url);
  return (
    method === "GET" &&
    pathname.startsWith("/api/v1/orgs/") &&
    !NEVER.some((part) => pathname.includes(part))
  );
}

/** Une réponse appartient à la personne connectée : jamais resservie à un autre compte. */
const keyOf = (userId: string, language: string | null, url: string) =>
  [userId, language ?? "", url].join("|");

async function store(key: string, userId: string, response: Response) {
  const contentType = response.headers.get("Content-Type") ?? "";
  if (!response.ok || !contentType.includes("application/json")) return;
  const body = await response.text();
  await cacheDb.responses.put(
    await sealRow({ key, userId, body, contentType, at: Date.now() }, ["body"]),
  );
}

async function saved(key: string): Promise<Response | null> {
  const entry = await cacheDb.responses.get(key).catch(() => undefined);
  if (!entry || Date.now() - entry.at > MAX_AGE_MS) return null;
  // Clé remplacée depuis (déconnexion pendant l'écriture) : comme si rien n'était gardé.
  const opened = await openRow(entry).catch(() => null);
  return opened && new Response(opened.body, { headers: { "Content-Type": opened.contentType } });
}

const wait = (ms: number) => new Promise<null>((resolve) => setTimeout(() => resolve(null), ms));

let downloads = 0;

/**
 * Téléchargement avant une sortie : pendant ce temps, seule une réponse du serveur compte, et
 * elle est écrite sur le téléphone avant d'être rendue. « Prêt » veut donc dire à jour.
 */
export async function downloading<T>(work: () => Promise<T>): Promise<T> {
  downloads += 1;
  try {
    return await work();
  } finally {
    downloads -= 1;
  }
}

const cachedFetch: typeof fetch = async (input, init) => {
  const request = new Request(input, init);
  // Le serveur ouvre une session plus longue à l'application, que le téléphone verrouille.
  request.headers.set("X-Trasseo-App", "1");
  const userId = tokenStore.userId();
  if (!userId || !cacheable(request.method, request.url)) return fetch(request);
  const key = keyOf(userId, request.headers.get("Accept-Language"), request.url);
  if (downloads > 0) {
    const response = await fetch(request);
    await store(key, userId, response.clone());
    return response;
  }
  const live = fetch(request).then((response) => {
    // Écriture à part : un stockage plein ne doit pas empêcher d'afficher la réponse.
    void store(key, userId, response.clone()).catch(() => undefined);
    return response;
  });
  // Réponse du serveur si elle arrive à temps, sinon la copie, sinon on attend le serveur.
  const first = await Promise.race([live.catch(() => null), wait(TIMEOUT_MS)]);
  if (first) return first;
  const copy = await saved(key);
  if (copy) {
    live.catch(() => undefined);
    return copy;
  }
  return live;
};

export const offlineTransport: Transport = {
  fetch: cachedFetch,
  clear: async () => {
    await Promise.all([cacheDb.responses.clear(), cacheDb.prepared.clear()]);
  },
  forget: renewKey,
};

/** Au démarrage : efface les réponses trop anciennes. */
export async function pruneCache(): Promise<void> {
  await cacheDb.responses
    .where("at")
    .below(Date.now() - MAX_AGE_MS)
    .delete();
  await cacheDb.prepared.filter((p) => p.at < Date.now() - MAX_AGE_MS).delete();
}
