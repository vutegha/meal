import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";

import { accountabilityApi, type FeedbackTrends } from "@/lib/api";

import { FeedbackTrendsCard } from "./FeedbackTrends";

const trends: FeedbackTrends = {
  job_id: "j1",
  generated_at: "2026-12-01T10:00:00Z",
  period_start: "2026-09-02",
  period_end: "2026-12-01",
  analysed: 14,
  sensitive: 2,
  overview: "Les retours portent surtout sur des kits incomplets.",
  themes: [
    {
      title: "Kits incomplets",
      summary: "Il manque des articles dans les kits.",
      references: ["RET-0001", "RET-0004", "RET-0007"],
      locations: ["Kitchanga", "Mweso", "Kibabi"],
      weak_signal: true,
    },
  ],
  lessons: [
    {
      title: "Vérifier les kits avant la distribution",
      description: "Trois villages ont reçu des kits incomplets.",
      recommendation: "Contrôler un échantillon à la réception.",
    },
  ],
};

afterEach(() => vi.restoreAllMocks());

function renderCard(canPlan: boolean) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <FeedbackTrendsCard orgId="o1" projectId="p1" canPlan={canPlan} />
    </QueryClientProvider>,
  );
}

it("shows themes, weak signals and turns a proposal into a lesson", async () => {
  vi.spyOn(accountabilityApi, "feedbackTrends").mockResolvedValue(trends);
  const add = vi.spyOn(accountabilityApi, "addLesson").mockResolvedValue({} as never);
  renderCard(true);
  expect(await screen.findByText("Kits incomplets")).toBeInTheDocument();
  expect(screen.getByText("Signal faible")).toBeInTheDocument();
  expect(screen.getByText(/14 retours analysés, 2 sensible/)).toBeInTheDocument();
  fireEvent.click(screen.getByText(/Voir tous les thèmes/));
  fireEvent.click(screen.getByRole("button", { name: /Ajouter aux leçons apprises/ }));
  await waitFor(() => expect(add).toHaveBeenCalled());
  expect(add.mock.calls[0][2]).toMatchObject({
    title: "Vérifier les kits avant la distribution",
    tags: ["retours"],
  });
  expect(await screen.findByText(/Ajoutée aux leçons apprises/)).toBeInTheDocument();
});

it("stays hidden from members who cannot run it when there is no analysis", async () => {
  const fetch = vi.spyOn(accountabilityApi, "feedbackTrends").mockResolvedValue(null);
  const { container } = renderCard(false);
  await waitFor(() => expect(fetch).toHaveBeenCalled());
  expect(container).toBeEmptyDOMElement();
});
