import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createMemoryHistory, RouterProvider } from "@tanstack/react-router";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";

import type { ChatMessage, Role } from "@/lib/api";
import { tokenStore } from "@/lib/tokens";
import { createAppRouter } from "@/router";

const LAST_READ = "2026-12-23T08:00:00.000000Z";
const people = [
  { user_id: "u1", full_name: "Amani Kahindo", role: "project_manager" },
  { user_id: "u2", full_name: "Furaha Neema", role: "field_agent" },
];

function setup(role: Role, accountType = "organization") {
  tokenStore.set({ access_token: "a", refresh_token: "r" });
  const items: ChatMessage[] = [
    {
      id: "m1",
      author_id: "u1",
      author_name: "Amani Kahindo",
      body: "Réunion à 9 h",
      created_at: "2026-12-23T07:00:00.000000Z",
      can_delete: true,
      reported: false,
    },
    {
      id: "m2",
      author_id: "u2",
      author_name: "Furaha Neema",
      body: "@Amani Kahindo voir https://exemple.org/plan",
      created_at: "2026-12-23T09:00:00.000000Z",
      can_delete: false,
      reported: false,
    },
  ];
  const calls: { path: string; body: unknown }[] = [];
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
        account_type: accountType,
        plan: "team",
        features: accountType === "organization" ? ["projects", "team"] : ["projects"],
        subscription_status: "active",
      },
    ],
  };
  vi.stubGlobal(
    "fetch",
    vi.fn((input: string, init?: RequestInit) => {
      const path = input.replace("/api/v1", "");
      let body: unknown = [];
      if (init?.method === "POST") {
        const sent = JSON.parse(String(init.body));
        calls.push({ path, body: sent });
        if (path.endsWith("/read")) return Promise.resolve(new Response(null, { status: 204 }));
        const posted: ChatMessage = {
          id: "m3",
          author_id: "u1",
          author_name: "Amani Kahindo",
          body: sent.body,
          created_at: "2026-12-23T09:05:00.000000Z",
          can_delete: true,
          reported: false,
        };
        items.push(posted);
        body = posted;
      } else if (path === "/auth/me") body = me;
      else if (path.includes("/chat/messages"))
        body = { items, has_more: false, last_read_at: LAST_READ, retention_months: 12 };
      else if (path.endsWith("/chat/people")) body = people;
      else if (path.endsWith("/chat/unread")) body = { unread: 1 };
      else if (path.endsWith("/count")) body = { unread: 0 };
      return Promise.resolve(
        new Response(JSON.stringify(body), { headers: { "Content-Type": "application/json" } }),
      );
    }),
  );
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const router = createAppRouter(
    queryClient,
    createMemoryHistory({ initialEntries: ["/orgs/org-1/discussion"] }),
  );
  render(
    <QueryClientProvider client={queryClient}>
      <RouterProvider router={router} />
    </QueryClientProvider>,
  );
  return calls;
}

afterEach(() => {
  tokenStore.set(null);
  vi.unstubAllGlobals();
});

it("affiche la discussion, marque comme lu et envoie un message avec Entrée", async () => {
  const calls = setup("project_manager");
  const log = await screen.findByRole("log");
  expect(await within(log).findByText("Réunion à 9 h")).toBeInTheDocument();
  expect(within(log).getByText("Nouveaux messages")).toBeInTheDocument();
  expect(within(log).getByRole("link", { name: "https://exemple.org/plan" })).toHaveAttribute(
    "rel",
    expect.stringContaining("noopener"),
  );
  // Seul son propre message se supprime ici.
  expect(within(log).getAllByRole("button", { name: "Supprimer le message" })).toHaveLength(1);
  await waitFor(() =>
    expect(calls).toContainEqual({ path: "/orgs/org-1/chat/read", body: { message_id: "m2" } }),
  );
  expect((await screen.findAllByText("1 message non lu")).length).toBeGreaterThan(0);

  const field = screen.getByRole("combobox", { name: "Votre message" });
  fireEvent.change(field, { target: { value: "@Furaha Neema merci" } });
  fireEvent.keyDown(field, { key: "Enter", shiftKey: true });
  expect(calls.some((c) => c.path.endsWith("/chat/messages"))).toBe(false);
  fireEvent.keyDown(field, { key: "Enter" });
  expect(await within(log).findByText(/merci/)).toBeInTheDocument();
  expect(calls).toContainEqual({
    path: "/orgs/org-1/chat/messages",
    body: { body: "@Furaha Neema merci", mention_ids: ["u2"] },
  });
  await waitFor(() => expect(field).toHaveValue(""));
});

it("le lecteur lit sans écrire", async () => {
  setup("viewer");
  expect(await screen.findByText("Réunion à 9 h")).toBeInTheDocument();
  expect(screen.queryByRole("combobox", { name: "Votre message" })).not.toBeInTheDocument();
  expect(screen.getByText(/pas d'y écrire/)).toBeInTheDocument();
});

it("un compte individuel n'a pas de discussion", async () => {
  setup("admin", "individual");
  expect((await screen.findAllByRole("link", { name: /Projets/ })).length).toBeGreaterThan(0);
  expect(screen.queryByRole("link", { name: /Discussion/ })).not.toBeInTheDocument();
  expect(screen.queryByRole("log")).not.toBeInTheDocument();
});
