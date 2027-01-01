import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createMemoryHistory, RouterProvider } from "@tanstack/react-router";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it, vi } from "vitest";

import { tokenStore } from "@/lib/tokens";
import { createAppRouter } from "@/router";

const core = ["projects", "ai_extraction", "tor", "offline_collection", "reports"];
const team = ["team", "templates", "org_lessons", "audit"];
const plan = (id: string, type: string, monthly: string, annual: string, features: string[]) => ({
  id,
  account_type: type,
  prices: { monthly, annual, credit: "1.50" },
  limits: { projects: 3, members: type === "individual" ? 1 : 15, monthly_credits: 20 },
  features,
});
const catalog = {
  currency: "USD",
  trial_days: 14,
  welcome_credits: 5,
  credit_packs: [10, 50, 200],
  addons: [],
  plans: [
    plan("solo", "individual", "12", "120", core),
    plan("pro", "individual", "29", "290", [...core, "forms"]),
    plan("team", "organization", "59", "590", [...core, ...team]),
    plan("institution", "organization", "249", "2490", [...core, ...team, "messaging"]),
  ],
};
const me = {
  id: "u1",
  email: "awa@example.org",
  full_name: "Awa Diallo",
  is_active: true,
  is_platform_admin: false,
  organizations: [
    {
      id: "org-1",
      name: "Espace de Awa Diallo",
      slug: "espace",
      default_language: "fr",
      created_at: "2026-09-27T10:00:00Z",
      role: "admin",
      account_type: "individual",
      plan: "solo",
      features: core,
    },
  ],
};

const publisher = {
  company_name: "LED Initiatives SARL",
  legal_form: "société à responsabilité limitée de droit congolais",
  share_capital: null,
  head_office: "Kinshasa, République Démocratique du Congo",
  offices: ["Goma, Complexe VISSO", "Bukavu, avenue Kabare"],
  head_office_history: [],
  rccm: "20-B-00343",
  id_nat: "01-932-N59916D",
  tax_number: "A2032445P",
  phones: "+243 992 405 948",
  emails: "info@ledinitiatives.com",
  website: "www.ledinitiatives.com",
  legal_representative: null,
  privacy_contact: null,
  host: null,
  platform_url: "www.traceo.com",
};

const showcase = {
  references: [
    { id: "r1", name: "UCBC", website: "https://ucbc.org", logo_url: "/public/references/r1/logo" },
  ],
  testimonials: [
    {
      id: "t1",
      author_name: "Awa K.",
      role_fr: "Responsable MEAL",
      role_en: "MEAL lead",
      organization: "ONG Espoir",
      quote_fr: "Un outil qui nous fait gagner du temps.",
      quote_en: "",
      photo_url: null,
    },
  ],
};

