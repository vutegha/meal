import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";

import { myDayApi, type ProjectActivities } from "@/lib/api";

import { GiveMyselfTask } from "./MyTasks";

vi.mock("@tanstack/react-router", () => ({ Link: () => null }));

afterEach(() => vi.restoreAllMocks());

const CHOICES: ProjectActivities[] = [
  {
    id: "p1",
    code: "P1",
    title: "Résilience Nord-Kivu",
    activities: [
      {
        id: "a2",
        code: "A1.1.2",
        title: "Suivi des AVEC",
        level: "activity",
        planned_start: null,
        planned_end: null,
        status: "todo",
        mine: false,
      },
      {
        id: "a1",
        code: "A1.1.1",
        title: "Former 30 AVEC",
        level: "activity",
        planned_start: "2027-01-10",
        planned_end: "2027-02-10",
        status: "todo",
        mine: true,
      },
    ],
  },
];

it("gives oneself a task linked to an activity of the only project", async () => {
  vi.spyOn(myDayApi, "activities").mockResolvedValue(CHOICES);
  const add = vi.spyOn(myDayApi, "addTask").mockResolvedValue({} as never);
  const onClose = vi.fn();
  render(
    <QueryClientProvider client={new QueryClient()}>
      <GiveMyselfTask orgId="o1" onClose={onClose} />
    </QueryClientProvider>,
  );
  const activity = await screen.findByRole("combobox", { name: "Activité liée" });
  fireEvent.focus(activity);
  // L'activité dont la personne est responsable vient en premier.
  const listbox = await screen.findByRole("listbox");
  const options = within(listbox)
    .getAllByRole("option")
    .map((o) => o.textContent);
  expect(options[0]).toContain("A1.1.1Former 30 AVEC");
  expect(options[0]).toContain("vous êtes responsable");
  const submit = screen.getByRole("button", { name: /Ajouter à ma journée/ });
  expect(submit).toBeDisabled();
  fireEvent.mouseDown(within(listbox).getAllByRole("option")[0]!);
  expect(screen.getByText(/Activité prévue du/)).toBeInTheDocument();
  fireEvent.change(screen.getByLabelText("Tâche"), {
    target: { value: "Préparer les listes de présence" },
  });
  fireEvent.click(submit);
  await waitFor(() =>
    expect(add).toHaveBeenCalledWith("o1", {
      project_id: "p1",
      activity_id: "a1",
      title: "Préparer les listes de présence",
      due_on: null,
    }),
  );
  await waitFor(() => expect(onClose).toHaveBeenCalled());
});
