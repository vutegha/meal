import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createMemoryHistory, RouterProvider } from "@tanstack/react-router";
import { render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";

import type { Role } from "@/lib/api";
import { tokenStore } from "@/lib/tokens";
import { createAppRouter } from "@/router";

const features = ["projects", "team", "templates", "org_lessons", "forms", "periodic_reports"];
const project = {
  id: "p1",
  organization_id: "org-1",
  code: "RES-NK-01",
  title: "Résilience des ménages",
  donor: "Bailleur",
  currency: "USD",
  start_date: null,
  end_date: null,
  zones: [],
  status: "active",
  created_at: "2026-09-27T10:00:00Z",
};

function setup(role: Role, path: string) {
  tokenStore.set({ access_token: "a", refresh_token: "r" });
  const me = {
    id: "u1",
    email: "amani@example.org",
    full_name: "Amani Kahindo",
    is_active: true,
    is_platform_admin: false,
    must_change_password: false,
    totp_enabled: false,
    mfa_recommended: false,
    organizations: [
      {
        id: "org-1",
        name: "ONG Démo Kivu",
        slug: "kivu",
        default_language: "fr",
        created_at: "2026-09-27T10:00:00Z",
        role,
        account_type: "organization",
        plan: "team",
        features,
        subscription_status: "active",
      },
    ],
  };
  vi.stubGlobal(
    "fetch",
    vi.fn((input: string | Request) => {
      const url = typeof input === "string" ? input : input.url;
      const body = url.endsWith("/auth/me")
        ? me
        : url.endsWith("/projects/p1")
          ? project
          : url.endsWith("/projects")
            ? [project]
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
  return router;
}

const menu = async () => {
  const nav = await screen.findByRole("navigation", { name: "Menu principal" });
  return within(nav)
    .getAllByRole("link")
    .map((link) => link.textContent);
};

afterEach(() => {
  vi.unstubAllGlobals();
  tokenStore.set(null);
});

it("montre tout le menu à l'administrateur, regroupé par usage", async () => {
  setup("admin", "/orgs/org-1");
  expect(await menu()).toEqual([
    "Ma journée",
    "Discussion",
    "Engagements",
    "Timesheet",
    "Projets",
    "Tableau de bord",
    "Leçons apprises",
    "Rédaction ProDocOption",
    "Organisation",
  ]);
});

it("réunit sous « Organisation » le profil, l'équipe et les réglages de l'espace", async () => {
  setup("admin", "/orgs/org-1/members");
  const tabs = await screen.findByRole("navigation", { name: "Organisation ONG Démo Kivu" });
  expect(
    within(tabs)
      .getAllByRole("link")
      .map((link) => link.textContent),
  ).toEqual([
    "Profil",
    "Équipe",
    "Modèles",
    "Messagerie",
    "Réglages",
    "Abonnement",
    "Données personnelles",
    "Journal",
  ]);
  expect(within(tabs).getByRole("link", { name: "Équipe" })).toHaveAttribute(
    "aria-current",
    "page",
  );
  const nav = await screen.findByRole("navigation", { name: "Menu principal" });
  expect(within(nav).getByRole("link", { name: "Organisation" })).toHaveAttribute(
    "aria-current",
    "page",
  );
});

it("envoie l'agent de terrain sur ses saisies, sans les pages de gestion", async () => {
  const router = setup("field_agent", "/orgs/org-1");
  await waitFor(() => expect(router.state.location.pathname).toBe("/orgs/org-1/saisies"));
  expect(await screen.findByRole("heading", { name: "Bonjour Amani" })).toBeInTheDocument();
  expect(await menu()).toEqual([
    "Ma journée",
    "Mes saisies",
    "Discussion",
    "Engagements",
    "Timesheet",
    "Projetslecture",
    "Organisation",
  ]);
  expect(await screen.findByRole("link", { name: "Enregistrer une plainte" })).toBeInTheDocument();
});

it("explique une page de gestion ouverte par son adresse", async () => {
  setup("viewer", "/orgs/org-1/billing");
  expect(
    await screen.findByRole("heading", { name: "Cette page n'est pas prévue pour votre rôle" }),
  ).toBeInTheDocument();
  expect(screen.getByText(/géré par l'administrateur de l'organisation/)).toBeInTheDocument();
});

it("ne montre à la finance que les onglets du projet qui la concernent", async () => {
  setup("finance", "/orgs/org-1/projects/p1?tab=feedback");
  const tabs = await screen.findByRole("navigation", { name: "Résilience des ménages" });
  const labels = within(tabs)
    .getAllByRole("button")
    .map((b) => b.textContent);
  expect(labels).toEqual([
    "Tableau de bord",
    "Tâches",
    "Cadre logique",
    "Chronogramme",
    "Plan de suivi-évaluation",
    "Budget",
    "TdR",
    "Exécutionsaisie",
    "Rapports",
    "Timesheet",
  ]);
  // Plaintes et retours : pas pour ce rôle, même par l'adresse.
  expect(
    await screen.findByRole("heading", { name: "Cette page n'est pas prévue pour votre rôle" }),
  ).toBeInTheDocument();
});
