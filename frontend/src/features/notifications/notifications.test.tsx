import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createMemoryHistory, RouterProvider } from "@tanstack/react-router";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";

import { tokenStore } from "@/lib/tokens";
import { createAppRouter } from "@/router";

const me = {
  id: "u1",
  email: "amani@example.org",
  full_name: "Amani Kahindo",
  is_active: true,
  is_platform_admin: false,
  must_change_password: false,
  totp_enabled: false,
  mfa_recommended: false,
  email_alerts: true,
  email_digest: true,
  organizations: [
    {
      id: "org-1",
      name: "ONG Démo Kivu",
      slug: "kivu",
      default_language: "fr",
      created_at: "2026-09-27T10:00:00Z",
      role: "project_manager",
      account_type: "organization",
      plan: "team",
      features: ["projects", "team"],
      subscription_status: "active",
    },
  ],
};
const overdue = {
  id: "n1",
  kind: "feedback_overdue",
  text: "P1 : le retour RET-0001 a dépassé son délai de réponse (14/11/2026).",
  project_id: "p1",
  project_code: "P1",
  tab: "feedback",
  entity_id: "f1",
  urgent: true,
  created_at: "2026-12-01T05:00:00Z",
  read_at: null,
};

function setup() {
  tokenStore.set({ access_token: "a", refresh_token: "r" });
  const fetchMock = vi.fn((input: string | Request, init?: RequestInit) => {
    const url = typeof input === "string" ? input : input.url;
    const method = init?.method ?? (typeof input === "string" ? "GET" : input.method);
    let body: unknown = [];
    if (url.endsWith("/auth/me")) body = me;
    else if (url.endsWith("/notifications/count")) body = { unread: 2 };
    else if (url.includes("/notifications?")) body = { items: [overdue], total: 1, unread: 2 };
    if (method === "POST") return Promise.resolve(new Response(null, { status: 204 }));
    return Promise.resolve(
      new Response(JSON.stringify(body), { headers: { "Content-Type": "application/json" } }),
    );
  });
  vi.stubGlobal("fetch", fetchMock);
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const router = createAppRouter(
    queryClient,
    createMemoryHistory({ initialEntries: ["/orgs/org-1/notifications"] }),
  );
  render(
    <QueryClientProvider client={queryClient}>
      <RouterProvider router={router} />
    </QueryClientProvider>,
  );
  return fetchMock;
}

afterEach(() => {
  vi.unstubAllGlobals();
  tokenStore.set(null);
});

it("liste les rappels, mène à l'onglet où agir et marque comme lu", async () => {
  const fetchMock = setup();
  expect(await screen.findByRole("heading", { name: "À faire" })).toBeInTheDocument();
  expect(await screen.findByText(/a dépassé son délai de réponse/)).toBeInTheDocument();
  expect(screen.getByText("Alerte")).toBeInTheDocument();
  const bells = await screen.findAllByRole("link", { name: "À faire : 2 rappels non lus" });
  expect(bells.length).toBeGreaterThan(0);
  const open = screen.getByRole("link", { name: "Ouvrir" });
  expect(open.getAttribute("href")).toBe("/orgs/org-1/projects/p1?tab=feedback");

  fireEvent.click(screen.getByRole("button", { name: "Marquer comme lu" }));
  await waitFor(() =>
    expect(
      fetchMock.mock.calls.some(([input]) =>
        String(typeof input === "string" ? input : input.url).endsWith("/notifications/n1/read"),
      ),
    ).toBe(true),
  );
});
