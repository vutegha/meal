import { Capacitor } from "@capacitor/core";
import { PushNotifications } from "@capacitor/push-notifications";
import type { QueryClient } from "@tanstack/react-query";

import { translate } from "@/i18n";
import { api } from "@/lib/api";
import { tokenStore } from "@/lib/tokens";

/**
 * Notifications du téléphone. La construction dit si la version les prend en charge
 * (VITE_PUSH=1) : sans les fichiers de Firebase, Android fermerait l'application à l'inscription.
 */
export const pushAvailable =
  import.meta.env.VITE_PUSH === "1" && Capacitor.isPluginAvailable("PushNotifications");

const CHOICE = "trasseo.push";

/** Choix fait sur ce téléphone : activées, ou « Plus tard » ; null : pas encore demandé. */
export const pushChoice = () => localStorage.getItem(CHOICE) as "on" | "off" | null;
export const setPushChoice = (choice: "on" | "off") => localStorage.setItem(CHOICE, choice);

let done: ((ok: boolean) => void) | null = null;

/** Seules les pages de l'application s'ouvrent depuis une notification. */
export function pagePath(data: unknown): string | null {
  const path = (data as { path?: unknown } | null)?.path;
  return typeof path === "string" && /^\/orgs\/[\w-]+\/(notifications|discussion)$/.test(path)
    ? path
    : null;
}

export async function listenToPush(queryClient: QueryClient, open: (path: string) => void) {
  if (!pushAvailable) return;
  await PushNotifications.addListener("registration", ({ value }) => {
    void api.registerPushDevice(value, Capacitor.getPlatform() === "ios" ? "ios" : "android").then(
      () => done?.(true),
      () => done?.(false),
    );
  });
  await PushNotifications.addListener("registrationError", () => done?.(false));
  // Application ouverte : pas de bandeau, les pastilles se mettent à jour.
  await PushNotifications.addListener("pushNotificationReceived", () => {
    void queryClient.invalidateQueries({
      predicate: ({ queryKey }) => queryKey.includes("notifications") || queryKey.includes("chat"),
    });
  });
  await PushNotifications.addListener("pushNotificationActionPerformed", ({ notification }) => {
    const path = pagePath(notification.data);
    if (path) open(path);
  });
  // L'adresse d'envoi change parfois, et chaque connexion doit être inscrite.
  const register = async () => {
    if (!tokenStore.userId() || pushChoice() !== "on") return;
    const { receive } = await PushNotifications.checkPermissions();
    if (receive === "granted") await PushNotifications.register();
  };
  let user = tokenStore.userId();
  tokenStore.subscribe(() => {
    if (tokenStore.userId() === user) return;
    user = tokenStore.userId();
    if (user) void register().catch(() => undefined);
    else {
      // Déconnexion, même sans réseau : l'ancien compte n'écrit plus sur ce téléphone.
      void PushNotifications.removeAllDeliveredNotifications().catch(() => undefined);
      void PushNotifications.unregister().catch(() => undefined);
    }
  });
  await register();
}

const REGISTER_TIMEOUT_MS = 20_000;

export async function enablePush(): Promise<"on" | "denied" | "failed"> {
  const { receive } = await PushNotifications.requestPermissions();
  if (receive !== "granted") return "denied";
  if (Capacitor.getPlatform() === "android")
    await PushNotifications.createChannel({
      id: "alertes",
      name: translate("agent.push.channel"),
      importance: 4,
      // Écran verrouillé réglé sur « masquer le contenu sensible » : texte masqué.
      visibility: 0,
    });
  const registered = new Promise<boolean>((resolve) => {
    done = resolve;
    setTimeout(() => resolve(false), REGISTER_TIMEOUT_MS);
  });
  await PushNotifications.register();
  if (!(await registered)) return "failed";
  setPushChoice("on");
  return "on";
}

export async function disablePush(): Promise<void> {
  await api.forgetPushDevice();
  setPushChoice("off");
}
