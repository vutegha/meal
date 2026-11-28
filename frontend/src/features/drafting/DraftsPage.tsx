import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate } from "@tanstack/react-router";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { Badge, Button, Card, ErrorText } from "@/components/ui";
import { useCurrentOrg } from "@/features/orgs/useCurrentOrg";
import { draftingApi, draftingRights, type DraftInput, hasDrafting } from "@/lib/drafting";
import { draftingKey, draftsQuery } from "@/lib/queries";

import { DraftForm } from "./DraftForm";
import { DraftingCredits } from "./DraftingCredits";
import { OptionNotice } from "./OptionNotice";

/** Brouillons de notes conceptuelles et de propositions de l'espace, et création d'un nouveau. */
export function DraftsPage() {
  const { t, i18n } = useTranslation();
  const { orgId, org, role } = useCurrentOrg();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const canRead = draftingRights.read(role);
  const enabled = hasDrafting(org);
  const canWrite = enabled && draftingRights.write(role);
  const drafts = useQuery({ ...draftsQuery(orgId), enabled: canRead });
  const [open, setOpen] = useState(false);
  const dates = new Intl.DateTimeFormat(i18n.language, { dateStyle: "medium" });

  const create = useMutation({
    mutationFn: (body: DraftInput) => draftingApi.create(orgId, body),
    onSuccess: async (draft) => {
      setOpen(false);
      await queryClient.invalidateQueries({ queryKey: draftingKey(orgId) });
      await navigate({
        to: "/orgs/$orgId/drafting/$draftId",
        params: { orgId, draftId: draft.id },
      });
    },
  });

  if (!canRead)
    return (
      <Card>
        <p className="text-sm text-slate-600">{t("drafting.noAccess")}</p>
      </Card>
    );

  return (
    <>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-xl font-semibold">{t("drafting.title")}</h1>
        {canWrite && <Button onClick={() => setOpen((v) => !v)}>+ {t("drafting.new")}</Button>}
      </div>
      <div className="space-y-1">
        <p className="max-w-3xl text-sm text-slate-600">{t("drafting.intro")}</p>
        {enabled && <DraftingCredits orgId={orgId} />}
      </div>
      {!enabled && <OptionNotice orgId={orgId} />}

      {open && (
        <Card title={t("drafting.new")}>
          <DraftForm
            initial={{
              title: "",
              donor: "",
              language: i18n.language === "en" ? "en" : "fr",
              brief: "",
            }}
            submitLabel={t("drafting.create")}
            pending={create.isPending}
            error={create.error}
            onSubmit={(values) => create.mutate(values)}
            onCancel={() => setOpen(false)}
          />
        </Card>
      )}

      <Card>
        <ErrorText error={drafts.error} />
        {drafts.isPending ? (
          <p className="text-sm text-slate-500">{t("common.loading")}</p>
        ) : drafts.data?.length ? (
          <ul className="divide-y divide-slate-100">
            {drafts.data.map((draft) => (
              <li key={draft.id}>
                <Link
                  to="/orgs/$orgId/drafting/$draftId"
                  params={{ orgId, draftId: draft.id }}
                  className="flex flex-wrap items-center gap-x-3 gap-y-1 rounded-md px-2 py-3 hover:bg-slate-50"
                >
                  <span className="min-w-48 flex-1">
                    <span className="block font-medium">{draft.title}</span>
                    <span className="block text-xs text-slate-500">
                      {[
                        draft.donor,
                        t(`drafting.languages.${draft.language}`),
                        t("drafting.updated", { date: dates.format(new Date(draft.updated_at)) }),
                      ]
                        .filter(Boolean)
                        .join(" · ")}
                    </span>
                  </span>
                  {draft.proposed > 0 && (
                    <Badge tone="warning">{t("drafting.waiting", { count: draft.proposed })}</Badge>
                  )}
                  <span className="text-sm text-slate-600">
                    {t("drafting.progress", { validated: draft.validated, total: draft.sections })}
                  </span>
                </Link>
              </li>
            ))}
          </ul>
        ) : (
          !drafts.error && (
            <p className="text-sm text-slate-500">
              {t(canWrite ? "drafting.emptyHint" : "drafting.empty")}
            </p>
          )
        )}
      </Card>
    </>
  );
}
