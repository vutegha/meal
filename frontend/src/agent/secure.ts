import { KeychainAccess, SecureStorage } from "@aparajita/capacitor-secure-storage";
import Dexie from "dexie";

import { type Tokens, tokenStore } from "@/lib/tokens";
import { setVault, vaultFrom } from "@/lib/vault";

/**
 * Coffre du téléphone (Keystore d'Android, trousseau de l'iPhone) : la session et la clé qui
 * chiffre les données de l'application. Ouvert avant le premier écran.
 */

const KEY = "cle";
const SESSION = "session";
const DATABASES = ["wemeal-outbox", "trasseo-agent-cache"];

const toText = (bytes: Uint8Array) => btoa(String.fromCharCode(...bytes));
const toBytes = (text: string) => Uint8Array.from(atob(text), (c) => c.charCodeAt(0));

/** Nouvelle clé : ce que l'ancienne chiffrait devient illisible, même récupéré sur le disque. */
export async function renewKey(): Promise<void> {
  const raw = crypto.getRandomValues(new Uint8Array(32));
  await SecureStorage.setItem(KEY, toText(raw));
  setVault(await vaultFrom(raw));
}

// Écritures l'une après l'autre : la dernière session renouvelée est celle qui reste.
let writing: Promise<unknown> = Promise.resolve();

function saveSession(tokens: Tokens | null) {
  writing = writing
    .then(() =>
      tokens
        ? SecureStorage.setItem(SESSION, JSON.stringify(tokens))
        : SecureStorage.removeItem(SESSION),
    )
    .catch(() => undefined);
}

/**
 * Lève une erreur si le téléphone refuse l'accès à son coffre : on réessaiera, sans rien effacer.
 * Les données ne sont effacées que si leur clé n'existe plus.
 */
export async function openVault(): Promise<void> {
  await SecureStorage.setDefaultKeychainAccess(KeychainAccess.afterFirstUnlockThisDeviceOnly);
  const known = await Promise.all(DATABASES.map((name) => Dexie.exists(name)));
  // Le trousseau de l'iPhone survit à la désinstallation : une application réinstallée repart
  // sans la session d'avant.
  if (!known.includes(true)) await SecureStorage.clear();
  const saved = await SecureStorage.getItem(KEY);
  if (saved) {
    setVault(await vaultFrom(toBytes(saved)));
  } else {
    await Promise.all(DATABASES.map((name) => Dexie.delete(name)));
    await renewKey();
  }
  const session = await SecureStorage.getItem(SESSION);
  tokenStore.keepIn(session ? (JSON.parse(session) as Tokens) : null, saveSession);
}
