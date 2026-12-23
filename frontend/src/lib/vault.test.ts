import "fake-indexeddb/auto";

import { afterEach, expect, test } from "vitest";

import { executionDraft, listOutbox, newId, outbox, queueExecution, queueFeedback } from "./outbox";
import { tokenStore } from "./tokens";
import { decode, encode, openRow, sealRow, setVault, vaultFrom } from "./vault";

const key = () => crypto.getRandomValues(new Uint8Array(32));

afterEach(async () => {
  setVault(null);
  await Promise.all(outbox.tables.map((table) => table.clear()));
});

test("un objet et ses fichiers reviennent à l'identique", () => {
  const file = (text: string) => new TextEncoder().encode(text).buffer;
  const value = {
    note: "École « Umoja »",
    files: [{ data: file("photo 1"), type: "image/jpeg" }, { data: file("") }],
    last: file("photo 2"),
  };
  const back = decode(encode(value).buffer) as typeof value;
  const text = (data: ArrayBuffer) => new TextDecoder().decode(data);
  expect(back.note).toBe(value.note);
  expect(back.files.map((f) => text(f.data))).toEqual(["photo 1", ""]);
  expect(text(back.last)).toBe("photo 2");
});

test("une ligne ne se relit qu'avec sa clé", async () => {
  setVault(await vaultFrom(key()));
  const row = await sealRow({ id: "1", secret: "Mme Kavira" }, ["secret"]);
  expect(JSON.stringify(Object.keys(row))).toBe('["id","sealed"]');
  expect(await openRow(row)).toEqual({ id: "1", secret: "Mme Kavira" });
  setVault(await vaultFrom(key()));
  await expect(openRow(row)).rejects.toThrow();
});

test("la file d'envoi du téléphone ne contient aucun texte lisible", async () => {
  tokenStore.set({ access_token: "a", refresh_token: "r" });
  setVault(await vaultFrom(key()));
  await queueFeedback("o", "p", {
    client_uuid: newId(),
    description: "Plainte de Mme Kavira",
  } as Parameters<typeof queueFeedback>[2]);
  const execution = { client_uuid: newId(), title: "Visite à Kiwanja" };
  await queueExecution("o", "p", execution as Parameters<typeof queueExecution>[2], [
    {
      file: new Blob(["image secrète"], { type: "image/jpeg" }),
      filename: "kavira.jpg",
      meta: { kind: "photo", caption: "", consent_given: true, client_uuid: newId() },
    },
  ]);

  const rows = await Promise.all(outbox.tables.map((table) => table.toArray()));
  const stored = rows.flat().map((row: Record<string, unknown>) =>
    Object.values(row)
      .map((v) =>
        typeof v === "object" && v ? new TextDecoder().decode(v as ArrayBuffer) : String(v),
      )
      .join(" "),
  );
  expect(stored).toHaveLength(3);
  expect(stored.join(" ")).not.toMatch(/Kavira|kavira|Kiwanja|secrète/);

  // Les écrans et l'envoi relisent tout.
  expect((await listOutbox()).map((i) => i.label).sort()).toEqual([
    "",
    "Visite à Kiwanja",
    "kavira.jpg",
  ]);
  const draft = await executionDraft(execution.client_uuid);
  expect(draft?.files[0].file.size).toBe(new Blob(["image secrète"]).size);
});
