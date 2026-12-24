import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useId, useState } from "react";
import { useTranslation } from "react-i18next";

import { Icon } from "@/components/icons";
import { Button, Card, ErrorText } from "@/components/ui";
import {
  DOCUMENT_KEYS,
  type DocumentKey,
  type DocumentState,
  type EvidenceKind,
  type ExecutionDetail,
  executionsApi,
} from "@/lib/api";
import { filesToSend } from "@/lib/filesToSend";
import { type FileToSend, queueEvidence, syncOutbox } from "@/lib/outbox";
import { executionReportsQuery, myDayQuery } from "@/lib/queries";
import { cn } from "@/lib/utils";

import { JobProgress } from "./JobProgress";
import type { ReportGeneration } from "./useReportGeneration";

/** Type de pièce qui répond à chaque document ; le déroulement, lui, s'écrit dans la fiche. */
const KIND_OF: Partial<Record<DocumentKey, EvidenceKind>> = {
  activity_report: "report",
  study_report: "study",
  minutes: "minutes",
  attendance: "attendance",
  photos: "photo",
};
const DOCUMENTS = ".pdf,.docx,.xlsx,.txt,.md,image/*";

const STATE_STYLE: Record<DocumentState, string> = {
  missing: "bg-amber-100 text-amber-900",
  to_validate: "bg-sky-100 text-sky-900",
  done: "bg-emerald-100 text-emerald-800",
};

/** Une ligne par document : attendu ou non, où il en est, et de quoi le joindre. */
function DocumentRows({
  expected,
  stateOf,
  onExpected,
  onFiles,
  busy,
}: {
  expected: DocumentKey[];
  stateOf: (key: DocumentKey) => DocumentState;
  /** Absent : la liste se lit seulement. */
  onExpected?: (keys: DocumentKey[]) => void;
  onFiles?: (files: FileToSend[]) => void;
  busy?: boolean;
}) {
  const { t } = useTranslation();
  const [error, setError] = useState<unknown>(null);
  const id = useId();
  const add = async (list: FileList | null, kind: EvidenceKind) => {
    setError(null);
    try {
      onFiles?.(await filesToSend(list, kind));
    } catch (e) {
      setError(e);
    }
  };
  const rows = onExpected ? DOCUMENT_KEYS : DOCUMENT_KEYS.filter((key) => expected.includes(key));
  return (
    <>
      <ul className="divide-y divide-slate-100">
        {rows.map((key) => {
          const wanted = expected.includes(key);
          const state = stateOf(key);
          const kind = KIND_OF[key];
          return (
            <li key={key} className="flex min-h-11 flex-wrap items-center gap-x-3 gap-y-1 py-1.5">
              {onExpected && (
                <input
                  id={`${id}-${key}`}
                  type="checkbox"
                  className="size-4 shrink-0 accent-brand-700"
                  checked={wanted}
                  disabled={busy}
                  onChange={(e) =>
                    onExpected(
                      DOCUMENT_KEYS.filter((k) =>
                        k === key ? e.target.checked : expected.includes(k),
                      ),
                    )
                  }
                />
              )}
              <label
                htmlFor={onExpected && `${id}-${key}`}
                className={cn(
                  "min-w-0 flex-1 text-sm",
                  wanted ? "text-slate-900" : "text-slate-500",
                )}
              >
                {t(`expectedDocs.keys.${key}`)}
              </label>
              {(wanted || state !== "missing") && (
                <span
                  className={cn("rounded px-1.5 py-0.5 text-xs font-medium", STATE_STYLE[state])}
                >
                  {t(`expectedDocs.states.${state}`)}
                </span>
              )}
              {wanted && state === "missing" && !kind && onFiles && (
                <span className="w-full pl-7 text-xs text-slate-500">
                  {t("expectedDocs.progressHint")}
                </span>
              )}
              {wanted && kind && state !== "done" && onFiles && (
                <label
                  className={cn(
                    "inline-flex cursor-pointer items-center gap-1 rounded-md border border-slate-200 bg-white px-2 py-1 text-xs font-medium text-slate-700 focus-within:ring-2 focus-within:ring-brand-600 hover:bg-slate-50",
                    busy && "pointer-events-none opacity-50",
                  )}
                >
                  <Icon name="upload" className="size-3.5" />
                  {t(state === "missing" ? "expectedDocs.attach" : "expectedDocs.replace")}
                  <input
                    type="file"
                    multiple={kind === "photo"}
                    accept={kind === "photo" ? "image/*" : DOCUMENTS}
                    aria-label={t("expectedDocs.attachNamed", {
                      name: t(`expectedDocs.keys.${key}`),
                    })}
                    className="sr-only"
                    disabled={busy}
                    onChange={(e) => {
                      const { files } = e.target;
                      void add(files, kind).finally(() => {
                        e.target.value = "";
                      });
                    }}
                  />
                </label>
              )}
            </li>
          );
        })}
      </ul>
      <ErrorText error={error} />
    </>
  );
}