function setup(path: string, plans: object = catalog) {
  vi.stubGlobal(
    "fetch",
    vi.fn((input: string | Request) => {
      const url = typeof input === "string" ? input : input.url;
      const body = url.endsWith("/billing/plans")
        ? plans
        : url.endsWith("/auth/me")
          ? me
          : url.endsWith("/legal/publisher")
            ? publisher
            : url.endsWith("/public/showcase")
              ? showcase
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

afterEach(() => {
  vi.unstubAllGlobals();
  tokenStore.set(null);
});

it("présente l'application aux visiteurs sur la page d'accueil", async () => {
  setup("/");
  expect(
    await screen.findByRole("heading", { name: /Tout en un seul outil, du projet à la décision/ }),
  ).toBeInTheDocument();
  // « Formules » tant que le catalogue n'est pas chargé (lancement gratuit), puis « Tarifs ».
  expect(screen.getAllByRole("link", { name: /^(Tarifs|Formules)$/ })[0]).toHaveAttribute(
    "href",
    "/tarifs",
  );
});

it("masque prix et paiements pendant le lancement gratuit", async () => {
  const freeCatalog = {
    ...catalog,
    free_launch: true,
    payment_instructions: "",
    plans: catalog.plans.map((p) => ({ ...p, prices: null })),
  };
  const router = setup("/tarifs", freeCatalog);
  const team2 = await screen.findByRole("article", { name: "Équipe" });
  expect(within(team2).getByText("Gratuit")).toBeInTheDocument();
  expect(screen.queryByText("/ mois")).not.toBeInTheDocument();
  expect(screen.queryByRole("radio", { name: /Annuel/ })).not.toBeInTheDocument();
  expect(screen.queryByText(/essai gratuit/)).not.toBeInTheDocument();
  // La page publique est prérendue : la FAQ de l'essai doit être absente, pas seulement cachée.
  expect(screen.queryByText(/à la fin de l'essai/)).not.toBeInTheDocument();
  expect(
    screen.getByRole("heading", { name: /Toutes les formules sont gratuites/ }),
  ).toBeInTheDocument();

  const user = userEvent.setup();
  await user.click(within(team2).getByRole("link", { name: "Choisir Équipe" }));
  expect(router.state.location.search).toEqual({ type: "organization", plan: "team" });
  expect(await screen.findByText(/Gratuit pendant le lancement/)).toBeInTheDocument();
  expect(screen.queryByLabelText("Facturation")).not.toBeInTheDocument();
});

it("montre les organisations de référence et les avis d'experts venus de la base", async () => {
  setup("/");
  expect(await screen.findByRole("img", { name: "UCBC" })).toHaveAttribute(
    "src",
    "/api/v1/public/references/r1/logo",
  );
  expect(screen.getByText("Un outil qui nous fait gagner du temps.")).toBeInTheDocument();
  expect(screen.getByText("Responsable MEAL, ONG Espoir")).toBeInTheDocument();
});

it("affiche les formules selon le cycle et mène à l'inscription", async () => {
  const router = setup("/tarifs");
  const solo = await screen.findByRole("article", { name: "Solo" });
  expect(within(solo).getByText("Compte individuel")).toBeInTheDocument();
  expect(within(solo).getByText("/ mois")).toBeInTheDocument();

  const user = userEvent.setup();
  await user.click(screen.getByRole("radio", { name: /Annuel/ }));
  const team2 = screen.getByRole("article", { name: "Équipe" });
  expect(within(team2).getByText("/ an")).toBeInTheDocument();
  // Les fonctions ne sont listées qu'une fois, dans le tableau comparatif.
  expect(within(team2).queryByText("Membres et rôles")).not.toBeInTheDocument();
  expect(screen.getByRole("rowheader", { name: "Membres et rôles" })).toBeInTheDocument();

  await user.click(within(team2).getByRole("link", { name: "Choisir Équipe" }));
  expect(router.state.location.pathname).toBe("/register");
  expect(router.state.location.search).toEqual({
    type: "organization",
    plan: "team",
    cycle: "annual",
  });
  expect(await screen.findByLabelText("Nom de votre organisation")).toBeInTheDocument();
});

it("dit ce que Trasséo fait des enregistrements et des listes de présence", async () => {
  setup("/confidentialite");
  expect(await screen.findByRole("heading", { name: "Enregistrements audio" })).toBeInTheDocument();
  expect(screen.getByText(/sauf si un membre en charge une/)).toBeInTheDocument();
});

it("ne demande pas de nom d'organisation pour un compte individuel", async () => {
  setup("/register?type=individual");
  expect(await screen.findByLabelText("Nom complet")).toBeInTheDocument();
  expect(screen.queryByLabelText("Nom de votre organisation")).not.toBeInTheDocument();
  expect(screen.getByRole("radio", { name: /Individuel/ })).toBeChecked();
});

it("réserve les membres aux formules qui les ouvrent", async () => {
  tokenStore.set({ access_token: "a", refresh_token: "r" });
  setup("/orgs/org-1/members");
  expect(await screen.findByRole("heading", { name: "Membres et rôles" })).toBeInTheDocument();
  expect(await screen.findByText("Formule Équipe")).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "Voir les formules" })).toHaveAttribute(
    "href",
    "/orgs/org-1/billing",
  );
  const nav = screen.getByRole("navigation", { name: "Menu principal" });
  expect(within(nav).queryByRole("link", { name: "Modèles" })).not.toBeInTheDocument();
  expect(within(nav).getByRole("link", { name: "Organisation" })).toBeInTheDocument();
  // L'abonnement est un onglet de l'espace « Organisation ».
  expect(screen.getByRole("link", { name: "Abonnement" })).toBeInTheDocument();
});

it("compare les fonctions de chaque formule", async () => {
  setup("/tarifs");
  const row = (await screen.findByRole("rowheader", { name: /SMS et WhatsApp/ })).closest("tr")!;
  const cells = within(row).getAllByRole("cell");
  expect(cells.map((c) => c.firstElementChild?.getAttribute("aria-label"))).toEqual([
    "Non inclus",
    "Non inclus",
    "Non inclus",
    "Inclus",
  ]);
});

it("publie les mentions légales de l'éditeur et les relie depuis le pied de page", async () => {
  const router = setup("/");
  const user = userEvent.setup();
  await user.click(await screen.findByRole("link", { name: "Mentions légales" }));
  expect(router.state.location.pathname).toBe("/mentions-legales");
  expect(await screen.findByRole("heading", { name: "Mentions légales" })).toBeInTheDocument();
  expect(screen.getAllByText(/LED Initiatives SARL/).length).toBeGreaterThan(0);
  // Identité et bureaux viennent du back-office.
  expect(screen.getByText(/bureau : Goma, Complexe VISSO/)).toBeInTheDocument();
  expect(screen.getByText(/bureau : Bukavu, avenue Kabare/)).toBeInTheDocument();
  expect(screen.getByText("[capital social à compléter]")).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "www.traceo.com" })).toHaveAttribute(
    "href",
    "https://www.traceo.com",
  );
  expect(screen.getByRole("link", { name: "LED Initiatives" })).toHaveAttribute(
    "href",
    "https://www.ledinitiatives.com",
  );
  // Les informations encore manquantes restent visibles comme telles.
  expect(document.querySelectorAll("mark[data-placeholder]").length).toBeGreaterThan(0);
});

