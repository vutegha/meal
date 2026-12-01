import { useMutation, useQuery } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";

import { Button, ErrorText } from "@/components/ui";
import { download, translationsApi, type TranslatableDocument } from "@/lib/api";
import { projectQuery } from "@/lib/queries";
import { useOnline } from "@/lib/useOnline";

import { JobProgress } from "./JobProgress";
import { useJob } from "./useJob";

/**
 * Traduit le document dans l'autre langue (anglais pour un projet en français, et inversement)
 * pour un bailleur ; l'original reste inchangé et la traduction se télécharge en Word ou PDF.
 */
export function TranslateButton({
  orgId,
  projectId,
  document,
  documentId,
  disabled = false,
}: {
  orgId: string;
  projectId: string;
  document: TranslatableDocument;
  documentId: string;
  disabled?: boolean;
}) {
  const { t } = useTranslation();
  const online = useOnline();
  const project = useQuery(projectQuery(orgId, projectId));
  const target = project.data?.language === "en" ? "fr" : "en";
  const job = useJob(orgId, () => undefined);
  const start = useMutation({
    mutationFn: () => translationsApi.start(orgId, projectId, document, documentId, target),
    onSuccess: job.start,
  });
  const exportFile = useMutation({
    mutationFn: ({ id, format }: { id: string; format: "docx" | "pdf" }) =>
      download(
        translationsApi.exportPath(orgId, projectId, id, format),
        `${document}-${target.toUpperCase()}.${format}`,
      ),
  });
  const busy = start.isPending || job.running;
  const done = job.job?.status === "succeeded" ? job.job : null;
  const language = t(`translate.languages.${target}`);

  return (
    <div className="flex flex-wrap items-center gap-2">
      <Button
        variant="ghost"
        onClick={() => start.mutate()}
        disabled={busy || disabled || !online}
        title={disabled ? t("translate.saveFirst") : t("translate.hint")}
      >
        🌐 {t("translate.run", { language })}
      </Button>
      {done && (
        <>
          <span className="text-sm text-slate-600">{t("translate.ready", { language })}</span>
          <Button
            variant="ghost"
            onClick={() => exportFile.mutate({ id: done.id, format: "docx" })}
          >
            ⬇ Word
          </Button>
          <Button variant="ghost" onClick={() => exportFile.mutate({ id: done.id, format: "pdf" })}>
            ⬇ PDF
          </Button>
        </>
      )}
      {busy && (
        <JobProgress
          className="w-full"
          label={t("translate.running", { language })}
          job={job.job}
        />
      )}
      <ErrorText error={start.error ?? job.error ?? exportFile.error} />
    </div>
  );
}
