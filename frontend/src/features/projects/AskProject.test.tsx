import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";

import { aiApi } from "@/lib/api";

import { AskProject } from "./AskProject";

afterEach(() => vi.restoreAllMocks());

it("asks a question and shows the answer with its sources", async () => {
  const ask = vi.spyOn(aiApi, "ask").mockResolvedValue({
    answer: "**412 femmes** ont été atteintes au T3 [D2].",
    unknown: false,
    sources: [
      { ref: "D2", kind: "data", label: "Activités et exécutions", document_id: null, page: null },
    ],
  });
  render(
    <QueryClientProvider client={new QueryClient()}>
      <AskProject orgId="o1" projectId="p1" />
    </QueryClientProvider>,
  );
  fireEvent.change(screen.getByRole("textbox", { name: "Demander au projet" }), {
    target: { value: "Combien de femmes au T3 ?" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Demander" }));
  await waitFor(() => expect(ask).toHaveBeenCalledWith("o1", "p1", "Combien de femmes au T3 ?"));
  expect(await screen.findByText("412 femmes")).toBeInTheDocument();
  expect(screen.getByText(/\[D2\] Activités et exécutions/)).toBeInTheDocument();
  expect(screen.getByText("Combien de femmes au T3 ?")).toBeInTheDocument();
});
