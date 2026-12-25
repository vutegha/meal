import { expect, type Locator, type Page, test } from "@playwright/test";

import { api } from "./api";

test("activité réalisée : le rapport manquant reste une tâche jusqu'à sa validation", async ({
  page,
}) => {
  const shot = async (name: string, target: Page | Locator = page) => {
    if (process.env.SHOTS_DIR)
      await target.screenshot({ path: `${process.env.SHOTS_DIR}/${name}.png` });
  };
  await page.setViewportSize({ width: 1280, height: 900 });
  await page.goto("/register");
  await page.getByLabel("Nom complet").fill("Aline Responsable");
  await page.getByLabel("Nom de votre organisation").fill("ONG documents");
  await page.getByLabel("Adresse e-mail").fill(`documents-${Date.now()}@wemeal.org`);
  await page.getByLabel("Mot de passe").fill("motdepasse-e2e");
  await page.getByRole("button", { name: "Créer mon compte" }).click();
  await expect(page.getByRole("heading", { name: "Projets" })).toBeVisible();
  const orgId = /\/orgs\/([^/]+)/.exec(page.url())![1]!;
  const { id: me } = await api(page, "GET", "/auth/me");
  const { id: projectId } = await api(page, "POST", `/orgs/${orgId}/projects`, {
    code: "AVEC-NK",
    title: "Épargne communautaire au Nord-Kivu",
  });
  const base = `/orgs/${orgId}/projects/${projectId}`;
  let parent: string | undefined;
  for (const [level, code, title] of [
    ["goal", "OG", "Réduire la vulnérabilité des ménages"],
    ["outcome", "OS1", "Les ménages épargnent"],
    ["output", "R1.1", "Des AVEC sont fonctionnelles"],
    ["activity", "A1.1.1", "Former 30 AVEC"],
  ])
    parent = (
      await api(page, "POST", `${base}/logframe/nodes`, {
        level,
        code,
        title,
        parent_id: parent,
        responsible_id: level === "activity" ? me : undefined,
      })
    ).id;

  // Réalisée, avec une liste de présence attendue en plus et aucun rapport.
  await page.goto(`${base}?tab=execution&activity=${parent}`);
  await page.getByRole("textbox", { name: /Déroulement et écarts/ }).fill("Deux AVEC formées.");
  const list = page.getByRole("group", { name: "Documents attendus" });
  await list.getByRole("checkbox", { name: "Liste de présence" }).check();
  await list.getByLabel("Joindre : Liste de présence").setInputFiles({
    name: "presence.txt",
    mimeType: "text/plain",
    buffer: Buffer.from("32 présentes"),
  });
  await expect(list.getByText("Manquant")).toHaveCount(1);
  await expect(list.getByText("Fait")).toHaveCount(2);
  await shot("formulaire", list);
  await page.getByRole("button", { name: "Enregistrer", exact: true }).click();
  await expect(page.getByText("1 document manquant")).toBeVisible();

  // La tâche est dans Ma journée, sans report possible, et dans l'onglet Tâches.
  await page.goto(`/orgs/${orgId}/ma-journee`);
  await expect(
    page.getByText(/A1.1.1 Former 30 AVEC : il manque le rapport d'activité/),
  ).toBeVisible();
  await expect(page.getByRole("button", { name: /Reporter/ })).toHaveCount(0);
  await shot("ma-journee");
  await page.goto(`${base}?tab=tasks`);
  await expect(page.getByRole("button", { name: "Mes tâches (1)" })).toBeVisible();
  await shot("taches");
  await page.getByRole("link", { name: "Ouvrir", exact: true }).click();

  // Trasséo propose le rapport ; validé, la tâche disparaît.
  await expect(page.getByRole("button", { name: "Proposer le rapport" })).toBeVisible();
  await page.getByRole("heading", { name: "Documents attendus" }).scrollIntoViewIfNeeded();
  await shot("rapport-propose");
  await page.getByRole("button", { name: "Proposer le rapport" }).click();
  await expect(page.getByText("Transmis, à valider")).toBeVisible();
  await shot("fiche");
  await page.getByRole("button", { name: "Valider le rapport d'activité" }).click();
  await expect(page.getByText(/Rapport d'activité validé le/)).toBeVisible();
  await page.goto(`${base}?tab=tasks`);
  await expect(page.getByRole("button", { name: "Mes tâches (0)" })).toBeVisible();
});
