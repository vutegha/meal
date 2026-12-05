import { expect, type Page, test } from "@playwright/test";

// Appel direct à l'API avec la session ouverte dans la page (achat de la formule et de l'option).
async function apiPost(page: Page, path: string, body: unknown) {
  const status = await page.evaluate(
    async ({ path, body }) => {
      const tokens = JSON.parse(localStorage.getItem("wemeal.tokens")!) as { access_token: string };
      const response = await fetch(path, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${tokens.access_token}`,
        },
        body: JSON.stringify(body),
      });
      return response.status;
    },
    { path, body },
  );
  expect(status).toBe(200);
}

test("rédaction d'une proposition section par section, avec validation", async ({ page }) => {
  await page.goto("/register");
  await page.getByLabel("Nom complet").fill("Rédactrice");
  await page.getByLabel("Nom de votre organisation").fill("ONG rédaction");
  await page.getByLabel("Adresse e-mail").fill(`redaction-${Date.now()}@wemeal.org`);
  await page.getByLabel("Mot de passe").fill("motdepasse-e2e");
  await page.getByRole("button", { name: "Créer mon compte" }).click();
  await expect(page.getByRole("heading", { name: "Projets" })).toBeVisible();
  const orgId = /\/orgs\/([^/]+)/.exec(page.url())![1]!;

  // Sans l'option : l'option elle-même est présentée, à ajouter à la formule en cours.
  await page.getByRole("link", { name: /Rédaction/ }).click();
  await expect(page.getByText("Option payante, sur toutes les formules")).toBeVisible();
  await expect(page.getByText("30 $US par mois", { exact: false })).toBeVisible();
  await expect(page.getByRole("link", { name: "Voir mon abonnement" })).toBeVisible();

  const billing = `/api/v1/orgs/${orgId}/billing`;
  await apiPost(page, `${billing}/checkout`, { plan: "team", cycle: "monthly" });
  await apiPost(page, `${billing}/addons/project_drafting/checkout`, { cycle: "monthly" });
  await page.reload();

  await page.getByRole("button", { name: "+ Nouveau brouillon" }).click();
  await page.getByLabel("Titre du projet").fill("Relance agricole à Rutshuru");
  await page.getByLabel("Bailleur visé").fill("Fonds X");
  await page.getByLabel("L'idée de départ").fill("Semences et AVEC pour les ménages déplacés.");
  await page.getByRole("button", { name: "Créer le brouillon" }).click();

  const context = page.getByRole("region", { name: "Contexte et justification" });
  await expect(context.getByText("À rédiger", { exact: true })).toBeVisible();
  await expect(page.getByText("0 sur 11 sections validées")).toBeVisible();

  await context.getByRole("button", { name: /Rédiger avec Trasséo/ }).click();
  await context
    .getByLabel("Consignes pour Trasséo (facultatif)")
    .fill("Insister sur la saison sèche");
  await context.getByRole("button", { name: /Lancer la rédaction/ }).click();
  await expect(context.getByText("Proposition de Trasséo, à relire")).toBeVisible();
  await expect(
    context.getByText("Nombre de ménages déplacés en 2026", { exact: true }),
  ).toBeVisible();

  await context.getByRole("button", { name: "Retoucher puis accepter" }).click();
  await context.getByRole("textbox").fill("Texte retouché par l'équipe.");
  await context.getByRole("button", { name: "Accepter le texte retouché" }).click();
  await expect(context.getByText("Validée", { exact: true })).toBeVisible();
  await expect(context.getByText("Texte retouché par l'équipe.")).toBeVisible();
  await expect(page.getByText("1 sur 11 sections validées")).toBeVisible();

  await context.getByRole("button", { name: "Versions" }).click();
  await expect(context.getByText(/v1 · Trasséo, retouchée/)).toBeVisible();
});
