import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";

import { type MealPlan, mealPlanApi, type Project } from "@/lib/api";

import { MealPlanTab, ScheduleValidationCard } from "./MealPlanTab";

const navigate = vi.fn();
vi.mock("@tanstack/react-router", () => ({ useNavigate: () => navigate }));
vi.mock("@/features/orgs/useCurrentOrg", () => ({
  useCurrentOrg: () => ({ role: "project_manager", me: { id: "u1" } }),
}));

afterEach(() => vi.restoreAllMocks());

const project = { id: "p1", code: "P1", start_date: "2026-01-01" } as Project;

const PLAN: MealPlan = {
  id: "plan1",
  project_id: "p1",
  status: "draft",
  version: 1,
  indicators: [
    {
      indicator_id: "i1",
      code: "IR1",
      name: "AVEC fonctionnelles",
      level: "output",
      unit: "",
      baseline: "",
      target: "30",
      source: "[À compléter]",
      method: "Comptage",
      frequency: "Trimestrielle",
      responsible: "Chargé·e de suivi-évaluation",
      responsible_id: null,
      tools: "",
      disaggregations: [],
    },
  ],
  calendar: [
    {
      key: "review-1",
      kind: "review",
      title: "Revue trimestrielle du suivi n° 1",
      date: "2026-03-31",
      responsible: "Chef·fe de projet",
      activity_id: null,
    },
  ],
  sections: [],
  missing_information: ["Taille de l'échantillon"],
  completed_by_traceo_at: null,
  approved_at: null,
  approved_by_name: null,
  updated_at: "2026-12-21T10:00:00Z",
};

const wrap = (ui: React.ReactNode) =>
  render(<QueryClientProvider client={new QueryClient()}>{ui}</QueryClientProvider>);

it("validates the schedule and offers the plan proposed by Trasséo", async () => {
  vi.spyOn(mealPlanApi, "validation").mockResolvedValue({
    schedule_validated_at: null,
    schedule_validated_by_name: null,
    plan_proposed: false,
    plan_id: null,
  });
  const validate = vi.spyOn(mealPlanApi, "validateSchedule").mockResolvedValue({
    schedule_validated_at: "2026-12-21T10:00:00Z",
    schedule_validated_by_name: "Serge",
    plan_proposed: true,
    plan_id: "plan1",
  });
  wrap(<ScheduleValidationCard orgId="o1" project={project} />);
  fireEvent.click(await screen.findByRole("button", { name: "Valider le chronogramme" }));
  await waitFor(() => expect(validate).toHaveBeenCalledWith("o1", "p1"));
  expect(
    await screen.findByText(/Trasséo vous propose un plan de suivi-évaluation/),
  ).toBeInTheDocument();
});

it("edits the proposed plan and approves it", async () => {
  vi.spyOn(mealPlanApi, "get").mockResolvedValue(PLAN);
  const update = vi
    .spyOn(mealPlanApi, "update")
    .mockImplementation(async (_o, _p, body) => ({ ...PLAN, ...body, version: 2 }));
  const approve = vi.spyOn(mealPlanApi, "approve").mockResolvedValue({
    plan: { ...PLAN, version: 2, status: "approved", approved_at: "2026-12-21T11:00:00Z" },
    indicators_updated: 1,
  });
  wrap(<MealPlanTab orgId="o1" project={project} />);
  expect(await screen.findByText("Taille de l'échantillon")).toBeInTheDocument();
  fireEvent.change(screen.getByRole("textbox", { name: "Source de vérification IR1" }), {
    target: { value: "Registres des AVEC" },
  });
  fireEvent.click(screen.getByRole("button", { name: /Valider le plan/ }));
  await waitFor(() => expect(approve).toHaveBeenCalled());
  expect(update.mock.calls[0][2].indicators[0].source).toBe("Registres des AVEC");
});
