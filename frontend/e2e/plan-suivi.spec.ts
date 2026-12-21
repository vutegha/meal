import { expect, type Page, test } from "@playwright/test";

// Captures d'écran pour la relecture, seulement quand SHOTS_DIR est donné.
const shot = async (page: Page, name: string) => {
  if (process.env.SHOTS_DIR)
    await page.screenshot({ path: `${process.env.SHOTS_DIR}/${name}.png`, fullPage: true });
};

// Appel direct à l'API avec la session ouverte dans la page (préparation du projet).
async function api(page: Page, method: string, path: string, body?: unknown) {
  const result = await page.evaluate(
    async ({ method, path, body }) => {
      const tokens = JSON.parse(localStorage.getItem("wemeal.tokens")!) as { access_token: string };
      const response = await fetch(`/api/v1${path}`, {
        method,
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${tokens.access_token}`,
        },
        body: body === undefined ? undefined : JSON.stringify(body),
      });
      return { status: response.status, json: (await response.json()) as Record<string, string> };
    },
    { method, path, body },
  );
  expect(result.status, JSON.stringify(result.json)).toBeLessThan(300);
  return result.json;
}

test("chronogramme validé : Trasséo propose le plan de suivi-évaluation", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto("/register");
  await page.getByLabel("Nom complet").fill("Cheffe de projet");
  await page.getByLabel("Nom de votre organisation").fill("ONG suivi");
  await page.getByLabel("Adresse e-mail").fill(`plan-${Date.now()}@wemeal.org`);
  await page.getByLabel("Mot de passe").fill("motdepasse-e2e");
  await page.getByRole("button", { name: "Créer mon compte" }).click();
  await expect(page.getByRole("heading", { name: "Projets" })).toBeVisible();
  const orgId = /\/orgs\/([^/]+)/.exec(page.url())![1]!;

  const projectId = (
    await api(page, "POST", `/orgs/${orgId}/projects`, {
      code: "RES-NK",
      title: "Résilience communautaire au Nord-Kivu",
      donor: "Union européenne",
      start_date: "2026-01-01",
      end_date: "2027-12-31",
      zones: ["Rutshuru"],
    })
  ).id;
  const base = `/orgs/${orgId}/projects/${projectId}`;
  const node = async (level: string, code: string, title: string, parent?: string) =>
    (await api(page, "POST", `${base}/logframe/nodes`, { level, code, title, parent_id: parent }))
      .id;
  const goal = await node("goal", "OG", "Réduire la vulnérabilité des ménages");
  const outcome = await node("outcome", "OS1", "Les ménages diversifient leurs revenus", goal);
  const output = await node("output", "R1.1", "Des AVEC sont fonctionnelles", outcome);
  for (const [code, title, start, end] of [
    ["A1.1.1", "Former 30 AVEC", "2026-03-01", "2026-05-31"],
    ["A1.1.2", "Distribuer les kits AVEC", "2026-06-01", "2026-07-31"],
  ]) {
    const activity = await node("activity", code!, title!, output);
    await api(page, "PATCH", `${base}/logframe/nodes/${activity}`, {
      planned_start: start,
      planned_end: end,
    });
    // Le budget chiffre la formation en jours : Trasséo en tire sa durée.
    if (code === "A1.1.1")
      await api(page, "POST", `${base}/budget/lines`, {
        label: "Per diem participants",
        activity_id: activity,
        quantity: "30",
        unit: "personne/jour",
        unit_cost: "10",
        frequency: "4",
      });
  }
  await api(page, "POST", `${base}/indicators`, {
    node_id: output,
    code: "IR1",
    name: "Nombre d'AVEC fonctionnelles",
    target: "30",
  });
  await api(page, "POST", `${base}/indicators`, {
    node_id: outcome,
    code: "IOS1",
    name: "% de ménages ayant au moins deux sources de revenus",
    unit: "%",
    baseline: "20",
    target: "60",
    source_of_verification: "Enquête ménages",
    disaggregations: ["sexe du chef de ménage"],
  });

  // Date mal extraite : toute la durée du projet.
  const extracted = await node("activity", "A1.1.3", "Suivre les AVEC", output);
  await api(page, "PATCH", `${base}/logframe/nodes/${extracted}`, {
    planned_start: "2026-01-01",
    planned_end: "2027-12-31",
  });

  // Activité répétée (trimestrielle) saisie en un seul bloc.
  const meeting = await node("activity", "A1.1.4", "Réunion de coordination trimestrielle", output);
  await api(page, "PATCH", `${base}/logframe/nodes/${meeting}`, {
    planned_start: "2026-01-01",
    planned_end: "2027-12-31",
  });

  await page.goto(`/orgs/${orgId}/projects/${projectId}?tab=schedule`);
  await page.getByRole("button", { name: "Évaluer le chronogramme" }).click();
  await expect(page.getByText("Toute la durée du projet")).toBeVisible();
  await expect(page.getByText("Répétée, mais saisie en un seul bloc")).toBeVisible();
  // Projet commencé le 1er janvier 2026 : les activités non démarrées déjà passées sont
  // reprogrammées à partir d'aujourd'hui.
  await expect(page.getByText("En retard : début passé, non démarrée").first()).toBeVisible();
  await expect(page.getByText("Activité répétée : 7 fois, tous les 3 mois.")).toBeVisible();
  await expect(page.getByText(/activités? à revoir/)).toBeVisible();
  await expect(page.getByText(/d'après le budget \(« Per diem participants »\)/)).toBeVisible();
  await shot(page, "0-chronogramme-evalue");
  await page.getByRole("button", { name: /Appliquer \d+ proposition/ }).click();
  await expect(page.getByText(/replanifiée/)).toBeVisible();
  // Une barre par occurrence au chronogramme ; la fiche liste les périodes.
  await expect(page.getByRole("button", { name: /^A1\.1\.4 .*occurrence \d sur 7/ })).toHaveCount(
    7,
  );
  await page.getByRole("button", { name: /^A1\.1\.4 .*occurrence 2 sur 7/ }).click();
  await expect(page.getByText(/^7 périodes :/)).toBeVisible();
  await expect(page.getByLabel("Début de la période 7")).toBeVisible();
  await shot(page, "6-activite-repetee");
  await page.getByRole("button", { name: "Fermer" }).first().click();
  // L'historique garde les dates d'origine de la formation reprogrammée.
  await page
    .getByRole("button", { name: /^A1\.1\.1 Former 30 AVEC/ })
    .first()
    .click();
  await page.getByText(/Historique des dates \(1 changement\)/).click();
  await expect(page.getByText("Reprogrammée avec Trasséo", { exact: false })).toBeVisible();
  await shot(page, "8-historique-reprogrammation");
  await page.getByRole("button", { name: "Fermer" }).first().click();
  const validate = page.getByRole("button", { name: "Valider le chronogramme" });
  await validate.scrollIntoViewIfNeeded();
  await validate.click();
  await expect(page.getByText(/Trasséo vous propose un plan de suivi-évaluation/)).toBeVisible();
  await shot(page, "1-chronogramme-valide");

  await page.getByRole("button", { name: "Voir le plan proposé" }).click();
  await expect(page.getByText("Proposition à relire")).toBeVisible();
  await expect(page.getByRole("textbox", { name: "Étape" }).first()).toBeVisible();
  await shot(page, "2-plan-propose");

  await page.getByRole("button", { name: "Compléter avec Trasséo" }).first().click();
  await page.getByLabel("Consignes pour Trasséo (facultatif)").fill("Enquêtes par téléphone");
  await page.getByRole("button", { name: "Compléter avec Trasséo" }).last().click();
  await expect(page.getByText(/Complété par Trasséo le/)).toBeVisible();
  await expect(page.getByText("Taille de l'échantillon")).toBeVisible();
  await shot(page, "3-plan-complete-par-trasseo");

  await page.getByRole("button", { name: "Valider le plan" }).click();
  await expect(page.getByText(/Plan validé : \d+ fiches? d'indicateurs? complétée/)).toBeVisible();
  await expect(page.getByText("Validé", { exact: true })).toBeVisible();
  await shot(page, "4-plan-valide");
});
