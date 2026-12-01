import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";

import * as api from "@/lib/api";

import { TranslateButton } from "./TranslateButton";

afterEach(() => vi.restoreAllMocks());

it("translates into the other language and offers the download", async () => {
  vi.spyOn(api.projectsApi, "get").mockResolvedValue({ language: "fr" } as api.Project);
  const start = vi.spyOn(api.translationsApi, "start").mockResolvedValue({
    id: "job-1",
    kind: "document_translation",
    status: "succeeded",
    result: {},
    error: "",
    created_at: "2026-12-01T10:00:00Z",
    finished_at: "2026-12-01T10:01:00Z",
  });
  vi.spyOn(api.aiApi, "job").mockResolvedValue({
    id: "job-1",
    kind: "document_translation",
    status: "succeeded",
    result: {},
    error: "",
    created_at: "2026-12-01T10:00:00Z",
    finished_at: "2026-12-01T10:01:00Z",
  });
  const download = vi.spyOn(api, "download").mockResolvedValue();
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <TranslateButton orgId="o1" projectId="p1" document="tor" documentId="t1" />
    </QueryClientProvider>,
  );
  const button = await screen.findByRole("button", { name: /Traduire en anglais/ });
  fireEvent.click(button);
  await waitFor(() => expect(start).toHaveBeenCalledWith("o1", "p1", "tor", "t1", "en"));
  fireEvent.click(await screen.findByRole("button", { name: "⬇ Word" }));
  await waitFor(() =>
    expect(download).toHaveBeenCalledWith(
      "/orgs/o1/projects/p1/translations/job-1/export.docx",
      "tor-EN.docx",
    ),
  );
});
