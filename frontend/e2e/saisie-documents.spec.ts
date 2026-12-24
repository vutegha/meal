import { expect, type Page, test } from "@playwright/test";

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

// Le faux modèle des tests cite ce texte (voir backend/tests/fake_llm.py, EVIDENCE_READING).
const report = `Rapport d'activité
Formation des AVEC de Kiwanja, du 10 au 12 mars 2026.
Participants : 32 femmes et 8 hommes.
Deux nouvelles AVEC sont fonctionnelles à l'issue de la formation.
`;

test("exécution : saisie et valeurs d'indicateurs proposées à partir d'un document", async ({
  page,
}) => {
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto("/register");
  await page.getByLabel("Nom complet").fill("Chargée de suivi");
  await page.getByLabel("Nom de votre organisation").fill("ONG preuves");
  await page.getByLabel("Adresse e-mail").fill(`preuves-${Date.now()}@wemeal.org`);
  await page.getByLabel("Mot de passe").fill("motdepasse-e2e");
  await page.getByRole("button", { name: "Créer mon compte" }).click();
  await expect(page.getByRole("heading", { name: "Projets" })).toBeVisible();
  const orgId = /\/orgs\/([^/]+)/.exec(page.url())![1]!;

  const projectId = (
    await api(page, "POST", `/orgs/${orgId}/projects`, {
      code: "AVEC-NK",
      title: "Épargne communautaire au Nord-Kivu",
      start_date: "2026-01-01",
      end_date: "2027-12-31",
    })
  ).id;
  const base = `/orgs/${orgId}/projects/${projectId}`;
  const node = async (level: string, code: string, title: string, parent?: string) =>
    (await api(page, "POST", `${base}/logframe/nodes`, { level, code, title, parent_id: parent }))
      .id;
  const goal = await node("goal", "OG", "Réduire la vulnérabilité des ménages");
  const outcome = await node("outcome", "OS1", "Les ménages épargnent", goal);
  const output = await node("output", "R1.1", "Des AVEC sont fonctionnelles", outcome);
  const activity = await node("activity", "A1.1.1", "Former 30 AVEC", output);
  const { id: indicator } = await api(page, "POST", `${base}/indicators`, {
    node_id: output,
    code: "IR1",
    name: "Nombre d'AVEC fonctionnelles",
    disaggregations: ["Zone", "Âge"],
  });

  await page.goto(`${base}?tab=execution&activity=${activity}`);
  await page.getByLabel(/Charger des documents/).setInputFiles({
    name: "rapport-kiwanja.txt",
    mimeType: "text/plain",
    buffer: Buffer.from(report),
  });
  await page.getByRole("button", { name: /Proposer la saisie/ }).click();
  await expect(page.getByText("Le rapport établit la formation de deux AVEC")).toBeVisible();
  // Citation absente du document : signalée, et pas cochée d'office.
  await expect(page.getByRole("checkbox", { name: /^Lieu/ })).not.toBeChecked();
  await page.getByRole("button", { name: "Reprendre les éléments cochés" }).click();
  await expect(page.getByRole("spinbutton", { name: "Femmes" })).toHaveValue("32");
  await expect(page.getByLabel("Début", { exact: true })).toHaveValue("2026-03-10");
  await expect(page.getByRole("checkbox", { name: /IR1/ })).toBeChecked();
  if (process.env.SHOTS_DIR)
    await page.screenshot({
      path: `${process.env.SHOTS_DIR}/saisie-proposee.png`,
      fullPage: true,
    });
  await page.getByRole("button", { name: "Enregistrer", exact: true }).click();
  await expect(page.getByRole("button", { name: /Formation AVEC de Kiwanja/ })).toBeVisible();

  // Le document est joint comme preuve, et la valeur de l'indicateur est enregistrée.
  await page.getByRole("button", { name: /Formation AVEC de Kiwanja/ }).click();
  await expect(page.getByText("rapport-kiwanja.txt")).toBeVisible();
  await expect(page.getByText(/Rapport de la formation/)).toBeVisible();
  const values = await api(page, "GET", `${base}/indicators/${indicator}/values`);
  expect(values).toContainEqual(
    expect.objectContaining({
      value: "2.0000",
      period_start: "2026-03-10",
      source: "rapport-kiwanja.txt, p. 1",
    }),
  );
});
