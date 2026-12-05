import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate, useParams } from "@tanstack/react-router";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { Markdown } from "@/components/Markdown";
import { Badge, Button, Card, ErrorText } from "@/components/ui";
import { useCurrentOrg } from "@/features/orgs/useCurrentOrg";
import { JobProgress } from "@/features/projects/JobProgress";
import { useJob } from "@/features/projects/useJob";
import {
  type Draft,
  type DraftSection,
  draftingApi,
  draftingRights,
  draftQuery,
  draftsQuery,
  isLocked,
  SECTION_TONE,
  sectionVersionsQuery,
} from "@/lib/drafting";

import { DraftingLocked } from "./DraftingLocked";

type Mode = "idle" | "ask" | "edit" | "retouch" | "versions";

const textareaClass =
  "mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm font-normal";

function Versions({
  orgId,
  draftId,
  sectionKey,
}: {
  orgId: string;
  draftId: string;
  sectionKey: string;
}) {
  const { t, i18n } = useTranslation();
  const versions = useQuery(sectionVersionsQuery(orgId, draftId, sectionKey));
  const dates = new Intl.DateTimeFormat(i18n.language, { dateStyle: "medium", timeStyle: "short" });
  if (versions.isPending) return <p className="text-sm text-slate-500">{t("common.loading")}</p>;
  if (!versions.data?.length)
    return <p className="text-sm text-slate-500">{t("drafting.noVersions")}</p>;
  return (
    <ol className="space-y-2">
      {versions.data.map((version) => (
        <li key={version.id} className="rounded-md bg-slate-50 p-3">
          <p className="mb-1 text-xs text-slate-500">
            v{version.version} · {t(`drafting.origins.${version.origin}`)} ·{" "}
            {dates.format(new Date(version.created_at))}
          </p>
          <Markdown source={version.content} />
        </li>
      ))}
    </ol>
  );
}

