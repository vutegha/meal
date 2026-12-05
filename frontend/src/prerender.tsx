/* eslint-disable react-refresh/only-export-components -- module de construction, sans rechargement à chaud */
/**
 * Rendu des pages publiques à la construction (voir scripts/prerender.mjs) : Google et les
 * aperçus de liens reçoivent une page HTML déjà remplie, sans attendre le JavaScript. Dans le
 * navigateur, l'application remplace ce contenu dès qu'elle démarre (main.tsx).
 */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createMemoryHistory, RouterProvider } from "@tanstack/react-router";
import { prerender } from "react-dom/static";

import i18n, { setLanguage } from "./i18n";
import { createAppRouter } from "./router";

export { SEO_PAGES, SITE_URL } from "./lib/seo";

async function streamToString(stream: ReadableStream<Uint8Array>): Promise<string> {
  const decoder = new TextDecoder();
  const reader = stream.getReader();
  let html = "";
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    html += decoder.decode(value, { stream: true });
  }
  return html + decoder.decode();
}

/** HTML du contenu de `#root` pour une adresse publique, dans la langue demandée. */
export async function renderPage(path: string, language: "fr" | "en"): Promise<string> {
  if (language === "fr") await i18n.changeLanguage("fr");
  else await setLanguage(language);
  // Aucune requête vers l'API à la construction : les blocs qui en dépendent (formules,
  // références) affichent leur état d'attente et se remplissent dans le navigateur.
  const queryClient = new QueryClient({
    defaultOptions: { queries: { enabled: false, retry: false } },
  });
  const router = createAppRouter(queryClient, createMemoryHistory({ initialEntries: [path] }));
  await router.load();
  const { prelude } = await prerender(
    <QueryClientProvider client={queryClient}>
      <RouterProvider router={router} />
    </QueryClientProvider>,
  );
  return streamToString(prelude);
}
