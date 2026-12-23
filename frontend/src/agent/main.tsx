import "../index.css";
import "./agent.css";
import { initLanguage } from "../i18n";

import { App } from "@capacitor/app";
import { Capacitor } from "@capacitor/core";
import { SplashScreen } from "@capacitor/splash-screen";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { RouterProvider } from "@tanstack/react-router";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";

import { setTransport } from "@/lib/transport";

import { offlineTransport, pruneCache } from "./offlineCache";
import { createAgentRouter } from "./router";

setTransport(offlineTransport);
void pruneCache().catch(() => undefined);

const queryClient = new QueryClient({
  defaultOptions: {
    // `always` : sans réseau, la requête part quand même et le cache du téléphone y répond.
    queries: { staleTime: 30_000, retry: 1, networkMode: "always" },
    mutations: { networkMode: "always" },
  },
});
const router = createAgentRouter(queryClient);

if (Capacitor.isNativePlatform()) {
  // Bouton « retour » d'Android : écran précédent, puis sortie de l'application.
  void App.addListener("backButton", ({ canGoBack }) => {
    if (canGoBack) window.history.back();
    else void App.exitApp();
  });
}

void initLanguage().finally(() => {
  createRoot(document.getElementById("root")!).render(
    <StrictMode>
      <QueryClientProvider client={queryClient}>
        <RouterProvider router={router as never} />
      </QueryClientProvider>
    </StrictMode>,
  );
  if (Capacitor.isNativePlatform()) void SplashScreen.hide();
});
