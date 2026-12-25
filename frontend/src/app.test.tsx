import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createMemoryHistory, RouterProvider } from "@tanstack/react-router";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it, vi } from "vitest";

import { tokenStore } from "./lib/tokens";
import { createAppRouter } from "./router";

const me = {
  id: "u1",
  email: "awa@example.org",
  full_name: "Awa Diallo",
  is_active: true,
  organizations: [
    {
      id: "org-1",
      name: "Solidarité Kivu",
      slug: "solidarite-kivu",
      default_language: "fr",
      created_at: "2026-09-27T10:00:00Z",
      role: "admin",
      account_type: "organization",
      plan: "team",
      features: ["projects", "team", "templates", "org_lessons", "audit"],
    },
  ],
};

const project = {
  id: "p1",
  code: "RES-01",
  title: "Résilience des ménages",
  description: "",
  donor: "UE",
  start_date: null,
  end_date: null,
  currency: "USD",
  language: "fr",
  status: "active",
  zones: [],
  target_groups: [],
  created_at: "2026-09-27T10:00:00Z",
};

const logframe = [
  {
    id: "n1",
    parent_id: null,
    level: "goal",
    code: "OG",
    title: "Réduire la vulnérabilité",
    description: "",
    assumptions: "",
    position: 0,
    children: [],
  },
];

const routes: [RegExp, unknown][] = [
  [/\/auth\/login$/, { access_token: "a", refresh_token: "r" }],
  [/\/auth\/me$/, me],
  [/\/projects$/, [project]],
  [/\/projects\/p1$/, project],
  [/\/logframe$/, logframe],
  [
    /\/logframe\/check$/,
    {
      nodes_without_indicator: logframe,
      indicators_without_source: [],
      activities_without_budget: [],
    },
  ],
  [/\/indicators$/, []],
  [/\/team$/, { defined: false, auto_assign: false, members: [] }],
  [/\/my-day$/, { today: "2026-12-05", items: [], snoozed: 0 }],
];

function respond(url: string): Response {
  const body = routes.find(([pattern]) => pattern.test(url))?.[1] ?? [];
  return new Response(JSON.stringify(body), {
    status: 200,
    headers: { "Content-Type": "application/json" },
  });
}

afterEach(() => {
  vi.unstubAllGlobals();
  tokenStore.set(null);
});

it("connecte l'utilisateur ouvre le tableau de bord d'un projet puis son cadre logique", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn((url: string) => Promise.resolve(respond(url))),
  );
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const router = createAppRouter(queryClient, createMemoryHistory({ initialEntries: ["/login"] }));

  render(
    <QueryClientProvider client={queryClient}>
      <RouterProvider router={router} />
    </QueryClientProvider>,
  );

  const user = userEvent.setup();
  await user.type(await screen.findByLabelText("Adresse e-mail"), "awa@example.org");
  await user.type(screen.getByLabelText("Mot de passe"), ["Ruzizi", "Plaine", "2026"].join("-"));
  await user.click(screen.getByRole("button", { name: "Se connecter" }));

  // Un espace qui a des projets s'ouvre sur « Ma journée » ; le menu mène à la liste.
  expect(await screen.findByRole("heading", { name: "Bonjour Awa" })).toBeInTheDocument();
  expect(router.state.location.pathname).toBe("/orgs/org-1/ma-journee");
  await user.click(
    within(screen.getByRole("navigation", { name: "Menu principal" })).getByRole("link", {
      name: "Projets",
    }),
  );
  expect(await screen.findByRole("heading", { name: "Projets" })).toBeInTheDocument();

  await user.click(await screen.findByText("Résilience des ménages"));
  expect(router.state.location.pathname).toBe("/orgs/org-1/projects/p1");
  // La page du projet est chargée à la demande.
  expect(await screen.findByRole("button", { name: "Tableau de bord" })).toHaveAttribute(
    "aria-current",
    "page",
  );
  expect(await screen.findByText(/Rien à afficher pour l'instant/)).toBeInTheDocument();

  // Réglages du projet : sur sa page seulement.
  expect(screen.getByRole("button", { name: "Archiver" })).toBeInTheDocument();

  await user.click(screen.getByRole("button", { name: "Cadre logique" }));
  expect(await screen.findByText("Réduire la vulnérabilité")).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Archiver" })).not.toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Cadre logique" })).toHaveAttribute(
    "aria-current",
    "page",
  );
  expect(await screen.findByText("⚠ Sans indicateur")).toBeInTheDocument();
});