/** Dans le formulaire d'exécution : ce qui est attendu, et ce qui manque encore. */
export function ExpectedDocumentsField({
  expected,
  onExpected,
  files,
  onFiles,
  hasNotes,
  hasAttendance,
  completed,
}: {
  expected: DocumentKey[];
  onExpected: (keys: DocumentKey[]) => void;
  files: FileToSend[];
  onFiles: (files: FileToSend[]) => void;
  hasNotes: boolean;
  hasAttendance: boolean;
  completed: boolean;
}) {
  const { t } = useTranslation();
  const stateOf = (key: DocumentKey): DocumentState => {
    const kind = KIND_OF[key];
    const there = kind
      ? files.some((f) => f.meta.kind === kind) || (key === "attendance" && hasAttendance)
      : hasNotes;
    if (!there) return "missing";
    return key === "activity_report" ? "to_validate" : "done";
  };
  const remaining = expected.some((key) => stateOf(key) !== "done");
  return (
    <fieldset className="rounded-md border border-slate-200 p-3">
      <legend className="px-1 text-sm font-medium text-slate-700">{t("expectedDocs.title")}</legend>
      <p className="mb-1 text-xs text-slate-500">{t("expectedDocs.formHint")}</p>
      <DocumentRows
        expected={expected}
        stateOf={stateOf}
        onExpected={onExpected}
        onFiles={(added) => onFiles([...files, ...added])}
      />
      {completed && remaining && (
        <p className="mt-2 rounded-md bg-amber-50 p-2 text-xs text-amber-900">
          {t("expectedDocs.staysOpen")}
        </p>
      )}
    </fieldset>
  );
}

