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

test("projet ouvert : les pages de l'espace s'y limitent, le tableau de bord garde tout", async ({
  page,
}) => {
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto("/register");
  await page.getByLabel("Nom complet").fill("Serge Agent");
  await page.getByLabel("Nom de votre organisation").fill("ONG projets");
  await page.getByLabel("Adresse e-mail").fill(`ouvert-${Date.now()}@wemeal.org`);
  await page.getByLabel("Mot de passe").fill("motdepasse-e2e");
  await page.getByRole("button", { name: "Créer mon compte" }).click();
  await expect(page.getByRole("heading", { name: "Projets" })).toBeVisible();
  const orgId = /\/orgs\/([^/]+)/.exec(page.url())![1]!;
  const me = (await api(page, "GET", "/auth/me")).id;

  const ids: string[] = [];
  for (const [code, title] of [
    ["RES-NK", "Résilience communautaire au Nord-Kivu"],
    ["EDU-SK", "Éducation de base au Sud-Kivu"],
  ]) {
    const projectId = (
      await api(page, "POST", `/orgs/${orgId}/projects`, {
        code,
        title,
        start_date: "2026-01-01",
        end_date: "2027-12-31",
      })
    ).id;
    ids.push(projectId);
    const base = `/orgs/${orgId}/projects/${projectId}`;
    const node = async (level: string, c: string, t: string, parent?: string) =>
      (
        await api(page, "POST", `${base}/logframe/nodes`, {
          level,
          code: c,
          title: t,
          parent_id: parent,
        })
      ).id;
    const goal = await node("goal", "OG", "Objectif général");
    const outcome = await node("outcome", "OS1", "Objectif spécifique", goal);
    const output = await node("output", "R1.1", "Résultat", outcome);
    const activity = await node("activity", "A1.1.1", `Activité de ${code}`, output);
    await api(page, "PATCH", `${base}/logframe/nodes/${activity}`, { responsible_id: me });
    await api(page, "POST", `/orgs/${orgId}/my-day/tasks`, {
      project_id: projectId,
      activity_id: activity,
      title: `Tâche de ${code}`,
    });
  }

  // Sans projet ouvert : les tâches des deux projets.
  await page.goto(`/orgs/${orgId}/ma-journee`);
  await expect(page.getByText("Mes tâches (2)")).toBeVisible();

  // On ouvre RES-NK : Ma journée ne montre plus que lui, le menu le rappelle.
  await page.goto(`/orgs/${orgId}/projects/${ids[0]}`);
  await expect(
    page.getByRole("heading", { name: "Résilience communautaire au Nord-Kivu" }),
  ).toBeVisible();
  await page.getByRole("link", { name: "Ma journée" }).first().click();
  await expect(page.getByText("Affiché pour le projet ouvert")).toBeVisible();
  await expect(page.getByText("Mes tâches (1)")).toBeVisible();
  await expect(page.getByText("Tâche de EDU-SK")).toHaveCount(0);
  await page.getByRole("button", { name: "Me donner une tâche" }).click();
  await expect(page.locator("select").first()).toContainText("RES-NK");
  await expect(page.locator("select").first()).not.toContainText("EDU-SK");
  await shot(page, "5-projet-ouvert-ma-journee");

  // Le tableau de bord garde tous les projets, avec un raccourci vers le projet ouvert.
  await page.getByRole("link", { name: "Tableau de bord" }).first().click();
  await expect(page.getByRole("button", { name: "Voir seulement RES-NK" })).toBeVisible();
  await shot(page, "6-tableau-de-bord-tous-les-projets");
  await page.getByRole("button", { name: "Voir seulement RES-NK" }).click();
  await expect(page.getByLabel("Projet", { exact: true })).toHaveValue(ids[0]!);
  await shot(page, "7-tableau-de-bord-filtre-projet");

  // « Voir tous les projets » referme le projet.
  await page.getByRole("link", { name: "Ma journée" }).first().click();
  await page.getByRole("button", { name: "Voir tous les projets" }).click();
  await expect(page.getByText("Mes tâches (2)")).toBeVisible();
});

