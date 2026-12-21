/**
 * Après une mise à jour du site, les morceaux de l'ancienne version (RichEditor-xxxx.js…)
 * n'existent plus : un onglet resté ouvert ne peut plus les charger (« Failed to fetch
 * dynamically imported module »). On recharge alors la page une fois pour prendre la nouvelle
 * version, au lieu d'afficher « Something went wrong ».
 */
const KEY = "trasseo:stale-reload";
// Pas plus d'un rechargement par minute : si le morceau manque vraiment, l'erreur s'affiche.
const WINDOW_MS = 60_000;

export function isStaleChunkError(error: unknown): boolean {
  const message = error instanceof Error ? error.message : String(error ?? "");
  return /dynamically imported module|Importing a module script failed|error loading dynamically imported module|Unable to preload CSS/i.test(
    message,
  );
}

/** Recharge la page si c'est sans doute une ancienne version ; vrai si un rechargement part. */
export function reloadForNewVersion(
  storage: Pick<Storage, "getItem" | "setItem"> = window.sessionStorage,
  reload: () => void = () => window.location.reload(),
  now = Date.now(),
): boolean {
  const last = Number(storage.getItem(KEY) ?? 0);
  if (now - last < WINDOW_MS) return false;
  storage.setItem(KEY, String(now));
  reload();
  return true;
}

export function watchStaleChunks(): void {
  window.addEventListener("vite:preloadError", (event) => {
    if (reloadForNewVersion()) event.preventDefault();
  });
  window.addEventListener("unhandledrejection", (event) => {
    if (isStaleChunkError(event.reason)) reloadForNewVersion();
  });
}
