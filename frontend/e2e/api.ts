import { expect, type Page } from "@playwright/test";

// Appel direct à l'API avec la session ouverte dans la page (préparation du projet).
export async function api(page: Page, method: string, path: string, body?: unknown) {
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