/** Sur la fiche d'une exécution : documents transmis ou manquants, rapport proposé, validation. */
export function ExpectedDocumentsCard({
  orgId,
  projectId,
  detail,
  canCollect,
  generation,
}: {
  orgId: string;
  projectId: string;
  detail: ExecutionDetail;
  canCollect: boolean;
  generation: ReportGeneration;
}) {
  const { t, i18n } = useTranslation();
  const queryClient = useQueryClient();
  const reports = useQuery(executionReportsQuery(orgId, projectId, detail.id));
  const refresh = () =>
    Promise.all([
      queryClient.invalidateQueries({ queryKey: ["orgs", orgId, "projects", projectId] }),
      queryClient.invalidateQueries({ queryKey: myDayQuery(orgId).queryKey }),
    ]);
  const [queued, setQueued] = useState(false);
  const change = useMutation({
    mutationFn: (keys: DocumentKey[]) =>
      executionsApi.update(orgId, projectId, detail.id, { expected_documents: keys }),
    onSuccess: refresh,
  });
  const validate = useMutation({
    mutationFn: (validated: boolean) =>
      executionsApi.validateReport(orgId, projectId, detail.id, validated),
    onSuccess: refresh,
  });
  const attach = useMutation({
    networkMode: "always",
    mutationFn: async (files: FileToSend[]) => {
      await queueEvidence(orgId, projectId, detail.id, files);
      const result = navigator.onLine ? await syncOutbox() : { offline: true };
      setQueued(result.offline);
      if (!result.offline) await refresh();
    },
  });

  // Fiche gardée hors connexion par une version précédente : pas encore de liste.
  const documents = detail.documents ?? [];
  const expected = documents.filter((d) => d.expected).map((d) => d.key);
  const states = new Map(documents.map((d) => [d.key, d.state]));
  const report = states.get("activity_report");
  const written = reports.data?.[0];
  const remaining = documents.some((d) => d.expected && d.state !== "done");
  // De quoi rédiger : au moins un document ou un enregistrement, ou le déroulement.
  const material =
    detail.notes.trim() !== "" ||
    detail.evidence.some((e) => e.kind !== "photo" && e.kind !== "video");
  const propose = detail.can_validate_report && reports.isSuccess && !written && material;

  return (
    <Card title={t("expectedDocs.title")}>
      <DocumentRows
        expected={expected}
        stateOf={(key) => states.get(key) ?? "missing"}
        onExpected={canCollect ? (keys) => change.mutate(keys) : undefined}
        onFiles={canCollect ? (files) => files.length && attach.mutate(files) : undefined}
        busy={change.isPending || attach.isPending}
      />
      {queued && <p className="mt-2 text-sm text-amber-800">{t("execution.queued")}</p>}
      {detail.status === "completed" && remaining && (
        <p className="mt-3 rounded-md bg-amber-50 p-3 text-sm text-amber-900">
          {t("expectedDocs.staysOpen")}
        </p>
      )}

      {(propose || generation.busy) && (
        <div className="mt-3 rounded-md border border-brand-100 bg-brand-50/50 p-3">
          <p className="text-sm font-medium text-brand-900">{t("expectedDocs.proposeTitle")}</p>
          <p className="mt-0.5 mb-2 text-sm text-slate-600">{t("expectedDocs.proposeHint")}</p>
          {generation.busy ? (
            <JobProgress label={t("report.running")} job={generation.job} />
          ) : (
            <Button onClick={generation.start}>
              <Icon name="sparkles" />
              {t("expectedDocs.propose")}
            </Button>
          )}
        </div>
      )}

      {report === "to_validate" && detail.can_validate_report && !generation.busy && (
        <div className="mt-3 flex flex-wrap items-center gap-3 rounded-md border border-sky-200 bg-sky-50 p-3">
          <p className="min-w-60 flex-1 text-sm text-sky-950">
            {t(
              written?.status === "draft"
                ? "expectedDocs.validateDraft"
                : "expectedDocs.validateHint",
            )}
          </p>
          <Button onClick={() => validate.mutate(true)} disabled={validate.isPending}>
            {t("expectedDocs.validate")}
          </Button>
        </div>
      )}
      {report === "done" && detail.report_validated_at && (
        <p className="mt-3 text-xs text-slate-600">
          {t("expectedDocs.validatedOn", {
            date: new Date(detail.report_validated_at).toLocaleDateString(i18n.language, {
              dateStyle: "long",
            }),
          })}
          {/* Un rapport soumis ou approuvé se rouvre depuis le rapport lui-même. */}
          {detail.can_validate_report && (!written || written.status === "draft") && (
            <button
              type="button"
              className="ml-2 text-brand-700 underline"
              onClick={() => validate.mutate(false)}
              disabled={validate.isPending}
            >
              {t("expectedDocs.unvalidate")}
            </button>
          )}
        </p>
      )}
      <ErrorText error={change.error ?? attach.error ?? validate.error ?? generation.error} />
    </Card>
  );
}
