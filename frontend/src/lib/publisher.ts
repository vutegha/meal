import { queryOptions } from "@tanstack/react-query";

import { client, unwrap } from "./client";
import type { components } from "./schema.gen";

/** Éditeur de la plateforme, réglé au back-office (Factures) et repris par le site public. */
export type Publisher = components["schemas"]["PublisherOut"];

export const publisherQuery = queryOptions({
  queryKey: ["legal", "publisher"],
  queryFn: () => unwrap(client.GET("/api/v1/legal/publisher")),
  staleTime: 10 * 60 * 1000,
  retry: false,
});

/** « www.exemple.com » → lien Markdown vers https://www.exemple.com. */
export function siteLink(site: string): string {
  const url = /^https?:\/\//.test(site) ? site : `https://${site}`;
  return `[${site.replace(/^https?:\/\//, "")}](${url})`;
}
