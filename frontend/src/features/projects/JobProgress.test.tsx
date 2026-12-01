import { render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

import type { Job } from "@/lib/api";

import { JobProgress } from "./JobProgress";
import { progressOf } from "./progress";

const NOW = new Date("2026-12-01T10:00:00Z");

beforeEach(() => {
  vi.useFakeTimers();
  vi.setSystemTime(NOW);
});
afterEach(() => vi.useRealTimers());

function job(values: Partial<Job>): Job {
  return {
    id: "j1",
    kind: "periodic_generation",
    status: "running",
    result: {},
    error: "",
    created_at: "2026-12-01T09:59:00Z",
    started_at: "2026-12-01T09:59:30Z",
    finished_at: null,
    expected_seconds: 90,
    ...values,
  };
}

it("never shows a finished bar before the end", () => {
  expect(progressOf(30, 90)).toBeCloseTo(1 / 3);
  expect(progressOf(500, 90)).toBe(0.95);
  expect(progressOf(10, null)).toBeNull();
});

it("shows the estimate and that the page can be left", () => {
  render(<JobProgress label="Rédaction du rapport…" job={job({})} />);
  expect(screen.getByText("Rédaction du rapport…")).toBeInTheDocument();
  expect(screen.getByRole("progressbar")).toHaveAttribute("aria-valuenow", "33");
  expect(screen.getByText("Encore environ 1 min")).toBeInTheDocument();
  expect(screen.getByText(/Vous pouvez quitter cette page/)).toBeInTheDocument();
});

it("says when the job is still waiting or longer than usual", () => {
  const { rerender } = render(
    <JobProgress label="Génération…" job={job({ status: "queued", started_at: null })} />,
  );
  expect(screen.getByText("En attente du service de génération…")).toBeInTheDocument();
  rerender(<JobProgress label="Génération…" job={job({ started_at: "2026-12-01T09:55:00Z" })} />);
  expect(screen.getByText(/Plus long que d'habitude/)).toBeInTheDocument();
});
