import { queryOptions, useQuery } from "@tanstack/react-query";

import { client, unwrap } from "./client";
import type { components } from "./schema.gen";

/** Version de démonstration : une instance à part (DEMO_MODE), sur sa propre adresse
 * (demo.<domaine>), avec un compte partagé et une base remise à zéro chaque nuit. */

export type DemoInfo = components["schemas"]["DemoInfo"];

export const demoQuery = queryOptions({
  queryKey: ["public", "demo"],
  queryFn: () => unwrap(client.GET("/api/v1/public/demo")),
  staleTime: Infinity,
  retry: false,
});

/** Adresse de la démonstration : réglée côté serveur (DEMO_URL) ou déduite de celle du site,
 * « demo. » remplaçant « www. » (www.traceo.org → demo.traceo.org, localhost:8282 →
 * demo.localhost:8282). */
export function demoAddress(
  info: DemoInfo | undefined,
  location: Pick<Location, "protocol" | "hostname" | "port"> = window.location,
): string {
  if (info?.enabled) return "/login";
  if (info?.url) return info.url;
  const host = location.hostname.replace(/^www\./, "");
  const port = location.port ? `:${location.port}` : "";
  return `${location.protocol}//demo.${host}${port}/login`;
}

/** Vrai sur l'instance de démonstration. */
export function useIsDemo(): boolean {
  return useQuery(demoQuery).data?.enabled ?? false;
}
