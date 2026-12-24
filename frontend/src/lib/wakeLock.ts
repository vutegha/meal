/**
 * Écran gardé allumé pendant un enregistrement audio : un téléphone en veille coupe le micro.
 * Le site utilise le navigateur ; l'application mobile y branche le téléphone (src/agent/main.tsx).
 */
export type WakeLock = () => Promise<() => void>;

const browserLock: WakeLock = async () => {
  const lock = await navigator.wakeLock?.request("screen");
  return () => void lock?.release();
};

let hold = browserLock;

export function setWakeLock(next: WakeLock) {
  hold = next;
}

/** Garde l'écran allumé jusqu'à l'appel de la fonction rendue. */
export function keepAwake(): () => void {
  let released = false;
  let release: (() => void) | undefined;
  void hold()
    .then((free) => {
      if (released) free();
      else release = free;
    })
    .catch(() => undefined);
  return () => {
    released = true;
    release?.();
  };
}
