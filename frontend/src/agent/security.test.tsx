import "fake-indexeddb/auto";

import { SecureStorage } from "@aparajita/capacitor-secure-storage";
import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import { outbox, queueFeedback } from "@/lib/outbox";
import { tokenStore } from "@/lib/tokens";
import { setVault } from "@/lib/vault";

import { challengeOf, parseReturn } from "./directory";
import * as lock from "./lock";
import { LockGate } from "./LockGate";
import { cacheDb } from "./offlineCache";
import { pagePath } from "./push";
import { openVault, renewKey } from "./secure";
import { safeName } from "./share";

const session = { access_token: "a", refresh_token: "r" };
const feedback = { client_uuid: "f1", description: "Pompe en panne" } as Parameters<
  typeof queueFeedback
>[2];

beforeEach(async () => {
  await SecureStorage.clear();
  await Promise.all([outbox.delete(), cacheDb.delete()]);
  await Promise.all([outbox.open(), cacheDb.open()]);
});
afterEach(() => {
  vi.restoreAllMocks();
  setVault(null);
});

test("la session et les saisies se retrouvent au redémarrage", async () => {
  await openVault();
  tokenStore.set(session);
  await queueFeedback("o", "p", feedback);
  await vi.waitFor(async () => expect(await SecureStorage.getItem("session")).toContain("refresh"));
  expect(localStorage.getItem("wemeal.tokens")).toBeNull();

  tokenStore.keepIn(null, () => undefined);
  setVault(null);
  await openVault();
  expect(tokenStore.get()).toEqual(session);
  expect(await outbox.feedback.count()).toBe(1);
});

test("coffre injoignable : rien n'est effacé", async () => {
  await openVault();
  await queueFeedback("o", "p", feedback);
  vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => {
    throw new Error("verrouillé");
  });
  await expect(openVault()).rejects.toThrow();
  expect(await outbox.feedback.count()).toBe(1);
});

test("déconnexion : une nouvelle clé remplace l'ancienne", async () => {
  await openVault();
  const before = await SecureStorage.getItem("cle");
  await renewKey();
  expect(await SecureStorage.getItem("cle")).not.toBe(before);
});

test("l'écran verrouillé cache tout, puis garde la saisie commencée", async () => {
  let comeBack = () => {};
  vi.spyOn(lock, "onLongAbsence").mockImplementation((callback) => {
    comeBack = callback;
    return () => undefined;
  });
  const unlock = vi.spyOn(lock, "unlock").mockResolvedValueOnce(false).mockResolvedValue(true);
  render(
    <LockGate locked>
      <input aria-label="note" />
    </LockGate>,
  );
  await screen.findByRole("alert");
  expect(screen.queryByLabelText("note")).toBeNull();
  await userEvent.click(screen.getByRole("button"));
  await userEvent.type(await screen.findByLabelText("note"), "École fermée");

  unlock.mockResolvedValueOnce(false);
  act(() => comeBack());
  await screen.findByRole("alert");
  expect(screen.getByLabelText("note").closest("[inert]")).not.toBeNull();
  await userEvent.click(screen.getByRole("button", { name: /./ }));
  await vi.waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
  expect(screen.getByLabelText("note")).toHaveValue("École fermée");
});

test("une notification n'ouvre qu'une page de l'application", () => {
  expect(pagePath({ path: "/orgs/o1/discussion" })).toBe("/orgs/o1/discussion");
  for (const path of ["https://ailleurs.org", "/login", "//x", 3, undefined])
    expect(pagePath({ path })).toBeNull();
});

test("retour de l'annuaire", async () => {
  expect(parseReturn("trasseo://login#sso=abc%3D")).toEqual({ ticket: "abc=" });
  expect(parseReturn("trasseo://login?sso_error=unknown")).toEqual({ error: "unknown" });
  expect(parseReturn("https://ailleurs.org/#sso=abc")).toBeNull();
  // Même calcul que le serveur (tests/test_app_push.py).
  expect(await challengeOf("secret-du-telephone")).toBe(
    "N4hQKz8KQoEaWPqT3sq0xFAq-cWnufleRMwBEBrjANA",
  );
});

test("nom de fichier partagé", () => {
  expect(safeName("../photo école.jpg")).toBe("_photo école.jpg");
});
