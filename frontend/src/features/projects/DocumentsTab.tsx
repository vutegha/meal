import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useNavigate, useSearch } from "@tanstack/react-router";
import { type ChangeEvent, type FormEvent, useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";

import { Button, Card, ErrorText } from "@/components/ui";
import { useCurrentOrg } from "@/features/orgs/useCurrentOrg";
import {
  aiApi,
  type Job,
  type Project,
  type Proposal,
  type SearchHit,
  type SourceDocument,
} from "@/lib/api";
import { permissions } from "@/lib/permissions";
import { documentsQuery, proposalsQuery } from "@/lib/queries";

import { ProposalReview } from "./ProposalReview";
import { useInvalidateProject } from "./useInvalidateProject";
import { JobProgress } from "./JobProgress";
import { useJob } from "./useJob";

export const ACCEPT = ".pdf,.docx,.xlsx,.txt,.md,.jpg,.jpeg,.png";

function formatSize(bytes: number, language: string): string {
  const units = ["o", "Ko", "Mo"];
  let value = bytes;
  let unit = 0;
  while (value >= 1024 && unit < units.length - 1) {
    value /= 1024;
    unit += 1;
  }
  return `${new Intl.NumberFormat(language, { maximumFractionDigits: 1 }).format(value)} ${units[unit]}`;
}

/** Vrai si la proposition a été faite sur exactement ces documents lisibles. */
function sameDocuments(proposal: Proposal, ready: SourceDocument[]): boolean {
  const same = (a: string[], b: string[]) =>
    a.length === b.length && [...a].sort().every((value, i) => value === [...b].sort()[i]);
  const hashes = proposal.payload.source_hashes;
  if (hashes?.length)
    return same(
      hashes,
      ready.map((d) => d.sha256),
    );
  // Propositions antérieures aux empreintes : comparaison par nom de fichier.
  return same(
    proposal.payload.documents ?? [],
    ready.map((d) => d.filename),
  );
}

/** Surligne les passages « … » renvoyés par ts_headline, sans injecter de HTML. */
function Snippet({ text }: { text: string }) {
  return (
    <>
      {text.split(/(«[^»]*»)/).map((part, index) =>
        part.startsWith("«") ? (
          <mark key={index} className="rounded bg-amber-100 px-0.5">
            {part.slice(1, -1)}
          </mark>
        ) : (
          part
        ),
      )}
    </>
  );
}

function DocumentRow({
  document,
  orgId,
  projectId,
  canPlan,
}: {
  document: SourceDocument;
  orgId: string;
  projectId: string;
  canPlan: boolean;
}) {
  const { t, i18n } = useTranslation();
  const invalidate = useInvalidateProject(orgId, projectId);
  const remove = useMutation({
    mutationFn: () => aiApi.deleteDocument(orgId, projectId, document.id),
    onSuccess: invalidate,
  });
  const statusStyle = {
    uploaded: "bg-slate-100 text-slate-700",
    ocr: "bg-amber-100 text-amber-800",
    extracted: "bg-emerald-100 text-emerald-800",
    failed: "bg-red-100 text-red-800",
  }[document.status];
  return (
    <li className="flex flex-wrap items-center gap-x-3 gap-y-1 py-2 text-sm">
      <span className="min-w-0 flex-1 truncate font-medium">{document.filename}</span>
      <span className="text-xs text-slate-500">
        {formatSize(document.size_bytes, i18n.language)}
        {document.page_count > 0 && ` · ${t("documents.pages", { count: document.page_count })}`}
      </span>
      <span className={`rounded px-1.5 py-0.5 text-xs font-medium ${statusStyle}`}>
        {t(`documents.status.${document.status}`)}
      </span>
      {canPlan && (
        <button
          className="rounded px-1.5 text-xs text-red-700 hover:bg-red-50"
          onClick={() => {
            if (window.confirm(t("documents.confirmDelete"))) remove.mutate();
          }}
        >
          {t("logframe.delete")}
        </button>
      )}
      {document.error && (
        <p
          className={`w-full text-xs ${document.status === "failed" ? "text-red-700" : "text-amber-800"}`}
        >
          {document.error}
        </p>
      )}
      <ErrorText error={remove.error} />
    </li>
  );
}

function Search({ orgId, projectId }: { orgId: string; projectId: string }) {
  const { t } = useTranslation();
  const [query, setQuery] = useState("");
  const search = useMutation({ mutationFn: (q: string) => aiApi.search(orgId, projectId, q) });
  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (query.trim().length >= 2) search.mutate(query.trim());
  };
  return (
    <div className="mt-4 border-t border-slate-100 pt-4">
      <form onSubmit={submit} className="flex gap-2">
        <input
          type="search"
          aria-label={t("documents.search")}
          placeholder={t("documents.searchPlaceholder")}
          className="min-w-0 flex-1 rounded-md border border-slate-300 px-3 py-1.5 text-sm"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
        />
        <Button type="submit" variant="ghost" disabled={search.isPending}>
          {t("documents.search")}
        </Button>
      </form>
      <ErrorText error={search.error} />
      {search.data &&
        (search.data.length ? (
          <ul className="mt-3 space-y-2">
            {search.data.map((hit: SearchHit) => (
              <li key={`${hit.document_id}-${hit.page}`} className="text-sm">
                <p className="text-xs text-slate-500">
                  {hit.filename} · {t("documents.page", { page: hit.page })}
                  {hit.semantic && (
                    <span
                      className="ml-2 rounded-full bg-brand-50 px-1.5 py-0.5 text-brand-800"
                      title={t("documents.semanticHint")}
                    >
                      ≈ {t("documents.semantic")}
                    </span>
                  )}
                </p>
                <p className="text-slate-700">
                  … <Snippet text={hit.snippet} /> …
                </p>
              </li>
            ))}
          </ul>
        ) : (
          <p className="mt-3 text-sm text-slate-500">{t("documents.noResult")}</p>
        ))}
    </div>
  );
}