test("Ma journée : se donner une tâche liée à une activité", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto("/register");
  await page.getByLabel("Nom complet").fill("Serge Agent");
  await page.getByLabel("Nom de votre organisation").fill("ONG journée");
  await page.getByLabel("Adresse e-mail").fill(`journee-${Date.now()}@wemeal.org`);
  await page.getByLabel("Mot de passe").fill("motdepasse-e2e");
  await page.getByRole("button", { name: "Créer mon compte" }).click();
  await expect(page.getByRole("heading", { name: "Projets" })).toBeVisible();
  const orgId = /\/orgs\/([^/]+)/.exec(page.url())![1]!;
  const me = (await api(page, "GET", "/auth/me")).id;

  const projectId = (
    await api(page, "POST", `/orgs/${orgId}/projects`, {
      code: "RES-NK",
      title: "Résilience communautaire au Nord-Kivu",
      start_date: "2026-01-01",
      end_date: "2027-12-31",
    })
  ).id;
  const base = `/orgs/${orgId}/projects/${projectId}`;
  const node = async (level: string, code: string, title: string, parent?: string) =>
    (await api(page, "POST", `${base}/logframe/nodes`, { level, code, title, parent_id: parent }))
      .id;
  const goal = await node("goal", "OG", "Réduire la vulnérabilité des ménages");
  const outcome = await node("outcome", "OS1", "Les ménages diversifient leurs revenus", goal);
  const output = await node("output", "R1.1", "Des AVEC sont fonctionnelles", outcome);
  for (const [code, title, mine] of [
    ["A1.1.1", "Former 30 AVEC", true],
    ["A1.1.2", "Distribuer les kits AVEC", false],
  ] as const) {
    const activity = await node("activity", code, title, output);
    await api(page, "PATCH", `${base}/logframe/nodes/${activity}`, {
      planned_start: "2027-01-11",
      planned_end: "2027-03-31",
      responsible_id: mine ? me : null,
    });
  }

  await page.goto(`/orgs/${orgId}/ma-journee`);
  await page.getByRole("button", { name: "Me donner une tâche" }).click();
  await page.getByRole("combobox", { name: "Activité liée" }).fill("former");
  await page
    .getByRole("option", { name: /A1\.1\.1\s*Former 30 AVEC — vous êtes responsable/ })
    .click();
  await page
    .getByLabel("Tâche", { exact: true })
    .fill("Préparer les listes de présence de la formation");
  await page.getByLabel("Échéance").fill("2027-01-08");
  await expect(page.getByText("Activité prévue du")).toBeVisible();
  await shot(page, "1-me-donner-une-tache");
  await page.getByRole("button", { name: "Ajouter à ma journée" }).click();
  await expect(page.getByText("Mes tâches (1)")).toBeVisible();
  await shot(page, "2-mes-taches");

  // Elle figure aussi dans l'onglet « Tâches » du projet.
  await page.goto(`/orgs/${orgId}/projects/${projectId}?tab=tasks`);
  await expect(page.getByText("Préparer les listes de présence de la formation")).toBeVisible();
  await shot(page, "3-onglet-taches-du-projet");

  // Mobile.
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto(`/orgs/${orgId}/ma-journee`);
  await expect(page.getByText("Mes tâches (1)")).toBeVisible();
  await page.getByRole("button", { name: "Me donner une tâche" }).click();
  await expect(page.getByLabel("Activité liée")).toBeVisible();
  await shot(page, "4-mobile");
});

