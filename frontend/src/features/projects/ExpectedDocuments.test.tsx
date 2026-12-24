import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { expect, it, vi } from "vitest";

import type { DocumentKey } from "@/lib/api";
import type { FileToSend } from "@/lib/outbox";

import { ExpectedDocumentsField } from "./ExpectedDocuments";

const field = (props: Partial<Parameters<typeof ExpectedDocumentsField>[0]> = {}) => {
  const onExpected = vi.fn<(keys: DocumentKey[]) => void>();
  const onFiles = vi.fn<(files: FileToSend[]) => void>();
  render(
    <ExpectedDocumentsField
      expected={["activity_report", "progress_report"]}
      onExpected={onExpected}
      files={[]}
      onFiles={onFiles}
      hasNotes={false}
      hasAttendance={false}
      completed
      {...props}
    />,
  );
  return { onExpected, onFiles };
};

it("signale ce qui manque même quand l'activité est réalisée", () => {
  field({ hasNotes: true });
  expect(screen.getAllByText("Manquant")).toHaveLength(1);
  expect(screen.getByText("Fait")).toBeVisible();
  expect(screen.getByText(/La tâche reste chez son responsable/)).toBeVisible();
});

it("garde l'ordre de la liste et joint le fichier avec le type du document", async () => {
  const { onExpected, onFiles } = field();
  fireEvent.click(screen.getByRole("checkbox", { name: "Rapport d'étude" }));
  expect(onExpected).toHaveBeenCalledWith(["activity_report", "study_report", "progress_report"]);
  fireEvent.change(screen.getByLabelText("Joindre : Rapport d'activité"), {
    target: { files: [new File(["x"], "rapport.pdf", { type: "application/pdf" })] },
  });
  await waitFor(() => expect(onFiles).toHaveBeenCalled());
  expect(onFiles.mock.calls[0]![0][0]).toMatchObject({
    filename: "rapport.pdf",
    meta: { kind: "report" },
  });
});
