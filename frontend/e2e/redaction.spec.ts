import { expect, test } from "@playwright/test";

// Rédaction de projets, vendue en option : le faux modèle IA renvoie la section de
// backend/tests/fake_llm.py (SECTION_TEXT), avec un fait à vérifier et une question.
test("de l'option achetée à une section rédigée par l'IA, corrigée et validée", async ({
  page,
}) => {
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  page.on("dialog", (dialog) => dialog.accept());

  await page.goto("/register");
  await page.getByLabel("Nom complet").fill("Awa Rédactrice");
  await page.getByLabel("Nom de votre organisation").fill("ONG rédactrice");
  await page.getByLabel("Adresse e-mail").fill(`redaction-${Date.now()}@wemeal.org`);
  await page.getByLabel("Mot de passe").fill("motdepasse-e2e");
  await page.getByRole("button", { name: "Créer mon compte" }).click();
  await expect(page.getByRole("heading", { name: "Projets" })).toBeVisible();

  // Sans l'option : l'entrée du menu porte la mention « Option » et la page renvoie à l'abonnement
  const nav = page.getByRole("navigation");
  const entry = nav.getByRole("link", { name: /Rédaction/ });
  await expect(entry).toContainText("Option");
  await entry.click();
  await expect(page.getByRole("heading", { name: "Rédaction de projets" })).toBeVisible();
  await expect(page.getByRole("button", { name: /Nouveau brouillon/ })).toHaveCount(0);
  await page.getByRole("link", { name: "Voir l'option" }).click();

  // L'option s'ajoute à une formule payée (paiements simulés)
  await expect(page.getByText(/Une option s'ajoute à une formule payée/)).toBeVisible();
  await page.getByRole("button", { name: /^Payer / }).click();
  await expect(page.getByText(/Paiement reçu \(reçu WM-\d{4}-\d{6}\)\. La formule/)).toBeVisible();
  await page.getByRole("button", { name: /Ajouter l'option/ }).click();
  await expect(page.getByText(/L'option Rédaction de projets est active/)).toBeVisible();
  await expect(entry).toHaveText("Rédaction");

  // Nouveau brouillon : les sections habituelles d'une note conceptuelle
  await entry.click();
  await page.getByRole("button", { name: /Nouveau brouillon/ }).click();
  await page.getByLabel("Titre du projet").fill("Eau potable à Kiwanja");
  await page.getByLabel("Bailleur visé").fill("Union européenne");
  await page
    .getByLabel("Note de cadrage")
    .fill("Réhabiliter les sources de Kiwanja et former les comités d'eau, sur 24 mois.");
  await page.getByRole("button", { name: "Créer le brouillon" }).click();
  await expect(
    page.getByRole("heading", { level: 1, name: "Eau potable à Kiwanja" }),
  ).toBeVisible();
  await expect(page.getByText("0 / 11 sections validées")).toBeVisible();
  await expect(page.getByText(/Crédits de rédaction ce mois : 0 \/ 20/)).toBeVisible();

  // Section rédigée par l'IA : une proposition, avec ce qu'il reste à vérifier et à compléter
  const context = page.getByRole("article", { name: /Contexte et justification/ });
  await context.getByRole("button", { name: /Rédiger avec l'IA/ }).click();
  await context.getByLabel(/Précisions pour la rédaction/).fill("Insister sur l'accès à l'eau");
  await context.getByRole("button", { name: /Lancer la rédaction/ }).click();
  await expect(context.getByText(/Les ménages de Kiwanja s'approvisionnent/)).toBeVisible();
  await expect(context.getByText(/Version 1 · rédigée par l'IA/)).toBeVisible();
  await expect(
    context.getByText("Consigne donnée à l'IA : Insister sur l'accès à l'eau"),
  ).toBeVisible();
  await expect(context.locator("mark", { hasText: "À vérifier : état des sources" })).toBeVisible();
  // Texte exact : le repère du texte contient les mêmes mots, sans la majuscule.
  await expect(context.getByText("État des sources en 2026", { exact: true })).toBeVisible();
  await expect(context.getByText("Combien de ménages sont ciblés ?")).toBeVisible();
  await expect(page.getByText("0 / 11 sections validées")).toBeVisible();
  await expect(page.getByText(/Crédits de rédaction ce mois : 1 \/ 20/)).toBeVisible();

  // Corrigée dans l'éditeur riche, puis validée : elle entre dans le document
  await context.getByRole("button", { name: "Corriger" }).click();
  await context.getByRole("textbox", { name: "Contexte et justification" }).click();
  await page.keyboard.press("Control+End");
  await page.keyboard.type(" Relu par l'équipe.");
  await context.getByRole("button", { name: "Valider ce texte" }).click();
  await expect(context.getByText("Validée", { exact: true })).toBeVisible();
  await expect(context.getByText(/Relu par l'équipe\./)).toBeVisible();
  await expect(page.getByText("1 / 11 sections validées")).toBeVisible();
  await context.getByRole("button", { name: /Historique des versions/ }).click();
  await expect(context.getByText(/Version 2 · écrite à la main · .* · validée/)).toBeVisible();
  await expect(context.getByText(/Version 1 · rédigée par l'IA · .* · remplacée/)).toBeVisible();

  // Texte écrit à la main, gardé comme proposition puis écarté : la section reste à rédiger
  const problem = page.getByRole("article", { name: /Analyse du problème/ });
  await problem.getByRole("button", { name: "Écrire le texte" }).click();
  await problem.getByRole("textbox", { name: "Analyse du problème" }).click();
  await page.keyboard.type("Les sources ne sont pas protégées.");
  await problem.getByRole("button", { name: "Enregistrer sans valider" }).click();
  await expect(problem.getByText(/Version 1 · écrite à la main/)).toBeVisible();
  await expect(page.getByText("1 proposition à valider")).toBeVisible();
  await problem.getByRole("button", { name: "Écarter" }).click();
  await expect(problem.getByText("À rédiger", { exact: true })).toBeVisible();

  // Liste des brouillons, puis suppression
  await page.getByRole("link", { name: /Tous les brouillons/ }).click();
  const row = page.getByRole("link", { name: /Eau potable à Kiwanja/ });
  await expect(row).toContainText("1 / 11 sections validées");
  await expect(row).toContainText("Union européenne");
  await row.click();
  await page.getByRole("button", { name: "Supprimer" }).click();
  await expect(page.getByText(/Aucun brouillon pour l'instant/)).toBeVisible();

  expect(errors).toEqual([]);
});
