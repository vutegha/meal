import "./index.css";
import { initLanguage } from "./i18n";

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { RouterProvider } from "@tanstack/react-router";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";

import { watchStaleChunks } from "./lib/staleChunks";
import { createAppRouter } from "./router";

watchStaleChunks();

const queryClient = new QueryClient({
  defaultOptions: { queries: { staleTime: 30_000, retry: 1 } },
});
const router = createAppRouter(queryClient);

// La langue retenue sur l'appareil est chargée avant le premier affichage (pas de clignotement).
const container = document.getElementById("root")!;

// Pages publiques préconstruites (scripts/prerender.mjs) : leur contenu reste affiché jusqu'à
// ce que la page demandée soit chargée, sans écran blanc entre les deux.
async function ready() {
  await initLanguage();
  if (container.hasChildNodes()) await router.load().catch(() => undefined);
}

void ready().finally(() =>
  createRoot(container).render(
    <StrictMode>
      <QueryClientProvider client={queryClient}>
        <RouterProvider router={router} />
      </QueryClientProvider>
    </StrictMode>,
  ),
);
