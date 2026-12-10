import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createMemoryHistory, RouterProvider } from "@tanstack/react-router";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it, vi } from "vitest";

import { currentLanguage, setLanguage, storedLanguage } from "@/i18n";
import { tokenStore } from "@/lib/tokens";
import { createAppRouter } from "@/router";

const me = (language: string | null) => ({
  id: "u1",
  email: "awa@example.org",
  full_name: "Awa Diallo",
  is_active: true,
  is_platform_admin: false,
  language,
  must_change_password: false,
  totp_enabled: false,
  mfa_recommended: false,
  organizations: [
    {
      id: "org-1",
      name: "Kivu",
      slug: "kivu",
      default_language: "fr",
      created_at: "2026-09-27T10:00:00Z",
      role: "admin",
      account_type: "organization",
      plan: "team",
      features: ["projects", "team"],
    },
  ],
});

function setup(path: string, profile = me(null)) {
  const requests: Request[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn((input: string | Request, init?: RequestInit) => {
      const request = new Request(
        new URL(String(input instanceof Request ? input.url : input), "http://localhost"),
        init,
      );
      requests.push(input instanceof Request ? input : request);
      const url = request.url;
      const body = url.endsWith("/auth/me")
        ? request.method === "PATCH"
          ? { ...profile, language: "en" }
          : profile
        : [];
      return Promise.resolve(
        new Response(JSON.stringify(body), { headers: { "Content-Type": "application/json" } }),
      );
    }),
  );
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const router = createAppRouter(queryClient, createMemoryHistory({ initialEntries: [path] }));
  render(
    <QueryClientProvider client={queryClient}>
      <RouterProvider router={router} />
    </QueryClientProvider>,
  );
  return requests;
}

afterEach(async () => {
  vi.unstubAllGlobals();
  tokenStore.set(null);
  await setLanguage("fr");
});

it("passe le site en anglais et retient le choix sur l'appareil", async () => {
  setup("/");
  await screen.findByRole("heading", { name: /Tout en un seul outil, du projet à la décision/ });
  const user = userEvent.setup();
  await user.click(screen.getAllByRole("button", { name: "English" })[0]);
  expect(
    await screen.findByRole("heading", {
      name: /Everything in one tool, from project to decision/,
    }),
  ).toBeInTheDocument();
  expect(currentLanguage()).toBe("en");
  expect(storedLanguage()).toBe("en");
  expect(document.documentElement.lang).toBe("en");
  expect(screen.getAllByRole("button", { name: "English" })[0]).toHaveAttribute(
    "aria-pressed",
    "true",
  );
});

it("enregistre la langue dans le profil et l'envoie à l'API", async () => {
  tokenStore.set({ access_token: "a", refresh_token: "r" });
  const requests = setup("/orgs/org-1/account");
  await screen.findByRole("heading", { name: "Mon compte" });
  const user = userEvent.setup();
  await user.click(screen.getAllByRole("button", { name: "English" })[0]);
  expect(await screen.findByRole("heading", { name: "My account" })).toBeInTheDocument();
  await waitFor(() =>
    expect(requests.some((r) => r.method === "PATCH" && r.url.endsWith("/auth/me"))).toBe(true),
  );
  const patch = requests.find((r) => r.method === "PATCH")!;
  expect(await patch.clone().json()).toEqual({ language: "en" });
  expect(patch.headers.get("Accept-Language")).toBe("en");
});

it("applique la langue enregistrée dans le profil", async () => {
  tokenStore.set({ access_token: "a", refresh_token: "r" });
  setup("/orgs/org-1/account", me("en"));
  expect(await screen.findByRole("heading", { name: "My account" })).toBeInTheDocument();
});

it("swahili : écrans terrain traduits, le reste en français ; portugais replié sur l'anglais", async () => {
  const { default: i18n } = await import("@/i18n");
  await setLanguage("sw");
  expect(i18n.t("fieldHome.allSent")).toBe("Yote yametumwa");
  expect(i18n.t("nav.audit")).toBe("Journal d'audit");
  await setLanguage("pt");
  expect(i18n.t("common.save")).toBe("Guardar");
  expect(i18n.t("nav.audit")).toBe("Audit log");
  await setLanguage("fr");
});
