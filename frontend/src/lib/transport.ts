/**
 * Passage obligé des appels à l'API. Sur le site, c'est `fetch`, et le service worker garde les
 * réponses pour le hors-ligne. L'application mobile n'a pas de service worker (iPhone) : elle
 * branche ici son propre cache (src/agent/offlineCache.ts).
 */
export interface Transport {
  fetch: typeof fetch;
  /** Efface les réponses gardées sur l'appareil (déconnexion, changement de compte). */
  clear?: () => Promise<void>;
  /** Session fermée et appareil vidé : la clé qui chiffrait ses données est remplacée. */
  forget?: () => Promise<void>;
}

let transport: Transport | null = null;

export function setTransport(next: Transport | null) {
  transport = next;
}

export const apiFetch: typeof fetch = (input, init) =>
  // Appel sans second argument quand il est absent : la requête porte déjà tout.
  init === undefined
    ? (transport?.fetch ?? fetch)(input)
    : (transport?.fetch ?? fetch)(input, init);

export async function forgetTransportKey(): Promise<void> {
  await transport?.forget?.();
}

export async function clearTransportCache(): Promise<void> {
  await transport?.clear?.();
}