function SectionCard({
  draft,
  section,
  editable,
}: {
  draft: Draft;
  section: DraftSection;
  editable: boolean;
}) {
  const { t } = useTranslation();
  const { orgId, role } = useCurrentOrg();
  const queryClient = useQueryClient();
  const [mode, setMode] = useState<Mode>("idle");
  const [text, setText] = useState("");
  const canWrite = editable && draftingRights.write(role);
  const canValidate = editable && draftingRights.validate(role);
  const refresh = (updated?: Draft) => {
    if (updated) queryClient.setQueryData(draftQuery(orgId, draft.id).queryKey, updated);
    return queryClient.invalidateQueries({ queryKey: draftQuery(orgId, draft.id).queryKey });
  };
  const done = async (updated: Draft) => {
    setMode("idle");
    setText("");
    await refresh(updated);
  };
  const job = useJob(orgId, () => refresh());
  const write = useMutation({
    mutationFn: (instructions: string) =>
      draftingApi.write(orgId, draft.id, section.key, instructions),
    onSuccess: (started) => {
      setMode("idle");
      setText("");
      job.start(started);
    },
  });
  const accept = useMutation({
    mutationFn: (content?: string) => draftingApi.accept(orgId, draft.id, section.key, content),
    onSuccess: done,
  });
  const reject = useMutation({
    mutationFn: () => draftingApi.reject(orgId, draft.id, section.key),
    onSuccess: done,
  });
  const save = useMutation({
    mutationFn: () => draftingApi.save(orgId, draft.id, section.key, text),
    onSuccess: done,
  });
  const busy = write.isPending || job.running;
  const proposal = section.proposal;
  const open = (next: Mode, initial = "") => {
    setMode(mode === next ? "idle" : next);
    setText(initial);
  };

  return (
    <Card>
      <section aria-labelledby={`section-${section.key}`} className="space-y-3">
        <div className="flex flex-wrap items-center gap-2">
          <h2 id={`section-${section.key}`} className="text-base font-semibold">
            {section.title}
          </h2>
          <Badge tone={SECTION_TONE[section.state]}>{t(`drafting.states.${section.state}`)}</Badge>
          {section.version > 0 && (
            <span className="text-xs text-slate-500">v{section.version}</span>
          )}
        </div>
        {section.guidance && <p className="text-xs text-slate-500">{section.guidance}</p>}
        {section.content ? (
          <Markdown source={section.content} />
        ) : (
          !proposal && <p className="text-sm text-slate-400 italic">{t("drafting.emptySection")}</p>
        )}

        {proposal && (
          <div className="space-y-2 rounded-md border border-amber-200 bg-amber-50 p-3">
            <p className="text-xs font-semibold text-amber-900">
              {proposal.origin === "human"
                ? t("drafting.proposal.human")
                : t("drafting.proposal.ai")}
            </p>
            <Markdown source={proposal.content} />
            {proposal.to_verify.length > 0 && (
              <div>
                <p className="text-xs font-semibold text-amber-900">
                  {t("drafting.proposal.toVerify")}
                </p>
                <ul className="list-disc pl-5 text-sm text-slate-700">
                  {proposal.to_verify.map((item) => (
                    <li key={item}>{item}</li>
                  ))}
                </ul>
              </div>
            )}
            {proposal.questions.length > 0 && (
              <div>
                <p className="text-xs font-semibold text-amber-900">
                  {t("drafting.proposal.questions")}
                </p>
                <ul className="list-disc pl-5 text-sm text-slate-700">
                  {proposal.questions.map((item) => (
                    <li key={item}>{item}</li>
                  ))}
                </ul>
              </div>
            )}
            {canValidate && (
              <div className="flex flex-wrap gap-2">
                <Button onClick={() => accept.mutate(undefined)} disabled={accept.isPending}>
                  {t("drafting.actions.accept")}
                </Button>
                <Button variant="ghost" onClick={() => open("retouch", proposal.content)}>
                  {t("drafting.actions.retouch")}
                </Button>
                <Button variant="ghost" onClick={() => reject.mutate()} disabled={reject.isPending}>
                  {t("drafting.actions.reject")}
                </Button>
              </div>
            )}
            {!canValidate && canWrite && (
              <p className="text-xs text-slate-600">{t("drafting.proposal.waiting")}</p>
            )}
          </div>
        )}

        {busy && <JobProgress label={`✨ ${t("drafting.writing")}`} job={job.job} />}
        <ErrorText error={job.error || write.error || accept.error || reject.error || save.error} />

        <div className="flex flex-wrap gap-2">
          {canWrite && (
            <Button variant="ghost" onClick={() => open("ask")} disabled={busy}>
              ✨{" "}
              {section.content || proposal
                ? t("drafting.actions.rewrite")
                : t("drafting.actions.write")}
            </Button>
          )}
          {canWrite && (
            <Button variant="ghost" onClick={() => open("edit", section.content)}>
              {t("drafting.actions.edit")}
            </Button>
          )}
          {section.version > 0 && (
            <Button variant="ghost" onClick={() => open("versions")}>
              {t("drafting.actions.versions")}
            </Button>
          )}
        </div>

        {mode === "ask" && (
          <div className="space-y-2 rounded-md bg-slate-50 p-3">
            <label className="block text-xs font-medium text-slate-700">
              {t("drafting.instructions")}
              <textarea
                className={textareaClass}
                rows={2}
                placeholder={t("drafting.instructionsPlaceholder")}
                value={text}
                onChange={(e) => setText(e.target.value)}
              />
            </label>
            <p className="text-xs text-slate-500">{t("drafting.oneCredit")}</p>
            <Button onClick={() => write.mutate(text)} disabled={busy}>
              ✨ {t("drafting.actions.send")}
            </Button>
          </div>
        )}
        {(mode === "edit" || mode === "retouch") && (
          <div className="space-y-2">
            <label className="block text-xs font-medium text-slate-700">
              {section.title}
              <textarea
                className={textareaClass}
                rows={10}
                value={text}
                onChange={(e) => setText(e.target.value)}
              />
            </label>
            <div className="flex gap-2">
              {mode === "retouch" ? (
                <Button onClick={() => accept.mutate(text)} disabled={accept.isPending}>
                  {t("drafting.actions.acceptEdited")}
                </Button>
              ) : (
                <Button onClick={() => save.mutate()} disabled={save.isPending}>
                  {canValidate ? t("drafting.actions.saveValidate") : t("drafting.actions.submit")}
                </Button>
              )}
              <Button variant="ghost" onClick={() => setMode("idle")}>
                {t("common.cancel")}
              </Button>
            </div>
          </div>
        )}
        {mode === "versions" && (
          <Versions orgId={orgId} draftId={draft.id} sectionKey={section.key} />
        )}
      </section>
    </Card>
  );
}

