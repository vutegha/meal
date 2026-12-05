import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createMemoryHistory, RouterProvider } from "@tanstack/react-router";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it, vi } from "vitest";

import { tokenStore } from "@/lib/tokens";
import { createAppRouter } from "@/router";

const org = {
  id: "org-1",
  name: "Opérations",
  slug: "ops",
  default_language: "fr",
  created_at: "2026-09-27T10:00:00Z",
  role: "admin",
  account_type: "organization",
  plan: "team",
  features: ["projects"],
};
const me = (admin: boolean) => ({
  id: "u1",
  email: "ops@wemeal.org",
  full_name: "Ops",
  is_active: true,
  is_platform_admin: admin,
  organizations: [org],
});
const row = {
  organization_id: "org-2",
  organization_name: "ONG Kivu",
  organization_created_at: "2026-10-01T10:00:00Z",
  contact_email: "awa@kivu.org",
  contact_name: "Awa",
  plan: "team",
  account_type: "organization",
  cycle: "monthly",
  status: "expired",
  trial_ends_at: "2026-10-05T10:00:00Z",
  current_period_end: null,
  cancel_at_period_end: false,
  credits: 0,
  members: 4,
  projects: 2,
  credits_used_this_month: 12,
  last_payment_at: null,
  total_paid: "0.00",
};
const list = {
  summary: {
    organizations: 1,
    by_status: { trialing: 0, active: 0, canceled: 0, expired: 1 },
    by_plan: { solo: 0, team: 1, institution: 0 },
    monthly_recurring: "0.00",
    revenue_last_30_days: "0.00",
    currency: "USD",
  },
  items: [row],
};
const payment = {
  id: "pay-1",
  plan: "team",
  cycle: "annual",
  amount: "590.00",
  currency: "USD",
  credits: 0,
  description: "Formule team, 1 an",
  provider: "manual",
  reference: "WM-1A2B3C4D",
  status: "pending",
  method: "bank_transfer",
  receipt_number: null,
  paid_at: null,
  refunded_at: null,
  note: "",
  created_at: "2026-10-13T10:00:00Z",
  organization_id: "org-2",
  organization_name: "ONG Kivu",
  paid_by_email: "awa@kivu.org",
};
const payments = {
  summary: {
    pending: 1,
    pending_amount: "590.00",
    paid_last_30_days: "0.00",
    refunded_last_30_days: "0.00",
    currency: "USD",
  },
  items: [payment],
};
const catalog = {
  currency: "USD",
  trial_days: 14,
  welcome_credits: 5,
  credit_packs: [10],
  addons: [],
  plans: ["solo", "team", "institution"].map((id) => ({
    id,
    account_type: id === "solo" ? "individual" : "organization",
    prices: { monthly: "1", annual: "10", credit: "1" },
    limits: { projects: null, members: null, monthly_credits: 20 },
    features: [],
  })),
};

const requests = {
  counts: { new: 1, in_progress: 0, closed: 0 },
  items: [
    {
      id: "req-1",
      service: "impact_study",
      full_name: "Awa Kahindo",
      organization: "ONG Espoir",
      email: "awa@espoir.org",
      phone: "",
      country: "RDC",
      message: "Étude d'impact d'un projet WASH à Goma.",
      language: "fr",
      status: "new",
      note: "",
      created_at: "2026-12-01T09:00:00Z",
      updated_at: null,
    },
  ],
};

const issuer = {
  company_name: "LED Initiatives SARL",
  head_office: "Kinshasa, République Démocratique du Congo",
  office_address: "Goma, Complexe VISSO",
  platform_url: "www.traceo.com",
};
const invoicingPlatform = {
  issuer: {},
  defaults: issuer,
  effective: issuer,
  has_logo: false,
  head_office_history: [{ address: "Ancienne adresse, Kinshasa", until: "2026-11-30" }],
};
const invoicingOrg = {
  organization_id: "org-2",
  organization_name: "ONG Kivu",
  issuer: {},
  platform: issuer,
  effective: issuer,
  customer: {},
  has_logo: false,
  platform_has_logo: false,
};

