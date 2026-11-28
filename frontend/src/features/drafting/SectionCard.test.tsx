import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it, vi } from "vitest";

import type { DraftSection } from "@/lib/drafting";

import { SectionCard } from "./SectionCard";

const section: DraftSection = {
  id: "s1",
  position: 2,
  key: "problem",
  title: "Analyse du problème",
  guidance: "Le problème central, ses causes et ses conséquences.",
  status: "proposed",
  content: "",
  updated_at: "2026-11-28T10:00:00Z",
  proposal: {
    id: "v1",
    number: 1,
    origin: "ai",
    state: "proposed",
    content: "Les sources ne sont pas protégées [À vérifier : état en 2026].",
    instructions: "",
    to_verify: ["État des sources en 2026"],
    questions: ["Combien de ménages sont ciblés ?"],
    created_by: "u1",
    created_at: "2026-11-28T10:00:00Z",
  },
};
const job = {
  id: "j1",
  kind: "drafting_section",
  status: "succeeded",
  result: {},
  error: "",
  created_at: "2026-11-28T10:00:00Z",
  finished_at: "2026-11-28T10:00:05Z",
};

const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });

const show = (rights: { canWrite: boolean; canValidate: boolean }, shown = section) =>
  render(
    <QueryClientProvider client={new QueryClient()}>
      <SectionCard orgId="o" draftId="d1" section={shown} {...rights} />
    </QueryClientProvider>,
  );

afterEach(() => vi.unstubAllGlobals());

it("montre la proposition de l'IA avec ce qu'il reste à vérifier, et la fait valider", async () => {
  const seen: string[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: Request) => {
      seen.push(`${input.method} ${new URL(input.url).pathname}`);
      return json(200, { ...section, status: "validated", proposal: null });
    }),
  );
  const user = userEvent.setup();
  show({ canWrite: true, canValidate: true });

  expect(screen.getByRole("heading", { name: "2. Analyse du problème" })).toBeInTheDocument();
  expect(screen.getByText("[À vérifier : état en 2026]").tagName).toBe("MARK");
  expect(screen.getByText("État des sources en 2026")).toBeInTheDocument();
  expect(screen.getByText("Combien de ménages sont ciblés ?")).toBeInTheDocument();

  await user.click(screen.getByRole("button", { name: "Valider" }));
  await waitFor(() =>
    expect(seen).toEqual(["POST /api/v1/orgs/o/drafting/drafts/d1/sections/s1/accept"]),
  );
});

it("réserve la validation aux chefs de projet et aux administrateurs", () => {
  // Chargé MEAL : il corrige ou écarte, mais ne valide pas.
  const writer = show({ canWrite: true, canValidate: false });
  expect(screen.queryByRole("button", { name: "Valider" })).not.toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Corriger" })).toBeInTheDocument();
  expect(screen.getByText(/En attente de validation/)).toBeInTheDocument();
  writer.unmount();

  // Lecteur, ou espace sans l'option : le texte et son historique, sans action.
  show({ canWrite: false, canValidate: false });
  expect(screen.getByText(/Les sources ne sont pas protégées/)).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Corriger" })).not.toBeInTheDocument();
  expect(screen.queryByRole("button", { name: /Réécrire avec l'IA/ })).not.toBeInTheDocument();
  expect(screen.queryByText(/En attente de validation/)).not.toBeInTheDocument();
  expect(screen.getByRole("button", { name: /Historique des versions/ })).toBeInTheDocument();
});

it("lance la rédaction par l'IA avec la consigne saisie", async () => {
  const sent: unknown[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: Request | string) => {
      // Suivi de la tâche par le client historique (adresse en texte).
      if (typeof input === "string") return json(200, job);
      sent.push(await input.json());
      return json(202, job);
    }),
  );
  const user = userEvent.setup();
  show({ canWrite: true, canValidate: true }, { ...section, status: "todo", proposal: null });

  expect(screen.getByText("Pas encore de texte.")).toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: /Rédiger avec l'IA/ }));
  await user.type(screen.getByLabelText(/Précisions pour la rédaction/), "Deux causes au plus");
  await user.click(screen.getByRole("button", { name: /Lancer la rédaction/ }));
  await waitFor(() => expect(sent).toEqual([{ instructions: "Deux causes au plus" }]));
});
