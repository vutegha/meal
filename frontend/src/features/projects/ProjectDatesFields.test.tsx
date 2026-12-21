import { fireEvent, render, screen } from "@testing-library/react";
import { useState } from "react";
import { expect, it } from "vitest";

import { type ProjectDates, ProjectDatesFields } from "./ProjectDatesFields";

function Harness({ initial }: { initial: ProjectDates }) {
  const [value, setValue] = useState(initial);
  return <ProjectDatesFields value={value} onChange={setValue} />;
}

const start = () => screen.getByLabelText(/^(Début|Start)$/);
const duration = () => screen.getByLabelText(/^(Durée|Duration)$/);
const unit = () => screen.getByLabelText(/^(Unité de la durée|Duration unit)$/);
const end = () => screen.getByLabelText(/^(Fin|End)$/) as HTMLInputElement;

it("calcule la fin depuis le début et la durée en mois", () => {
  render(<Harness initial={{ start_date: "", end_date: "" }} />);
  fireEvent.change(start(), { target: { value: "2027-01-01" } });
  fireEvent.change(duration(), { target: { value: "12" } });
  expect(end().value).toBe("2027-12-31");
  // Changer le début décale la fin, à durée constante.
  fireEvent.change(start(), { target: { value: "2027-04-01" } });
  expect(end().value).toBe("2028-03-31");
});

it("accepte une durée en jours", () => {
  render(<Harness initial={{ start_date: "2027-01-01", end_date: "" }} />);
  fireEvent.change(unit(), { target: { value: "days" } });
  fireEvent.change(duration(), { target: { value: "90" } });
  expect(end().value).toBe("2027-03-31");
});

it("recalcule la durée quand la fin est saisie à la main", () => {
  render(<Harness initial={{ start_date: "2027-01-01", end_date: "2027-12-31" }} />);
  expect((duration() as HTMLInputElement).value).toBe("12");
  fireEvent.change(end(), { target: { value: "2028-06-30" } });
  expect((duration() as HTMLInputElement).value).toBe("18");
  fireEvent.change(end(), { target: { value: "2028-06-15" } });
  expect((duration() as HTMLInputElement).value).toBe("532");
  expect((unit() as HTMLSelectElement).value).toBe("days");
});