const organizationDetail = {
  subscription: row,
  members: [
    {
      user_id: "u9",
      full_name: "Awa Kahindo",
      email: "awa@kivu.org",
      role: "admin",
      joined_at: "2026-10-01T10:00:00Z",
      last_login_at: "2026-12-01T10:00:00Z",
      totp_enabled: false,
      is_active: true,
    },
  ],
  payments: [],
  journal: [
    {
      id: "j1",
      created_at: "2026-12-04T10:00:00Z",
      actor_id: "u1",
      actor_email: "ops@wemeal.org",
      organization_id: "org-2",
      organization_name: "ONG Kivu",
      action: "subscription.admin_updated",
      entity_type: "subscription",
      entity_id: null,
      data: { note: "Virement reçu" },
    },
  ],
};

let patched: { url: string; body: Record<string, unknown> } | null = null;

function setup(admin: boolean, path = "/back-office/abonnements") {
  tokenStore.set({ access_token: "a", refresh_token: "r" });
  patched = null;
  const fetch = vi.fn(async (input: string | Request) => {
    const url = typeof input === "string" ? input : input.url;
    let body: unknown = [];
    if (url.endsWith("/auth/me")) body = me(admin);
    else if (url.endsWith("/billing/plans")) body = catalog;
    else if (url.includes("/admin/organizations/")) {
      if (typeof input !== "string" && input.method === "POST") {
        patched = { url, body: (await input.json()) as Record<string, unknown> };
        body = { ...row, suspended_at: "2026-12-05T09:00:00Z" };
      } else body = organizationDetail;
    } else if (url.includes("/confirm")) {
      patched = { url, body: (await (input as Request).json()) as Record<string, unknown> };
      body = { ...payment, status: "paid", receipt_number: "WM-2026-000007" };
    } else if (url.includes("/admin/payments")) body = payments;
    else if (typeof input !== "string" && input.method === "PATCH") {
      const changes = (await input.json()) as Record<string, unknown>;
      patched = { url, body: changes };
      body = { ...row, ...changes, status: "active" };
    } else if (url.includes("/admin/subscriptions")) body = list;
    else if (url.includes("/admin/service-requests")) body = requests;
    else if (url.includes("/admin/invoicing/orgs/")) body = invoicingOrg;
    else if (url.endsWith("/admin/invoicing")) body = invoicingPlatform;
    return new Response(JSON.stringify(body), { headers: { "Content-Type": "application/json" } });
  });
  vi.stubGlobal("fetch", fetch);
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const router = createAppRouter(queryClient, createMemoryHistory({ initialEntries: [path] }));
  render(
    <QueryClientProvider client={queryClient}>
      <RouterProvider router={router} />
    </QueryClientProvider>,
  );
  return { router };
}

/** Ligne du tableau (ordinateur) ; la liste du téléphone répète le même texte. */
async function tableRow(text: string) {
  const matches = await screen.findAllByText(text);
  return matches.map((el) => el.closest("tr")).find((row) => row !== null)!;
}

afterEach(() => {
  vi.unstubAllGlobals();
  tokenStore.set(null);
});

it("liste les abonnements et modifie celui d'un espace", async () => {
  setup(true);
  expect(await screen.findByRole("heading", { level: 1, name: "Abonnements" })).toBeInTheDocument();
  // Le back-office porte un bandeau permanent qui le distingue d'un espace client.
  expect(screen.getAllByText("Back-office plateforme")[0]).toBeInTheDocument();
  const line = await tableRow("ONG Kivu");
  expect(within(line).getByText("Expirée")).toBeInTheDocument();

  const user = userEvent.setup();
  await user.click(screen.getByRole("button", { name: "Gérer l'abonnement de ONG Kivu" }));
  // Les filtres viennent en premier, puis le formulaire de l'espace choisi.
  await user.selectOptions(screen.getAllByLabelText("Formule")[1], "institution");
  await user.selectOptions(screen.getAllByLabelText("Statut")[1], "active");
  await user.type(screen.getAllByLabelText("Motif")[0], "Virement reçu");
  await user.click(screen.getByRole("button", { name: "Enregistrer" }));

  expect(await screen.findByText("Abonnement mis à jour.")).toBeInTheDocument();
  expect(patched?.url).toContain("/api/v1/admin/subscriptions/org-2");
  expect(patched?.body).toEqual({ plan: "institution", status: "active", note: "Virement reçu" });
});

it("renvoie les autres comptes vers leur espace", async () => {
  const { router } = setup(false, "/admin");
  await waitFor(() => expect(router.state.location.pathname).toBe("/orgs/org-1"));
});

