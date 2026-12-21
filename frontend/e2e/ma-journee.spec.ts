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
  await page
    .getByLabel("Activité liée")
    .selectOption({ label: "A1.1.1 Former 30 AVEC — vous êtes responsable" });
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