export function DraftPage() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const { orgId, role } = useCurrentOrg();
  const { draftId } = useParams({ from: "/orgs/$orgId/drafting/$draftId" });
  const draft = useQuery(draftQuery(orgId, draftId));
  const update = useMutation({
    mutationFn: (status: "archived" | "in_progress") =>
      draftingApi.update(orgId, draftId, { status }),
    onSuccess: (updated) => queryClient.setQueryData(draftQuery(orgId, draftId).queryKey, updated),
  });
  const remove = useMutation({
    mutationFn: () => draftingApi.remove(orgId, draftId),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: draftsQuery(orgId).queryKey });
      await navigate({ to: "/orgs/$orgId/drafting", params: { orgId } });
    },
  });

  if (isLocked(draft.error)) return <DraftingLocked orgId={orgId} />;
  if (draft.isPending) return <p className="text-sm text-slate-500">{t("common.loading")}</p>;
  if (draft.error) return <ErrorText error={draft.error} />;

  const data = draft.data;
  const archived = data.status === "archived";
  const editable = data.editable && !archived;
  const manager = data.editable && draftingRights.validate(role);
  const validated = data.sections.filter((s) => s.state === "validated").length;
  const facts = [
    data.donor && `${t("drafting.fields.donor")} : ${data.donor}`,
    data.zones.length > 0 && `${t("drafting.fields.zones")} : ${data.zones.join(", ")}`,
    data.target_groups.length > 0 &&
      `${t("drafting.fields.targetGroups")} : ${data.target_groups.join(", ")}`,
    data.budget_indicative &&
      `${t("drafting.fields.budget")} : ${data.budget_indicative} ${data.currency}`,
    data.duration_months && `${t("drafting.fields.duration")} : ${data.duration_months}`,
  ].filter(Boolean);

  return (
    <div className="space-y-4">
      <Link
        to="/orgs/$orgId/drafting"
        params={{ orgId }}
        className="text-sm text-brand-700 hover:underline"
      >
        ← {t("drafting.title")}
      </Link>
      <div className="flex flex-wrap items-center gap-2">
        <h1 className="text-2xl font-bold tracking-tight text-slate-900">{data.title}</h1>
        <Badge tone="brand">{t(`drafting.kinds.${data.kind}`)}</Badge>
        {archived && <Badge>{t("drafting.archived")}</Badge>}
        <span className="text-xs text-slate-500">
          {t("drafting.progress", { validated, total: data.sections.length })}
        </span>
        {manager && (
          <div className="ml-auto flex gap-2">
            <Button
              variant="ghost"
              onClick={() => update.mutate(archived ? "in_progress" : "archived")}
              disabled={update.isPending}
            >
              {archived ? t("drafting.actions.reopen") : t("drafting.actions.archive")}
            </Button>
            <Button
              variant="danger"
              onClick={() => window.confirm(t("drafting.confirmDelete")) && remove.mutate()}
              disabled={remove.isPending}
            >
              {t("drafting.actions.delete")}
            </Button>
          </div>
        )}
      </div>
      {!data.editable && (
        <p role="status" className="rounded-md bg-amber-50 px-3 py-2 text-sm text-amber-900">
          {t("drafting.readOnly")}{" "}
          <Link
            to="/orgs/$orgId/billing"
            params={{ orgId }}
            hash="options"
            className="font-medium underline"
          >
            {t("drafting.locked.action")}
          </Link>
        </p>
      )}
      <ErrorText error={update.error || remove.error} />
      {(facts.length > 0 || data.idea) && (
        <Card>
          {facts.length > 0 && <p className="text-sm text-slate-600">{facts.join(" · ")}</p>}
          {data.idea && (
            <p className="mt-2 text-sm whitespace-pre-line text-slate-700">{data.idea}</p>
          )}
        </Card>
      )}
      {data.sections.map((section) => (
        <SectionCard key={section.id} draft={data} section={section} editable={editable} />
      ))}
    </div>
  );
}