it("affiche les conditions générales et la licence, liées depuis l'inscription", async () => {
  const router = setup("/register");
  const user = userEvent.setup();
  await user.click(await screen.findByRole("link", { name: "conditions générales d'utilisation" }));
  expect(router.state.location.pathname).toBe("/conditions-generales");
  expect(
    await screen.findByRole("heading", { name: "Conditions générales d'utilisation" }),
  ).toBeInTheDocument();
  expect(
    screen.getByRole("heading", { name: "5. Essai, formules et paiement" }),
  ).toBeInTheDocument();

  await user.click(screen.getAllByRole("link", { name: "licence d'utilisation" })[0]);
  expect(router.state.location.pathname).toBe("/licence");
  expect(
    await screen.findByRole("heading", { name: "Licence d'utilisation du logiciel Trasséo" }),
  ).toBeInTheDocument();
});

it("présente les services de conseil et envoie une demande de devis", async () => {
  const router = setup("/");
  const user = userEvent.setup();
  expect(
    await screen.findByRole("heading", { name: "Besoin d'un appui d'experts ?" }),
  ).toBeInTheDocument();
  await user.click(screen.getAllByRole("link", { name: "Services" })[0]);
  expect(router.state.location.pathname).toBe("/services");
  const impact = await screen.findByRole("article", { name: "Études d'impact" });
  expect(within(impact).getByText(/Enquêtes ménages/)).toBeInTheDocument();
  for (const name of ["Rédaction de projets", "Évaluations", "Accompagnement au changement"])
    expect(screen.getByRole("article", { name })).toBeInTheDocument();

  // « Demander ce service » préremplit le formulaire.
  await user.click(within(impact).getByRole("link", { name: /Demander ce service/ }));
  expect(router.state.location.search).toEqual({ service: "impact_study" });
  expect(await screen.findByLabelText("Service souhaité")).toHaveValue("impact_study");

  await user.type(screen.getByLabelText("Nom complet"), "Awa Kahindo");
  await user.type(screen.getByLabelText("E-mail"), "awa@espoir.org");
  await user.type(screen.getByLabelText("Votre besoin"), "Étude d'impact d'un projet WASH à Goma.");
  await user.click(screen.getByRole("checkbox"));
  await user.click(screen.getByRole("button", { name: "Envoyer la demande" }));
  expect(await screen.findByText("Merci, votre demande est bien envoyée.")).toBeInTheDocument();

  const calls = vi.mocked(fetch).mock.calls.map(([input]) => input as Request);
  const sent = calls.find((r) => typeof r !== "string" && r.url.endsWith("/service-requests"));
  expect(sent?.method).toBe("POST");
  expect(await sent?.json()).toMatchObject({
    service: "impact_study",
    full_name: "Awa Kahindo",
    email: "awa@espoir.org",
    consent: true,
    website: "",
    language: "fr",
  });
});
