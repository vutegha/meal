import { useMutation } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { Markdown } from "@/components/Markdown";
import { Button, ErrorText } from "@/components/ui";
import { torApi } from "@/lib/api";

import { JobProgress } from "./JobProgress";
import { useJob } from "./useJob";

/** « Élaborer plus » : Trasséo propose une version approfondie d'une section, à garder ou non. */
export function ElaborateSection({
  orgId,
  projectId,
  torId,
  sectionKey,
  disabledReason,
  beforeStart,
  onAccept,
}: {
  orgId: string;
  projectId: string;
  torId: string;
  sectionKey: string;
  /** Raison pour laquelle on ne peut pas lancer (modifications non enregistrées). */
  disabledReason?: string;
  /** Enregistre d'abord les modifications en cours : Trasséo part du texte enregistré. */
  beforeStart?: () => Promise<unknown>;
  onAccept: (content: string, mode: "replace" | "append") => void;
}) {
  const { t } = useTranslation();
  const [open, setOpen] = useState(false);
  const [instructions, setInstructions] = useState("");
  const [proposal, setProposal] = useState<{ content: string; missing: string[] } | null>(null);
  const job = useJob(orgId, (done) => {
    setProposal({
      content: String(done.result.content ?? ""),
      missing: (done.result.missing_information as string[] | undefined) ?? [],
    });
  });
  const start = useMutation({
    mutationFn: async () => {
      await beforeStart?.();
      return torApi.elaborate(orgId, projectId, torId, sectionKey, instructions.trim());
    },
    onSuccess: (started) => {
      setProposal(null);
      job.start(started);
    },
  });
  const busy = start.isPending || job.running;
  const close = () => {
    setOpen(false);
    setProposal(null);
    setInstructions("");
  };

  if (!open)
    return (
      <button
        type="button"
        className="mt-1 text-xs font-medium text-brand-700 hover:underline disabled:text-slate-400 disabled:no-underline"
        onClick={() => setOpen(true)}
        disabled={!!disabledReason}
        title={disabledReason}
      >
        ✨ {t("tor.elaborate")}
      </button>
    );

  return (
    <div className="mt-2 space-y-2 rounded-md border border-brand-100 bg-brand-50/40 p-3">
      {!proposal && (
        <>
          <label className="block text-xs font-medium text-slate-700">
            {t("tor.elaborateInstructions")}
            <textarea
              className="mt-1 w-full rounded-md border border-slate-300 px-2 py-1.5 text-sm font-normal"
              rows={2}
              maxLength={2000}
              placeholder={t("tor.elaboratePlaceholder")}
              value={instructions}
              onChange={(e) => setInstructions(e.target.value)}
            />
          </label>
          <div className="flex flex-wrap gap-2">
            <Button onClick={() => start.mutate()} disabled={busy || !!disabledReason}>
              ✨ {t("tor.elaborateStart")}
            </Button>
            <Button variant="ghost" onClick={close} disabled={busy}>
              {t("common.cancel")}
            </Button>
          </div>
          {busy && <JobProgress label={t("tor.elaborating")} job={job.job} />}
        </>
      )}
      {proposal && (
        <>
          <p className="text-xs font-medium text-brand-800">{t("tor.elaborateProposal")}</p>
          <div className="max-h-96 overflow-auto rounded-md bg-white p-3">
            <Markdown source={proposal.content} />
          </div>
          {proposal.missing.length > 0 && (
            <p className="text-xs text-amber-800">
              {t("tor.missing")} : {proposal.missing.join(" ; ")}
            </p>
          )}
          <div className="flex flex-wrap gap-2">
            <Button
              onClick={() => {
                onAccept(proposal.content, "replace");
                close();
              }}
            >
              {t("tor.elaborateReplace")}
            </Button>
            <Button
              variant="outline"
              onClick={() => {
                onAccept(proposal.content, "append");
                close();
              }}
            >
              {t("tor.elaborateAppend")}
            </Button>
            <Button variant="ghost" onClick={() => setProposal(null)}>
              {t("tor.elaborateAgain")}
            </Button>
            <Button variant="ghost" onClick={close}>
              {t("tor.elaborateDiscard")}
            </Button>
          </div>
          <p className="text-xs text-slate-500">{t("tor.elaborateSaveHint")}</p>
        </>
      )}
      <ErrorText error={start.error ?? job.error} />
    </div>
  );
}