export function DocumentsTab({ orgId, project }: { orgId: string; project: Project }) {
  const { t, i18n } = useTranslation();
  const projectId = project.id;
  const { role } = useCurrentOrg();
  const canPlan = permissions.plan(role);
  const queryClient = useQueryClient();
  const invalidate = useInvalidateProject(orgId, projectId);
  const input = useRef<HTMLInputElement>(null);
  const documents = useQuery(documentsQuery(orgId, projectId));
  const proposals = useQuery(proposalsQuery(orgId, projectId));

  const upload = useMutation({
    mutationFn: async (files: File[]) => {
      for (const file of files) await aiApi.upload(orgId, projectId, file);
    },
    onSettled: invalidate,
  });
  const onFiles = (event: ChangeEvent<HTMLInputElement>) => {
    const files = Array.from(event.target.files ?? []);
    event.target.value = "";
    if (files.length) upload.mutate(files);
  };

  const job = useJob(orgId, () =>
    queryClient.invalidateQueries({ queryKey: proposalsQuery(orgId, projectId).queryKey }),
  );
  // Variable de la mutation : vraie quand l'extraction démarre d'elle-même à la création.
  const extract = useMutation<Job, Error, boolean>({
    mutationFn: () => aiApi.extract(orgId, projectId),
    onSuccess: job.start,
  });
  const running = extract.isPending || job.running;

  const pending = proposals.data?.find((p) => p.status === "pending");
  const history = proposals.data?.filter((p) => p.status !== "pending") ?? [];
  const ready = documents.data?.filter((d) => d.status === "extracted") ?? [];
  const readyCount = ready.length;
  // Dernière proposition enregistrée : son rapport reste consultable pour les ajustements.
  const lastApplied = proposals.data?.find((p) => p.status === "applied");
  // Crédits Trasséo : une proposition en attente ou enregistrée couvre déjà ces documents.
  const alreadyExtracted =
    readyCount > 0 &&
    (proposals.data ?? []).some((p) => p.status !== "rejected" && sameDocuments(p, ready));
  const [applied, setApplied] = useState(false);

  // Création du projet avec ses documents : dès que leur texte est lu (pages scannées
  // comprises), l'extraction démarre sans attendre de clic.
  const navigate = useNavigate();
  const { setup } = useSearch({ from: "/orgs/$orgId/projects/$projectId" });
  const reading = documents.data?.some((d) => d.status === "ocr") ?? true;
  const autoStarted = extract.variables === true;
  const { mutate: startExtraction, isPending: starting } = extract;
  useEffect(() => {
    if (!setup || !canPlan || reading || proposals.isPending || starting) return;
    void navigate({ to: ".", search: (prev) => ({ ...prev, setup: undefined }), replace: true });
    if (readyCount > 0 && !pending && !alreadyExtracted) startExtraction(true);
  }, [
    setup,
    canPlan,
    reading,
    proposals.isPending,
    starting,
    readyCount,
    pending,
    alreadyExtracted,
    startExtraction,
    navigate,
  ]);
  const dates = new Intl.DateTimeFormat(i18n.language, { dateStyle: "short", timeStyle: "short" });

  return (
    <>
      <Card title={t("documents.title")}>
        <p className="mb-3 text-sm text-slate-600">{t("documents.intro")}</p>
        {canPlan && (
          <div className="mb-3 flex flex-wrap items-center gap-2">
            <input
              ref={input}
              type="file"
              multiple
              accept={ACCEPT}
              className="hidden"
              onChange={onFiles}
              aria-label={t("documents.upload")}
            />
            <Button
              variant="ghost"
              onClick={() => input.current?.click()}
              disabled={upload.isPending}
            >
              ⬆ {upload.isPending ? t("documents.uploading") : t("documents.upload")}
            </Button>
            <span className="text-xs text-slate-500">{t("documents.formats")}</span>
          </div>
        )}
        <ErrorText error={upload.error} />
        {documents.isPending ? (
          <p className="text-sm text-slate-500">{t("common.loading")}</p>
        ) : documents.data?.length ? (
          <ul className="divide-y divide-slate-100">
            {documents.data.map((document) => (
              <DocumentRow
                key={document.id}
                document={document}
                orgId={orgId}
                projectId={projectId}
                canPlan={canPlan}
              />
            ))}
          </ul>
        ) : (
          <p className="text-sm text-slate-500">{t("documents.empty")}</p>
        )}
        {readyCount > 0 && <Search orgId={orgId} projectId={projectId} />}
      </Card>

      <Card title={t("proposal.title")}>
        {canPlan && !pending && (
          <div className="mb-3 flex flex-wrap items-center gap-3">
            <Button
              onClick={() => extract.mutate(false)}
              disabled={running || readyCount === 0 || alreadyExtracted}
              title={alreadyExtracted ? t("proposal.alreadyExtracted") : undefined}
            >
              ✨ {t("proposal.extract")}
            </Button>
            {running && (
              <JobProgress className="w-full sm:w-80" label={t("proposal.running")} job={job.job} />
            )}
            {readyCount === 0 && (
              <span className="text-sm text-slate-500">{t("proposal.needDocument")}</span>
            )}
            {alreadyExtracted && !running && (
              <span className="text-sm text-slate-500">{t("proposal.alreadyExtracted")}</span>
            )}
          </div>
        )}
        {autoStarted && running && (
          <p className="mb-3 rounded-md bg-brand-50 px-3 py-2 text-sm text-brand-800">
            {t("proposal.autoStarted")}
          </p>
        )}
        {applied && !pending && (
          <div
            role="status"
            className="mb-3 rounded-md border border-emerald-200 bg-emerald-50 p-3 text-sm"
          >
            <p className="font-medium text-emerald-900">{t("proposal.applied")}</p>
            <p className="mt-0.5 text-emerald-900">{t("proposal.appliedNext")}</p>
            <div className="mt-2 flex flex-wrap gap-2">
              <Button onClick={() => navigate({ to: ".", search: { tab: "schedule" } })}>
                {t("proposal.goSchedule")}
              </Button>
              <Button
                variant="ghost"
                onClick={() => navigate({ to: ".", search: { tab: "logframe" } })}
              >
                {t("proposal.goLogframe")}
              </Button>
            </div>
          </div>
        )}
        <ErrorText error={extract.error} />
        <ErrorText error={job.error} />
        {pending ? (
          <ProposalReview
            key={pending.id}
            orgId={orgId}
            projectId={projectId}
            proposal={pending}
            currency={pending.payload.currency ?? project.currency}
            canPlan={canPlan}
            onApplied={() => setApplied(true)}
          />
        ) : (
          !running &&
          !applied &&
          !lastApplied && <p className="text-sm text-slate-500">{t("proposal.none")}</p>
        )}
        {lastApplied && (
          <details
            key={lastApplied.id}
            open={!pending}
            className="mt-4 rounded-md border border-slate-200 p-3"
          >
            <summary className="cursor-pointer text-sm font-semibold">
              {t("proposal.report", {
                date: dates.format(new Date(lastApplied.reviewed_at ?? lastApplied.created_at)),
              })}
            </summary>
            <p className="mb-3 mt-1 text-xs text-slate-500">
              {t("proposal.reportHint")}
              {lastApplied.payload.documents.length > 0 &&
                ` ${t("proposal.reportDocuments", {
                  documents: lastApplied.payload.documents.join(", "),
                })}`}
            </p>
            {/* Juste après l'enregistrement, le bandeau ci-dessus porte déjà ces liens. */}
            {!applied && (
              <div className="mb-3 flex flex-wrap gap-2">
                <Button
                  variant="ghost"
                  onClick={() => navigate({ to: ".", search: { tab: "logframe" } })}
                >
                  {t("proposal.goLogframe")}
                </Button>
                <Button
                  variant="ghost"
                  onClick={() => navigate({ to: ".", search: { tab: "indicators" } })}
                >
                  {t("proposal.goIndicators")}
                </Button>
                <Button
                  variant="ghost"
                  onClick={() => navigate({ to: ".", search: { tab: "schedule" } })}
                >
                  {t("proposal.goSchedule")}
                </Button>
              </div>
            )}
            <ProposalReview
              orgId={orgId}
              projectId={projectId}
              proposal={lastApplied}
              currency={lastApplied.payload.currency ?? project.currency}
              canPlan={false}
              readOnly
            />
          </details>
        )}
        {history.length > 0 && (
          <ul className="mt-4 space-y-1 border-t border-slate-100 pt-3 text-xs text-slate-500">
            {history.map((p) => (
              <li key={p.id}>
                {dates.format(new Date(p.created_at))} · {t(`proposal.status.${p.status}`)}
              </li>
            ))}
          </ul>
        )}
      </Card>
    </>
  );
}
