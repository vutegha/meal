import "fake-indexeddb/auto";

import { tokenStore } from "@/lib/tokens";

import { cacheable, cacheDb, MAX_AGE_MS, offlineTransport } from "./offlineCache";

const URL_ = "https://api.test/api/v1/orgs/o1/projects";
const tokensOf = (sub: string) => ({
  access_token: `x.${btoa(JSON.stringify({ sub }))}.x`,
  refresh_token: "r",
});
const json = (body: unknown) =>
  new Response(JSON.stringify(body), { headers: { "Content-Type": "application/json" } });
const network = vi.fn<typeof fetch>();

beforeEach(async () => {
  vi.stubGlobal("fetch", network);
  network.mockReset();
  tokenStore.set(tokensOf("awa"));
  await cacheDb.responses.clear();
});
afterEach(() => vi.unstubAllGlobals());

async function readOnline() {
  network.mockResolvedValueOnce(json([{ id: "p1" }]));
  await offlineTransport.fetch(URL_);
  await vi.waitFor(async () => expect(await cacheDb.responses.count()).toBe(1));
}

test("une lecture faite avec réseau est resservie sans réseau", async () => {
  await readOnline();
  network.mockRejectedValueOnce(new TypeError("Failed to fetch"));
  expect(await (await offlineTransport.fetch(URL_)).json()).toEqual([{ id: "p1" }]);
});

test("rien n'est resservi à un autre compte", async () => {
  await readOnline();
  tokenStore.set(tokensOf("jean"));
  network.mockRejectedValueOnce(new TypeError("Failed to fetch"));
  await expect(offlineTransport.fetch(URL_)).rejects.toThrow("Failed to fetch");
});

test("une copie trop ancienne ne sert plus", async () => {
  await readOnline();
  await cacheDb.responses.toCollection().modify({ at: Date.now() - MAX_AGE_MS - 1 });
  network.mockRejectedValueOnce(new TypeError("Failed to fetch"));
  await expect(offlineTransport.fetch(URL_)).rejects.toThrow();
});

test("un refus du serveur est rendu tel quel et n'est pas gardé", async () => {
  network.mockResolvedValueOnce(new Response("{}", { status: 403 }));
  expect((await offlineTransport.fetch(URL_)).status).toBe(403);
  expect(await cacheDb.responses.count()).toBe(0);
});

test("plaintes, preuves, exports et écritures ne restent jamais sur le téléphone", () => {
  const base = "https://api.test/api/v1/orgs/o1/projects/p1";
  expect(cacheable("GET", `${base}/logframe`)).toBe(true);
  expect(cacheable("GET", `${base}/feedback?offset=0`)).toBe(false);
  expect(cacheable("GET", `${base}/executions/e1/evidence/f1/file`)).toBe(false);
  expect(cacheable("GET", `${base}/export.xlsx`)).toBe(false);
  expect(cacheable("POST", `${base}/executions`)).toBe(false);
  expect(cacheable("GET", "https://api.test/api/v1/auth/me")).toBe(false);
});
