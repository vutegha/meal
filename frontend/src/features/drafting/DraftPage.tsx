import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate, useParams } from "@tanstack/react-router";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { Button, Card, ErrorText } from "@/components/ui";
import { useCurrentOrg } from "@/features/orgs/useCurrentOrg";
import {
  type Draft,
  draftingApi,
  draftingRights,
  type DraftInput,
  hasDrafting,
} from "@/lib/drafting";
import { draftingKey, draftQuery } from "@/lib/queries";

import { DraftForm } from "./DraftForm";
import { DraftingCredits } from "./DraftingCredits";
import { OptionNotice } from "./OptionNotice";
import { SectionCard } from "./SectionCard";

function BackLink({ orgId }: { orgId: string }) {
  const { t } = useTranslation();
  return (
    <Link
      to="/orgs/$orgId/drafting"
      params={{ orgId }}
      className="text-sm text-brand-700 hover:underline"
    >
      ← {t("drafting.back")}
    </Link>
  );
}

/** En-tête d'un brouillon : cadrage, avancement, et le document section par section. */
function DraftView({
  orgId,
  draft,
  enabled,
  canWrite,
  canValidate,
  canDelete,
}: {
  orgId: string;
  draft: Draft;
  enabled: boolean;
  canWrite: boolean;
  canValidate: boolean;
  canDelete: boolean;
}) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [editing, setEditing] = useState(false);
  const total = draft.sections.length;
  const validated = draft.sections.filter((s) => s.status === "validated").length;
  const waiting = draft.sections.filter((s) => s.status === "proposed").length;

  const update = useMutation({
    mutationFn: (body: DraftInput) => draftingApi.update(orgId, draft.id, body),
    onSuccess: async () => {
      setEditing(false);
      await queryClient.invalidateQueries({ queryKey: draftingKey(orgId) });
    },
  });
  const remove = useMutation({
    mutationFn: () => draftingApi.remove(orgId, draft.id),
    onSuccess: async () => {
      await navigate({ to: "/orgs/$orgId/drafting", params: { orgId } });
      await queryClient.invalidateQueries({ queryKey: draftingKey(orgId) });
    },
  });

  return (
    <>
      <BackLink orgId={orgId} />
      {!enabled && <OptionNotice orgId={orgId} compact />}
      <Card>
        <div className="flex flex-wrap items-start gap-2">
          {/* Sur un téléphone, les boutons passent sous le titre au lieu de l'écraser. */}
          <div className="min-w-48 flex-1">
            <h1 className="text-xl font-semibold">{draft.title}</h1>
            <p className="mt-1 text-sm text-slate-600">
              {[
                draft.donor && t("drafting.forDonor", { donor: draft.donor }),
                t(`drafting.languages.${draft.language}`),
              ]
                .filter(Boolean)
                .join(" · ")}
            </p>
          </div>
          {canWrite && !editing && (
            <Button variant="ghost" onClick={() => setEditing(true)}>
              {t("drafting.editBrief")}
            </Button>
          )}
          {canDelete && (
            <Button
              variant="danger"
              disabled={remove.isPending}
              onClick={() => window.confirm(t("drafting.confirmDelete")) && remove.mutate()}
            >
              {t("drafting.delete")}
            </Button>
          )}
        </div>
        <ErrorText error={remove.error} />

        <div className="mt-4">
          <div className="flex flex-wrap justify-between gap-x-3 text-sm">
            <span className="text-slate-600">{t("drafting.progress", { validated, total })}</span>
            {waiting > 0 && (
              <span className="text-amber-800">{t("drafting.waiting", { count: waiting })}</span>
            )}
          </div>
          <div className="mt-1 h-2 rounded-full bg-slate-100">
            <div
              className="h-2 rounded-full bg-brand-600"
              style={{ width: `${total ? (validated / total) * 100 : 0}%` }}
            />
          </div>
        </div>

        <div className="mt-4 border-t border-slate-100 pt-4">
          {editing ? (
            <DraftForm
              initial={{
                title: draft.title,
                donor: draft.donor,
                language: draft.language,
                brief: draft.brief,
              }}
              submitLabel={t("common.save")}
              pending={update.isPending}
              error={update.error}
              onSubmit={(values) => update.mutate(values)}
              onCancel={() => setEditing(false)}
            />
          ) : (
            <>
              <h2 className="text-sm font-semibold text-slate-700">{t("drafting.fields.brief")}</h2>
              {draft.brief ? (
                <p className="mt-1 max-h-48 overflow-y-auto text-sm whitespace-pre-line text-slate-700">
                  {draft.brief}
                </p>
              ) : (
                <p className="mt-1 text-sm text-slate-500">{t("drafting.noBrief")}</p>
              )}
            </>
          )}
        </div>
      </Card>

      {enabled && <DraftingCredits orgId={orgId} />}
      <ol className="space-y-4">
        {draft.sections.map((section) => (
          <li key={section.id}>
            <SectionCard
              orgId={orgId}
              draftId={draft.id}
              section={section}
              canWrite={canWrite}
              canValidate={canValidate}
            />
          </li>
        ))}
      </ol>
    </>
  );
}

/** Un brouillon de note conceptuelle ou de proposition, rédigé et validé section par section. */
export function DraftPage() {
  const { t } = useTranslation();
  const { orgId, org, role } = useCurrentOrg();
  const { draftId } = useParams({ from: "/orgs/$orgId/drafting/$draftId" });
  const canRead = draftingRights.read(role);
  const draft = useQuery({ ...draftQuery(orgId, draftId), enabled: canRead });
  const enabled = hasDrafting(org);

  if (!canRead)
    return (
      <Card>
        <p className="text-sm text-slate-600">{t("drafting.noAccess")}</p>
      </Card>
    );
  if (draft.isPending) return <p className="text-sm text-slate-500">{t("common.loading")}</p>;
  if (!draft.data)
    return (
      <>
        <BackLink orgId={orgId} />
        <ErrorText error={draft.error} />
      </>
    );
  return (
    <DraftView
      // Un autre brouillon repart d'un écran neuf (formulaire de cadrage refermé).
      key={draft.data.id}
      orgId={orgId}
      draft={draft.data}
      enabled={enabled}
      canWrite={enabled && draftingRights.write(role)}
      canValidate={enabled && draftingRights.validate(role)}
      // Supprimer reste possible sans l'option : l'organisation garde la main sur ses textes.
      canDelete={draftingRights.validate(role)}
    />
  );
}