test("Ma journée : « Ouvrir » ouvre la fiche de l'activité", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto("/register");
  await page.getByLabel("Nom complet").fill("Serge Agent");
  await page.getByLabel("Nom de votre organisation").fill("ONG ouvrir");
  await page.getByLabel("Adresse e-mail").fill(`ouvrir-${Date.now()}@wemeal.org`);
  await page.getByLabel("Mot de passe").fill("motdepasse-e2e");
  await page.getByRole("button", { name: "Créer mon compte" }).click();
  await expect(page.getByRole("heading", { name: "Projets" })).toBeVisible();
  const orgId = /\/orgs\/([^/]+)/.exec(page.url())![1]!;
  const me = (await api(page, "GET", "/auth/me")).id;
  const projectId = (
    await api(page, "POST", `/orgs/${orgId}/projects`, {
      code: "OUV",
      title: "Projet ouvrir",
      start_date: "2025-01-01",
      end_date: "2027-12-31",
    })
  ).id;
  const base = `/orgs/${orgId}/projects/${projectId}`;
  const node = async (level: string, code: string, title: string, parent?: string) =>
    (await api(page, "POST", `${base}/logframe/nodes`, { level, code, title, parent_id: parent }))
      .id;
  const goal = await node("goal", "OG", "Réduire la vulnérabilité");
  const outcome = await node("outcome", "OS1", "Les ménages épargnent", goal);
  const output = await node("output", "R1", "Des AVEC sont fonctionnelles", outcome);
  const activity = (
    await api(page, "POST", `${base}/logframe/nodes`, {
      level: "activity",
      code: "A1.1",
      title: "Former les comités AVEC",
      parent_id: output,
    })
  ).id;
  // Activité dont la fin est passée : elle figure en retard dans Ma journée.
  await api(page, "PATCH", `${base}/logframe/nodes/${activity}`, {
    planned_start: "2025-03-01",
    planned_end: "2025-03-31",
    responsible_id: me,
  });

  await page.goto(`/orgs/${orgId}/ma-journee`);
  await page
    .getByRole("listitem")
    .filter({ hasText: "Former les comités AVEC" })
    .getByRole("link", { name: "Ouvrir" })
    .click();
  const panel = page.getByRole("dialog", { name: "Former les comités AVEC" });
  await expect(panel).toBeVisible();
  expect(page.url()).toContain(`activity=${activity}`);
  await shot(page, "5-ouvrir-activite");
  await panel.getByRole("button", { name: "Fermer" }).first().click();
  await expect(panel).toBeHidden();
  expect(page.url()).not.toContain("activity=");
});

test("Tâches : la fiche d'une tâche montre ses détails et ses commentaires", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 900 });
  await page.goto("/register");
  await page.getByLabel("Nom complet").fill("Serge Agent");
  await page.getByLabel("Nom de votre organisation").fill("ONG commentaires");
  await page.getByLabel("Adresse e-mail").fill(`commentaires-${Date.now()}@wemeal.org`);
  await page.getByLabel("Mot de passe").fill("motdepasse-e2e");
  await page.getByRole("button", { name: "Créer mon compte" }).click();
  await expect(page.getByRole("heading", { name: "Projets" })).toBeVisible();
  const orgId = /\/orgs\/([^/]+)/.exec(page.url())![1]!;
  const me = (await api(page, "GET", "/auth/me")).id;
  const projectId = (
    await api(page, "POST", `/orgs/${orgId}/projects`, {
      code: "COM",
      title: "Projet commentaires",
      start_date: "2026-01-01",
      end_date: "2027-12-31",
    })
  ).id;
  await api(page, "POST", `/orgs/${orgId}/projects/${projectId}/tasks`, {
    title: "Préparer les listes de présence",
    assignee_id: me,
    due_on: "2027-01-08",
  });

  await page.goto(`/orgs/${orgId}/projects/${projectId}?tab=tasks`);
  await page.getByRole("button", { name: "Préparer les listes de présence" }).click();
  const panel = page.getByRole("dialog", { name: "Préparer les listes de présence" });
  await expect(panel.getByText("Aucun commentaire pour l'instant.")).toBeVisible();
  await panel.getByLabel("Votre commentaire").fill("Les listes sont prêtes à 80 %.");
  await panel.getByRole("button", { name: "Commenter" }).click();
  await expect(panel.getByText("Les listes sont prêtes à 80 %.")).toBeVisible();
  await shot(page, "6-fiche-tache-commentaires");
  await panel.getByRole("button", { name: "Fermer" }).first().click();
  await expect(page.getByRole("button", { name: "1 commentaire" })).toBeVisible();

  // Depuis Ma journée : la même fiche, avec le projet.
  await page.goto(`/orgs/${orgId}/ma-journee`);
  await page.getByRole("button", { name: "1 commentaire" }).click();
  await expect(
    page
      .getByRole("dialog", { name: "Préparer les listes de présence" })
      .getByText("COM · Projet commentaires"),
  ).toBeVisible();
  await shot(page, "7-fiche-tache-ma-journee");
});
