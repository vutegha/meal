import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";

import { type LogframeNode, projectsApi } from "@/lib/api";

import { ExecutionForm } from "./ExecutionForm";

afterEach(() => vi.restoreAllMocks());

const node = (id: string, code: string, title: string): LogframeNode => ({
  id,
  parent_id: "r1",
  level: "activity",
  code,
  title,
  description: "",
  assumptions: "",
  position: 0,
  planned_start: null,
  planned_end: null,
  children: [],
});

it("ouverte depuis la fiche d'une activité : seule cette activité est proposée", async () => {
  vi.spyOn(projectsApi, "logframe").mockResolvedValue([
    node("a1", "A1.1.1", "Former 30 AVEC"),
    node("a2", "A1.1.2", "Distribuer les kits"),
  ]);
  render(
    <QueryClientProvider client={new QueryClient()}>
      <ExecutionForm orgId="o1" projectId="p1" activity="a2" onDone={() => undefined} />
    </QueryClientProvider>,
  );
  const picker = await screen.findByRole("combobox", { name: /activité/i });
  await waitFor(() => expect(picker).toHaveValue("A1.1.2 Distribuer les kits"));
  expect(picker).toBeDisabled();
});

it("recherche une activité par son numéro et la choisit", async () => {
  vi.spyOn(projectsApi, "logframe").mockResolvedValue([
    node("a1", "A1.1.1", "Former 30 AVEC"),
    node("a2", "A1.1.2", "Distribuer les kits"),
  ]);
  render(
    <QueryClientProvider client={new QueryClient()}>
      <ExecutionForm orgId="o1" projectId="p1" onDone={() => undefined} />
    </QueryClientProvider>,
  );
  const picker = await screen.findByRole("combobox", { name: /activité/i });
  fireEvent.focus(picker);
  await screen.findByRole("option", { name: /Former 30 AVEC/ });
  fireEvent.change(picker, { target: { value: "1.1.2" } });
  expect(screen.queryByRole("option", { name: /Former 30 AVEC/ })).toBeNull();
  fireEvent.keyDown(picker, { key: "Enter" });
  expect(picker).toHaveValue("A1.1.2 Distribuer les kits");
});
