import { SecureStorage } from "@aparajita/capacitor-secure-storage";
import { App } from "@capacitor/app";
import { Browser } from "@capacitor/browser";
import { Capacitor } from "@capacitor/core";

import { api, BASE } from "@/lib/api";
import { setDirectoryOpener } from "@/lib/directory";
import type { Tokens } from "@/lib/tokens";

/**
 * Connexion par l'annuaire de l'organisation. Le navigateur du téléphone s'ouvre, puis revient par
 * trasseo://login avec un ticket. Une autre application pourrait capter cette adresse : le
 * ticket ne s'échange donc qu'avec un secret resté sur ce téléphone.
 */

const VERIFIER = "annuaire";
export const RETURN = "trasseo://login";

const base64Url = (bytes: Uint8Array) =>
  btoa(String.fromCharCode(...bytes))
    .replace(/\+/g, "-")
    .replace(/\//g, "_")
    .replace(/=+$/, "");

export async function challengeOf(verifier: string): Promise<string> {
  const hash = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(verifier));
  return base64Url(new Uint8Array(hash));
}

/** Ce que dit l'adresse de retour ; null : elle ne vient pas de la connexion. */
export function parseReturn(url: string): { ticket?: string; error?: string } | null {
  if (!url.startsWith(RETURN)) return null;
  const ticket = /#sso=([^&]+)/.exec(url)?.[1];
  if (ticket) return { ticket: decodeURIComponent(ticket) };
  return { error: /[?&]sso_error=(\w+)/.exec(url)?.[1] ?? "failed" };
}

export function listenToDirectory(
  enter: (tokens: Tokens) => Promise<void>,
  fail: (reason: string) => void,
) {
  if (!Capacitor.isNativePlatform()) return;
  setDirectoryOpener(async (path) => {
    const verifier = base64Url(crypto.getRandomValues(new Uint8Array(32)));
    // Gardé dans le coffre : un petit téléphone peut fermer l'application derrière le navigateur.
    await SecureStorage.setItem(VERIFIER, verifier);
    await Browser.open({
      url: `${BASE}${path}&app_challenge=${await challengeOf(verifier)}`,
    });
  });
  void App.addListener("appUrlOpen", async ({ url }) => {
    const back = parseReturn(url);
    if (!back) return;
    // iPhone : le navigateur reste devant l'application tant qu'on ne le ferme pas.
    void Browser.close().catch(() => undefined);
    const verifier = await SecureStorage.getItem(VERIFIER);
    if (!back.ticket || !verifier) return fail(back.error ?? "failed");
    await SecureStorage.removeItem(VERIFIER);
    try {
      await enter(await api.ssoExchange(back.ticket, verifier));
    } catch {
      fail("failed");
    }
  });
}
