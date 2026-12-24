import { expect, type Page, test } from "@playwright/test";

// Captures d'écran pour la relecture, seulement quand SHOTS_DIR est donné.
// La fiche défile jusqu'aux enregistrements avant la capture.
const shot = async (page: Page, name: string) => {
  if (!process.env.SHOTS_DIR) return;
  await page
    .getByRole("heading", { name: "Enregistrements audio" })
    .evaluate((heading) => heading.scrollIntoView({ block: "start" }));
  await page.screenshot({ path: `${process.env.SHOTS_DIR}/${name}.png` });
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

// En-tête WebM : reconnu comme un enregistrement audio (le transcripteur des tests ne le lit pas).
const webm = Buffer.concat([Buffer.from([0x1a, 0x45, 0xdf, 0xa3]), Buffer.alloc(2048)]);

test("fiche de l'activité : enregistrement audio transcrit puis analysé par Trasséo", async ({
  page,
}) => {
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto("/register");
  await page.getByLabel("Nom complet").fill("Animatrice AVEC");
  await page.getByLabel("Nom de votre organisation").fill("ONG audio");
  await page.getByLabel("Adresse e-mail").fill(`audio-${Date.now()}@wemeal.org`);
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
  await api(page, "PATCH", `${base}/logframe/nodes/${activity}`, {
    planned_start: "2026-03-01",
    planned_end: "2026-05-31",
  });
  await api(page, "POST", `${base}/indicators`, {
    node_id: output,
    code: "IR1",
    name: "Nombre d'AVEC fonctionnelles",
  });

  await page.goto(`${base}?tab=schedule`);
  await page
    .getByRole("button", { name: /^A1\.1\.1 Former 30 AVEC/ })
    .first()
    .click();
  const sheet = page.getByRole("dialog");
  await expect(sheet.getByRole("heading", { name: "Enregistrements audio" })).toBeVisible();
  await sheet.getByRole("button", { name: "Nouvel enregistrement" }).click();
  await expect(sheet.getByRole("button", { name: "Enregistrer", exact: true })).toBeVisible();
  await sheet.locator('input[type="file"]').setInputFiles({
    name: "reunion-lancement.webm",
    mimeType: "audio/webm",
    buffer: webm,
  });
  await sheet.getByLabel("Titre").fill("Réunion de lancement des AVEC");
  await sheet.getByLabel("Date de l'enregistrement").fill("2026-03-10");
  await sheet.getByLabel(/ont donné leur accord/).check();
  await shot(page, "1-nouvel-enregistrement");
  await sheet.getByRole("button", { name: "Enregistrer et transcrire" }).click();

  // Transcrit puis analysé : l'analyse s'ouvre, liée à l'activité et à ses indicateurs.
  await expect(sheet.getByText("Compte rendu prêt")).toBeVisible();
  await expect(sheet.getByRole("heading", { name: "Objet de la rencontre" })).toBeVisible();
  await shot(page, "2-compte-rendu");
  await sheet.getByRole("tab", { name: "Analyse" }).click();
  await expect(
    sheet.getByText(/Réunion de lancement des AVEC avec 32 participantes/),
  ).toBeVisible();
  await expect(sheet.getByText(/IR1 Nombre d'AVEC fonctionnelles/).first()).toBeVisible();
  await sheet.getByRole("button", { name: "Créer la tâche" }).click();
  await expect(sheet.getByText("Tâche créée")).toBeVisible();
  await shot(page, "3-analyse");

  await sheet.getByRole("tab", { name: "Transcription" }).click();
  await expect(sheet.getByRole("button", { name: "Écouter à partir de 00:04" })).toBeVisible();
  await sheet.getByRole("searchbox").fill("samedi");
  await expect(sheet.getByText(/réunions aient lieu le/)).toBeVisible();
  await expect(sheet.getByText(/32 participantes aujourd'hui/)).toHaveCount(0);
  await sheet.getByRole("searchbox").fill("");
  await shot(page, "4-transcription");

  // Compte rendu relu : validé, et l'audio effacé pour de bon.
  await sheet.getByRole("tab", { name: "Compte rendu" }).click();
  page.once("dialog", (dialog) => void dialog.accept());
  await sheet.getByRole("button", { name: "Valider le compte rendu" }).click();
  await expect(sheet.getByText(/Audio effacé le/)).toBeVisible();
  await expect(sheet.getByText("Compte rendu validé")).toBeVisible();
  await expect(sheet.locator("audio")).toHaveCount(0);
  await shot(page, "5-valide");

  // La tâche proposée est rattachée à l'activité.
  const tasks = (await page.evaluate(
    async ({ base }) => {
      const tokens = JSON.parse(localStorage.getItem("wemeal.tokens")!) as { access_token: string };
      const response = await fetch(`/api/v1${base}/tasks`, {
        headers: { Authorization: `Bearer ${tokens.access_token}` },
      });
      return response.json();
    },
    { base },
  )) as { title: string; activity_id: string }[];
  expect(tasks).toContainEqual(
    expect.objectContaining({ title: "Acheter les kits AVEC", activity_id: activity }),
  );
});
