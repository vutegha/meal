import {
  BiometricAuth,
  BiometryError,
  BiometryErrorType,
} from "@aparajita/capacitor-biometric-auth";
import { App } from "@capacitor/app";
import { Capacitor } from "@capacitor/core";

import { tokenStore } from "@/lib/tokens";

/** Application quittée plus longtemps : le déverrouillage est redemandé. Une photo ou un appel
 * n'obligent pas à recommencer. */
export const LOCK_AFTER_MS = 2 * 60_000;

/** Le téléphone a un code, une empreinte ou un visage. Sans cela, rien à demander. */
export async function deviceIsSecure(): Promise<boolean> {
  if (!Capacitor.isNativePlatform()) return false;
  return (await BiometricAuth.checkBiometry()).deviceIsSecure;
}

/** Demande l'empreinte, le visage ou, à défaut, le code du téléphone. */
export async function unlock(texts: { title: string; reason: string }): Promise<boolean> {
  try {
    await BiometricAuth.authenticate({
      reason: texts.reason,
      androidTitle: texts.title,
      androidSubtitle: texts.reason,
      allowDeviceCredential: true,
    });
    return true;
  } catch (error) {
    // Verrouillage retiré du téléphone pendant que l'application était ouverte : on n'enferme
    // pas l'agent dehors avec ses saisies. « Moi » lui conseille d'en remettre un.
    return (
      error instanceof BiometryError &&
      (error.code === BiometryErrorType.passcodeNotSet ||
        error.code === BiometryErrorType.noDeviceCredential) &&
      !(await deviceIsSecure().catch(() => true))
    );
  }
}

/** Prévient quand l'application revient après une longue absence. */
export function onLongAbsence(callback: () => void): () => void {
  if (!Capacitor.isNativePlatform()) return () => undefined;
  let left: number | null = null;
  const handle = App.addListener("appStateChange", ({ isActive }) => {
    if (!isActive) left ??= Date.now();
    else {
      if (left !== null && Date.now() - left > LOCK_AFTER_MS && tokenStore.get()) callback();
      left = null;
    }
  });
  return () => void handle.then((h) => h.remove());
}
