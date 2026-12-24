import "../index.css";
import "./agent.css";
import { initLanguage } from "../i18n";

import { KeepAwake } from "@capacitor-community/keep-awake";
import { App } from "@capacitor/app";
import { Capacitor } from "@capacitor/core";
import { SplashScreen } from "@capacitor/splash-screen";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { RouterProvider } from "@tanstack/react-router";
import { type ReactNode, StrictMode } from "react";
import { createRoot } from "react-dom/client";

import { startSession } from "@/lib/session";
import { tokenStore } from "@/lib/tokens";
import { setTransport } from "@/lib/transport";
import { setWakeLock } from "@/lib/wakeLock";

import { BootError } from "./BootError";
import { listenToDirectory } from "./directory";
import { deviceIsSecure } from "./lock";
import { LockGate } from "./LockGate";
import { offlineTransport, pruneCache } from "./offlineCache";
import { listenToPush } from "./push";
import { createAgentRouter } from "./router";
import { openVault } from "./secure";
import { setUpSharing } from "./share";

const native = Capacitor.isNativePlatform();
const root = createRoot(document.getElementById("root")!);

function show(screen: ReactNode) {
  root.render(<StrictMode>{screen}</StrictMode>);
  if (native) void SplashScreen.hide();
}

async function start() {
  // Session et clé des données d'abord : aucun écran ne lit rien avant.
  await openVault();
  setTransport(offlineTransport);
  void pruneCache().catch(() => undefined);
  tokenStore.subscribe(() => {
    // Session refusée par le serveur (fermée à distance, téléphone perdu) : les données lues ne
    // restent pas. Les saisies non envoyées attendent, chiffrées, le retour de la même personne.
    if (!tokenStore.get()) void offlineTransport.clear?.().catch(() => undefined);
  });

  const queryClient = new QueryClient({
    defaultOptions: {
      // `always` : sans réseau, la requête part quand même et le cache du téléphone y répond.
      queries: { staleTime: 30_000, retry: 1, networkMode: "always" },
      mutations: { networkMode: "always" },
    },
  });
  const router = createAgentRouter(queryClient);

  listenToDirectory(
    async (tokens) => {
      await startSession(queryClient, tokens);
      await router.navigate({ to: "/" });
    },
    (reason) => void router.navigate({ to: "/login", search: { sso_error: reason } }),
  );
  void listenToPush(queryClient, (path) => router.history.push(path)).catch(() => undefined);
  void setUpSharing();
  if (native)
    setWakeLock(async () => {
      await KeepAwake.keepAwake();
      return () => void KeepAwake.allowSleep();
    });
  if (native)
    // Bouton « retour » d'Android : écran précédent, puis sortie de l'application.
    void App.addListener("backButton", ({ canGoBack }) => {
      if (canGoBack) window.history.back();
      else void App.exitApp();
    });

  const locked = !!tokenStore.get() && (await deviceIsSecure().catch(() => false));
  show(
    <LockGate locked={locked}>
      <QueryClientProvider client={queryClient}>
        <RouterProvider router={router as never} />
      </QueryClientProvider>
    </LockGate>,
  );
}

const boot = () => start().catch(() => show(<BootError onRetry={() => void boot()} />));

void initLanguage().finally(boot);
