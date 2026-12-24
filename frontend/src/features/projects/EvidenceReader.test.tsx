import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

import {
  aiApi,
  ApiError,
  type EvidenceProposal,
  executionsApi,
  type Job,
  type LogframeNode,
  projectsApi,
} from "@/lib/api";
import { outbox } from "@/lib/outbox";

import { ExecutionForm } from "./ExecutionForm";

const source = { source_document: 1, source_page: 1, source_quote: "32 femmes", scanned: false };
const proposal: EvidenceProposal = {
  summary: "Formation de deux AVEC.",
  documents: [{ filename: "rapport.txt", kind: "minutes", caption: "Compte rendu de formation" }],
  fields: [
    { ...source, field: "women", value: "32", verified: true },
    { ...source, field: "location", value: "Kiwanja", verified: false },
    { ...source, field: "start_date", value: "2026-03-10", verified: true },
    { ...source, field: "notes", value: "Texte proposé", verified: true },
  ],
  indicators: [
    {
      ...source,
      verified: true,
      indicator_id: "i1",
      code: "IR1",
      name: "AVEC fonctionnelles",
      unit: "",
      aggregation: "sum",
      value: "2",
      numerator: null,
      denominator: null,
      breakdown: { Zone: { Kiwanja: "2" } },
      period_start: "",
      period_end: "",
      comment: "",
      recorded: [],
    },
    {
      ...source,
      verified: true,
      indicator_id: "i2",
      code: "IR2",
      name: "Personnes formées",
      unit: "",
      aggregation: "sum",
      value: "32",
      numerator: null,
      denominator: null,
      breakdown: {},
      period_start: "2026-03-10",
      period_end: "2026-03-12",
      comment: "",
      recorded: [{ period_start: "2026-03-01", period_end: "2026-03-31", value: "40" }],
    },
  ],
  warnings: ["Liste de présence absente."],
};
const job = (status: Job["status"], result = {}): Job => ({
  id: "j1",
  kind: "evidence_analysis",
  status,
  result,
  error: "",
  created_at: "2026-03-12T10:00:00Z",
  finished_at: null,
});

beforeEach(async () => {
  await Promise.all([outbox.actions.clear(), outbox.executions.clear(), outbox.evidence.clear()]);
});
afterEach(() => vi.restoreAllMocks());

it("documents chargés : saisie proposée, reprise sur accord, valeurs enregistrées avec", async () => {
  const node: LogframeNode = {
    id: "a1",
    parent_id: "r1",
    level: "activity",
    code: "A1.1.1",
    title: "Former 30 AVEC",
    description: "",
    assumptions: "",
    position: 0,
    planned_start: null,
    planned_end: null,
    children: [],
  };
  vi.spyOn(projectsApi, "logframe").mockResolvedValue([node]);
  const analyze = vi.spyOn(executionsApi, "analyzeEvidence").mockResolvedValue(job("queued"));
  vi.spyOn(aiApi, "job").mockResolvedValue(
    job("succeeded", proposal as unknown as Record<string, unknown>),
  );
  const addEntry = vi.spyOn(projectsApi, "addEntry").mockResolvedValue({});
  const create = vi
    .spyOn(executionsApi, "create")
    .mockResolvedValue({ id: "e1" } as Awaited<ReturnType<typeof executionsApi.create>>);
  const upload = vi
    .spyOn(executionsApi, "upload")
    .mockResolvedValue({} as Awaited<ReturnType<typeof executionsApi.upload>>);
  const done = vi.fn();
  render(
    <QueryClientProvider client={new QueryClient()}>
      <ExecutionForm orgId="o1" projectId="p1" activity="a1" onDone={done} />
    </QueryClientProvider>,
  );

  const notes = screen.getByRole("textbox", { name: /déroulement/i });
  fireEvent.change(notes, { target: { value: "Mes notes" } });
  fireEvent.change(screen.getByLabelText(/charger des documents/i), {
    target: { files: [new File(["32 femmes"], "rapport.txt", { type: "text/plain" })] },
  });
  fireEvent.click(await screen.findByRole("button", { name: /proposer la saisie/i }));
  expect(await screen.findByText("Liste de présence absente.")).toBeInTheDocument();
  expect(analyze.mock.calls[0][2]).toBe("a1");

  // Rien n'est repris sans accord ; ce qui est déjà saisi ou non retrouvé n'est pas coché.
  expect(screen.getByRole("spinbutton", { name: "Femmes" })).toHaveValue(0);
  expect(screen.getByRole("checkbox", { name: /^Femmes/ })).toBeChecked();
  expect(screen.getByRole("checkbox", { name: /Kiwanja/ })).not.toBeChecked();
  expect(screen.getByRole("checkbox", { name: /Texte proposé/ })).not.toBeChecked();
  fireEvent.click(screen.getByRole("button", { name: /reprendre les éléments/i }));
  expect(screen.getByRole("spinbutton", { name: "Femmes" })).toHaveValue(32);
  expect(screen.getByLabelText("Début")).toHaveValue("2026-03-10");
  expect(notes).toHaveValue("Mes notes");

  // Valeur déjà saisie sur la période : décochée, pour ne pas compter deux fois.
  const values = screen.getByRole("group", { name: /valeurs d'indicateurs/i });
  expect(within(values).getByRole("checkbox", { name: /IR1/ })).toBeChecked();
  expect(within(values).getByRole("checkbox", { name: /IR2/ })).not.toBeChecked();

  // Un refus du serveur s'affiche et rien d'autre n'est enregistré.
  addEntry.mockRejectedValueOnce(new ApiError(409, "Période figée"));
  fireEvent.click(screen.getByRole("button", { name: /^enregistrer/i }));
  expect(await screen.findByText(/AVEC fonctionnelles ».*Période figée/)).toBeInTheDocument();
  expect(create).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole("button", { name: /^enregistrer/i }));
  await waitFor(() => expect(done).toHaveBeenCalledWith("sent"));
  expect(addEntry.mock.lastCall?.[2]).toBe("i1");
  expect(addEntry.mock.lastCall?.[3]).toMatchObject({
    period_start: "2026-03-10",
    period_end: "2026-03-10",
    value: "2",
    breakdown: { Zone: { Kiwanja: "2" } },
    source: "rapport.txt, p. 1",
  });
  expect(create.mock.lastCall?.[2]).toMatchObject({ start_date: "2026-03-10", notes: "Mes notes" });
  expect(upload).toHaveBeenCalledTimes(1);
  expect(upload.mock.calls[0][5]).toMatchObject({
    kind: "minutes",
    caption: "Compte rendu de formation",
  });
});
