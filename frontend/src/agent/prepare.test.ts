import "fake-indexeddb/auto";

import { QueryClient } from "@tanstack/react-query";

import { tokenStore } from "@/lib/tokens";
import { setTransport } from "@/lib/transport";

import { cacheDb, offlineTransport } from "./offlineCache";
import { prepareProject } from "./prepare";

const answers: Record<string, unknown> = {
  logframe: [
    { id: "a1", level: "activity", responsible_id: "me", children: [] },
    { id: "a2", level: "activity", responsible_id: "x", children: [] },
  ],
  tasks: [
    { id: "t1", assignee_id: "me", comments: 0, done_at: null },
    { id: "t2", assignee_id: "me", comments: 3, done_at: "2026-12-01" },
  ],
  forms: [
    { id: "f1", status: "published" },
    { id: "f2", status: "draft" },
  ],
  indicators: [{ id: "i1" }],
};
const network = vi.fn<typeof fetch>();
const pathOf = (input: RequestInfo | URL) => (input as Request).url;
const target = {
  orgId: "o1",
  projectId: "p1",
  userId: "me",
  role: "field_agent" as const,
  withForms: true,
};

beforeEach(async () => {
  vi.stubGlobal("fetch", network);
  // L'application donne des adresses complètes ; Node refuse les chemins relatifs.
  setTransport({
    fetch: (input, init) =>
      offlineTransport.fetch(
        typeof input === "string" ? new URL(input, "https://api.test") : input,
        init,
      ),
  });
  tokenStore.set({
    access_token: `x.${btoa(JSON.stringify({ sub: "me" }))}.x`,
    refresh_token: "r",
  });
  await cacheDb.responses.clear();
  await cacheDb.prepared.clear();
  network.mockReset().mockImplementation(async (input) => {
    const { pathname } = new URL(pathOf(input));
    // Une partie fermée à ce rôle ne doit pas bloquer la préparation.
    if (pathname.endsWith("/team")) return new Response("{}", { status: 403 });
    const body = answers[pathname.split("/").at(-1)!] ?? [];
    return new Response(JSON.stringify(body), { headers: { "Content-Type": "application/json" } });
  });
});
afterEach(() => {
  setTransport(null);
  vi.unstubAllGlobals();
});

test("télécharge les fiches, les formulaires ouverts et ses fils de commentaires", async () => {
  const progress = vi.fn();
  const prepared = await prepareProject(new QueryClient(), target, progress);
  expect(prepared).toMatchObject({ activities: 2, forms: 1, tasks: 1, indicators: 1 });
  const urls = network.mock.calls.map(([input]) => pathOf(input));
  expect(urls.some((u) => u.endsWith("/forms/f1"))).toBe(true);
  expect(urls.some((u) => u.endsWith("/forms/f2"))).toBe(false);
  expect(urls.filter((u) => u.includes("/comments?"))).toHaveLength(2);
  const [done, total] = progress.mock.calls.at(-1)!;
  expect(done).toBe(total);
  expect(await cacheDb.responses.count()).toBe(total - 1);
});

test("un téléchargement interrompu n'est jamais annoncé prêt", async () => {
  await prepareProject(new QueryClient(), target, () => undefined);
  await cacheDb.prepared.clear();
  network.mockRejectedValue(new TypeError("Failed to fetch"));
  const client = new QueryClient();
  await expect(prepareProject(client, target, () => undefined)).rejects.toThrow();
  expect(await cacheDb.prepared.count()).toBe(0);
}, 10_000);
