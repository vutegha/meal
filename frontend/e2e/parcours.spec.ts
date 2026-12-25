import { fileURLToPath } from "node:url";

import { expect, test } from "@playwright/test";

// Proposition de projet utilisée par le jeu d'évaluation des prompts ; le faux modèle IA renvoie
// le cadre logique qui lui correspond (backend/tests/fake_llm.py).
const PROPOSAL = fileURLToPath(
  new URL("../../backend/app/llm/evals/proposition_avec.txt", import.meta.url),
);

test("du document de projet au rapport narratif validé", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  page.on("dialog", (dialog) => dialog.accept());

  // Inscription : utilisateur et organisation
  await page.goto("/register");
  await page.getByLabel("Nom complet").fill("Awa Kahindo");
  await page.getByLabel("Nom de votre organisation").fill("ONG de test");
  await page.getByLabel("Adresse e-mail").fill(`e2e-${Date.now()}@wemeal.org`);
  await page.getByLabel("Mot de passe").fill("motdepasse-e2e");
  await page.getByRole("button", { name: "Créer mon compte" }).click();

  // Modèle de TdR de l'organisation : une section de plus et un en-tête sur les exports
  await page
    .getByRole("navigation", { name: "Menu principal" })
    .getByRole("link", { name: "Organisation" })
    .click();
  await page.getByRole("link", { name: "Modèles" }).click();
  await page.getByRole("button", { name: "+ Nouveau modèle" }).first().click();
  await page.getByLabel("Nom du modèle").fill("TdR maison");
  await page.getByLabel("Modèle par défaut").check();
  await page.getByRole("button", { name: "+ Ajouter une section" }).click();
  await page.getByLabel("Titre de la section").last().fill("Visibilité du bailleur");
  await page.getByLabel("En-tête").fill("ONG de test · Document interne");
  await page.getByRole("button", { name: "Enregistrer", exact: true }).click();
  await expect(page.getByText("TdR maison")).toBeVisible();
  await page.getByRole("link", { name: "Projets" }).click();

  // Projet créé avec son document : l'extraction démarre d'elle-même et pré-remplit la fiche,
  // le cadre logique, les indicateurs, le budget et le chronogramme.
  await page.getByRole("button", { name: "Nouveau projet" }).click();
  await page.getByLabel("Code").fill("E2E-01");
  await page.getByLabel("Intitulé").fill("Résilience économique à Rutshuru");
  await page.getByLabel("Devise").fill("USD");
  await page.getByLabel("Choisir des fichiers").setInputFiles(PROPOSAL);
  await page.getByRole("button", { name: "Créer le projet et analyser 1 document(s)" }).click();
  await expect(page.getByText("Texte extrait")).toBeVisible();
  await expect(page.getByText("Informations absentes des documents")).toBeVisible();
  await expect(page.getByText("Fiche du projet")).toBeVisible();
  await page.getByRole("button", { name: /Enregistrer les \d+ éléments retenus/ }).click();
  await expect(page.getByText("Proposition enregistrée")).toBeVisible();
  // Crédits Trasséo : les mêmes documents ne sont pas extraits deux fois ; le rapport reste.
  await expect(page.getByText(/Rapport d'extraction enregistré le/)).toBeVisible();
  await expect(page.getByRole("button", { name: "✨ Extraire le cadre logique" })).toBeDisabled();

  // Chronogramme : activités placées d'après le document, déplaçables et cliquables
  await page.getByRole("button", { name: "Voir le chronogramme" }).click();
  const bar = page.getByRole("button", { name: /^A1\.1\.1 Former les membres des AVEC, / });
  await expect(bar).toBeVisible();
  await bar.focus();
  await page.keyboard.press("ArrowRight");
  await expect(bar).toHaveAccessibleName(/févr\. 2026 – avr\. 2026/);
  // Filtre par résultat : seules les activités de R1.2 restent affichées
  await page.getByRole("button", { name: /^R1\.2 / }).click();
  await expect(bar).toBeHidden();
  await expect(page.getByText("1 activité(s) sur 3")).toBeVisible();
  await page.getByRole("button", { name: "Tous les résultats" }).click();
  await bar.click();
  await expect(page.getByRole("dialog").getByText("Planifiée")).toBeVisible();
  await expect(page.getByRole("button", { name: "✨ Générer les TdR" })).toBeVisible();
  await page.keyboard.press("Escape");
  await page.getByRole("button", { name: "Cadre logique", exact: true }).click();
  await expect(page.getByText("Former les membres des AVEC").first()).toBeVisible();

  // TdR rédigé par l'IA, soumis puis approuvé
  await page.getByRole("button", { name: "TdR", exact: true }).click();
  await page
    .getByRole("button", { name: /Rédiger avec Trasséo/ })
    .first()
    .click();
  await page.getByRole("button", { name: "✨ Lancer la rédaction" }).click();
  // Éditeur riche : une phrase en gras ajoutée à la section du modèle
  const visibility = page.getByRole("textbox", { name: "Visibilité du bailleur" });
  await visibility.click();
  await page.keyboard.press("Control+End");
  await page.keyboard.press("Enter");
  await page
    .locator("div")
    .filter({ has: visibility })
    .filter({ has: page.getByRole("toolbar") })
    .last()
    .getByRole("button", { name: "Gras" })
    .click();
  await page.keyboard.type("Logo du bailleur sur tous les supports.");
  await page.getByRole("button", { name: "Enregistrer", exact: true }).click();
  await expect(visibility.locator("strong")).toHaveText("Logo du bailleur sur tous les supports.");
  await page.getByRole("button", { name: "Soumettre pour validation" }).click();
  await page.getByRole("button", { name: "Approuver" }).first().click();
  await page.getByRole("button", { name: "Approuver" }).last().click();
  await expect(page.getByText("Approuvé", { exact: true })).toBeVisible();
  await expect(page.locator("strong", { hasText: "Logo du bailleur" })).toBeVisible();
  const tor = page.waitForEvent("download");
  await page.getByRole("button", { name: "⬇ PDF" }).last().click();
  expect((await tor).suggestedFilename()).toMatch(/\.pdf$/);

  // Exécution sur le terrain
  await page.getByRole("button", { name: "Exécution", exact: true }).click();
  await page.getByRole("button", { name: "+ Nouvelle exécution" }).click();
  // Choix de l'activité par recherche : son numéro suffit.
  await page.getByRole("combobox", { name: "Activité" }).fill("1.1.1");
  await page.getByRole("option").first().click();
  await page.getByLabel("Intitulé (facultatif)").fill("Formation AVEC de Kiwanja");
  await page.getByLabel("Début").fill("2026-03-14");
  await page.getByLabel("Fin").fill("2026-03-16");
  await page.getByLabel("Lieu", { exact: true }).fill("Kiwanja");
  await page.getByLabel("Femmes").fill("22");
  await page.getByLabel("Hommes").fill("14");
  await page
    .getByLabel("Déroulement et écarts constatés")
    .fill("Deux groupes au lieu d'un, faute de salle assez grande.");
  await page.getByRole("button", { name: "Enregistrer", exact: true }).click();
  await page.getByRole("button", { name: /Formation AVEC de Kiwanja/ }).click();

  // Rapport narratif rédigé par l'IA, validé et exporté
  await page.getByRole("button", { name: /Rédiger le rapport avec Trasséo/ }).click();
  await expect(page.getByText("Sources citées")).toBeVisible();
  // Leçon tirée du rapport, retrouvée dans les leçons de toute l'organisation
  await page.getByRole("button", { name: /Ajouter aux leçons apprises/ }).click();
  await page.getByLabel("Leçon", { exact: true }).fill("Vérifier la taille des salles");
  const lesson = page.locator("form").filter({ has: page.getByLabel("Étiquettes") });
  await lesson.getByLabel("Étiquettes").fill("logistique");
  await lesson.getByRole("button", { name: "Enregistrer", exact: true }).click();
  await expect(lesson).toBeHidden();
  await page.getByRole("button", { name: "Soumettre pour validation" }).click();
  await page.getByRole("button", { name: "Approuver" }).first().click();
  await page.getByRole("button", { name: "Approuver" }).last().click();
  await expect(page.getByText("Approuvé").first()).toBeVisible();
  const report = page.waitForEvent("download");
  await page.getByRole("button", { name: "⬇ PDF" }).last().click();
  expect((await report).suggestedFilename()).toMatch(/\.pdf$/);

  await page.getByRole("link", { name: "Leçons apprises" }).click();
  await expect(page.getByText("Vérifier la taille des salles")).toBeVisible();
  await page.getByRole("link", { name: "E2E-01", exact: true }).click();

  // Plaintes et retours : classement proposé par l'IA, puis saisie sans réseau
  await page.getByRole("button", { name: "Plaintes et retours", exact: true }).click();
  await page.getByRole("button", { name: "+ Enregistrer un retour" }).click();
  await page
    .getByLabel("Ce qui a été dit")
    .fill("Le relais demande de l'argent pour inscrire les familles sur la liste.");
  await page.getByRole("button", { name: /Suggérer le type avec Trasséo/ }).click();
  await expect(page.getByLabel("Type")).toHaveValue("fraud");
  await page.getByRole("button", { name: "Enregistrer", exact: true }).click();
  await expect(page.getByText("Retour enregistré.")).toBeVisible();

  await page.context().setOffline(true);
  await page.getByRole("button", { name: "+ Enregistrer un retour" }).click();
  await page.getByLabel("Ce qui a été dit").fill("Les séances commencent trop tard.");
  await page.getByRole("button", { name: "Enregistrer", exact: true }).click();
  await expect(page.getByText("1 retour en attente d'envoi.")).toBeVisible();
  await page.context().setOffline(false);
  await page.evaluate("window.dispatchEvent(new Event('online'))");
  await expect(page.getByText("1 retour en attente d'envoi.")).toBeHidden();
  await expect(page.getByText("Les séances commencent trop tard.")).toBeVisible();

  // Formulaire de collecte : conception, publication, réponse sans réseau puis synthèse
  await page.getByRole("button", { name: "Formulaires", exact: true }).click();
  await page.getByRole("button", { name: "+ Nouveau formulaire" }).click();
  await page.getByLabel("Titre du formulaire").fill("Suivi post-distribution");
  await page.getByLabel("Libellé").fill("Kit reçu complet ?");
  await page.getByLabel("Type de réponse").selectOption("yesno");
  await page.getByRole("button", { name: "+ Ajouter une question" }).click();
  await page.getByLabel("Libellé").nth(1).fill("Articles utilisés");
  await page.getByLabel("Type de réponse").nth(1).selectOption("multiselect");
  await page.getByLabel("Choix possibles (un par ligne)").fill("Savon\nBâche\nJerrican");
  await page.getByRole("button", { name: "Enregistrer", exact: true }).click();
  await page.getByRole("button", { name: "Publier" }).click();
  await expect(page.getByText("Publié")).toBeVisible();

  await page.context().setOffline(true);
  await page.getByRole("button", { name: "Saisir une réponse" }).click();
  await page.getByLabel("Oui").check();
  await page.getByLabel("Savon").check();
  await page.getByLabel("Jerrican").check();
  await page.getByRole("button", { name: "Enregistrer la réponse" }).click();
  await expect(page.getByText("1 réponse(s) de formulaire en attente d'envoi.")).toBeVisible();
  await page.context().setOffline(false);
  await page.evaluate("window.dispatchEvent(new Event('online'))");
  await expect(page.getByText("1 réponse(s) de formulaire en attente d'envoi.")).toBeHidden();
  await expect(page.getByRole("heading", { name: "Synthèse" })).toBeVisible();
  await expect(page.getByRole("cell", { name: "Savon, Jerrican" })).toBeVisible();

  // Chronogramme : l'activité exécutée renvoie à ses indicateurs
  await page.getByRole("button", { name: "Chronogramme", exact: true }).click();
  await page.getByRole("button", { name: /^A1\.1\.1 Former les membres des AVEC, / }).click();
  const panel = page.getByRole("dialog");
  await expect(panel.getByText("Indicateurs liés")).toBeVisible();
  await expect(panel.getByText("Nombre de membres d'AVEC formés")).toBeVisible();
  await page.keyboard.press("Escape");

  // Tableau de bord : l'activité réalisée et les 36 personnes atteintes
  await page.getByRole("button", { name: "Tableau de bord" }).click();
  await expect(page.getByText("Suivi par activité")).toBeVisible();
  // Fiche du projet, sur cette seule page : dates complétées depuis le document
  await expect(page.getByText(/janv\. 2026/).first()).toBeVisible();
  await expect(page.getByText("36", { exact: true })).toBeVisible();
  // Une activité du tableau de bord ouvre sa fiche.
  await page
    .getByRole("link", { name: /Former les membres des AVEC/ })
    .first()
    .click();
  await expect(page.getByRole("dialog").getByText("Indicateurs liés")).toBeVisible();
  await page.keyboard.press("Escape");
  await page.getByRole("button", { name: "Tableau de bord" }).click();
  const logframe = page.waitForEvent("download");
  await page.getByRole("button", { name: "PDF", exact: true }).first().click();
  expect((await logframe).suggestedFilename()).toBe("cadre-logique-E2E-01.pdf");

  // Consommation IA de l'organisation : extraction, TdR, rapport et classement journalisés
  await page
    .getByRole("navigation", { name: "Menu principal" })
    .getByRole("link", { name: "Organisation" })
    .click();
  await page.getByRole("link", { name: "Abonnement", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "Consommation de l'assistant Trasséo" }),
  ).toBeVisible();
  await expect(page.getByRole("cell", { name: "Extraction du cadre logique" })).toBeVisible();
  await expect(page.getByRole("cell", { name: "Classement des retours" })).toBeVisible();

  expect(errors).toEqual([]);
});