it("confirme un virement reçu depuis la page Paiements", async () => {
  setup(true, "/back-office/paiements");
  const user = userEvent.setup();
  const line = await tableRow("WM-1A2B3C4D");
  expect(within(line).getByText("En attente")).toBeInTheDocument();
  await user.click(
    within(line).getByRole("button", { name: "Confirmer la réception du paiement WM-1A2B3C4D" }),
  );
  // Un récapitulatif s'ouvre avant l'action, sans boîte de dialogue du navigateur.
  const panel = screen.getByRole("region", {
    name: "Confirmer la réception du paiement WM-1A2B3C4D",
  });
  await user.type(within(panel).getByLabelText("Note (facultative)"), "Reçu sur le compte");
  expect(patched).toBeNull();
  await user.click(within(panel).getByRole("button", { name: "Confirmer la réception" }));
  await waitFor(() => expect(patched?.url).toContain("/api/v1/admin/payments/pay-1/confirm"));
  expect(patched?.body).toEqual({ note: "Reçu sur le compte" });
});

it("redirige l'ancienne adresse vers la vue d'ensemble du back-office", async () => {
  const { router } = setup(true, "/admin");
  await waitFor(() => expect(router.state.location.pathname).toBe("/back-office"));
  expect(
    await screen.findByRole("heading", { level: 1, name: "Vue d'ensemble" }),
  ).toBeInTheDocument();
  // Les espaces à relancer sont listés, sans aucune donnée de projet.
  expect((await screen.findAllByText("ONG Kivu")).length).toBeGreaterThan(0);
});

it("suit les demandes de services reçues par le site public", async () => {
  setup(true, "/back-office/demandes");
  const user = userEvent.setup();
  expect(
    await screen.findByRole("heading", { level: 1, name: "Demandes de services" }),
  ).toBeInTheDocument();
  const card = (await screen.findByText("Awa Kahindo")).closest("article")!;
  expect(within(card).getByText("Études d'impact")).toBeInTheDocument();
  expect(within(card).getByRole("link", { name: "awa@espoir.org" })).toHaveAttribute(
    "href",
    "mailto:awa@espoir.org",
  );
  await user.selectOptions(within(card).getByLabelText("Statut"), "in_progress");
  await waitFor(() => expect(patched?.url).toContain("/api/v1/admin/service-requests/req-1"));
  expect(patched?.body).toEqual({ status: "in_progress" });
});

it("règle l'identité légale et les bureaux de l'éditeur pour la plateforme seulement", async () => {
  setup(true, "/back-office/factures");
  expect(await screen.findByText("Mentions légales du site")).toBeInTheDocument();
  expect(screen.getByLabelText("Capital social")).toBeInTheDocument();
  // Plusieurs bureaux, un par ligne.
  expect(screen.getByLabelText("Autres bureaux (un par ligne)").tagName).toBe("TEXTAREA");
  expect(screen.getByText(/Ancienne adresse, Kinshasa, jusqu'au/)).toBeInTheDocument();

  const user = userEvent.setup();
  await user.selectOptions(screen.getByLabelText("Paramètres de"), "org-2");
  expect(
    await screen.findByText(/Un champ vide reprend la valeur de la plateforme/),
  ).toBeInTheDocument();
  expect(screen.queryByText("Mentions légales du site")).not.toBeInTheDocument();
});

it("ouvre la fiche d'un client et suspend son espace avec un motif", async () => {
  setup(true, "/back-office/clients/org-2");
  expect(await screen.findByRole("heading", { level: 1, name: "ONG Kivu" })).toBeInTheDocument();
  expect(screen.getByText("Awa Kahindo")).toBeInTheDocument();
  // Le journal de la plateforme montre le geste, avec sa note interne.
  expect(screen.getByText("Abonnement modifié")).toBeInTheDocument();
  expect(screen.getByText("Virement reçu")).toBeInTheDocument();
  const user = userEvent.setup();
  const section = screen.getByRole("heading", { name: "Suspendre l'espace" }).closest("section")!;
  await user.type(within(section).getByLabelText("Motif"), "Impayé depuis 3 mois");
  await user.click(within(section).getByRole("button", { name: "Suspendre" }));
  await waitFor(() => expect(patched?.url).toContain("/api/v1/admin/organizations/org-2/suspend"));
  expect(patched?.body).toEqual({ reason: "Impayé depuis 3 mois" });
});
