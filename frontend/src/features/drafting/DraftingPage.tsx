import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate } from "@tanstack/react-router";
import { type FormEvent, useState } from "react";
import { useTranslation } from "react-i18next";

import { Badge, Button, Card, ErrorText, Field, Select } from "@/components/ui";
import { useCurrentOrg } from "@/features/orgs/useCurrentOrg";
import {
  DRAFT_KINDS,
  type DraftKind,
  draftingApi,
  draftingRights,
  draftsQuery,
  isLocked,
} from "@/lib/drafting";

import { DraftingLocked } from "./DraftingLocked";

const splitList = (value: string) =>
  value
    .split(/[,;\n]/)
    .map((v) => v.trim())
    .filter(Boolean);

function NewDraftForm({ orgId, onCancel }: { orgId: string; onCancel: () => void }) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [form, setForm] = useState({
    title: "",
    kind: "proposal" as DraftKind,
    language: "fr",
    donor: "",
    call_reference: "",
    currency: "USD",
    zones: "",
    target_groups: "",
    budget: "",
    duration: "",
    idea: "",
  });
  const set = (key: keyof typeof form) => (value: string) =>
    setForm((current) => ({ ...current, [key]: value }));
  const create = useMutation({
    mutationFn: () =>
      draftingApi.create(orgId, {
        title: form.title,
        kind: form.kind,
        language: form.language,
        donor: form.donor,
        call_reference: form.call_reference,
        currency: form.currency.toUpperCase(),
        zones: splitList(form.zones),
        target_groups: splitList(form.target_groups),
        budget_indicative: form.budget || null,
        duration_months: form.duration ? Number(form.duration) : null,
        idea: form.idea,
      }),
    onSuccess: async (draft) => {
      await queryClient.invalidateQueries({ queryKey: draftsQuery(orgId).queryKey });
      await navigate({
        to: "/orgs/$orgId/drafting/$draftId",
        params: { orgId, draftId: draft.id },
      });
    },
  });
  const submit = (event: FormEvent) => {
    event.preventDefault();
    create.mutate();
  };
  return (
    <Card title={t("drafting.new")}>
      <form onSubmit={submit} className="mt-3 grid gap-3 sm:grid-cols-2">
        <div className="sm:col-span-2">
          <Field
            label={t("drafting.fields.title")}
            required
            value={form.title}
            onChange={(e) => set("title")(e.target.value)}
          />
        </div>
        <Select
          label={t("drafting.fields.kind")}
          value={form.kind}
          onChange={(e) => set("kind")(e.target.value)}
        >
          {DRAFT_KINDS.map((kind) => (
            <option key={kind} value={kind}>
              {t(`drafting.kinds.${kind}`)}
            </option>
          ))}
        </Select>
        <Select
          label={t("drafting.fields.language")}
          value={form.language}
          onChange={(e) => set("language")(e.target.value)}
        >
          <option value="fr">Français</option>
          <option value="en">English</option>
        </Select>
        <Field
          label={t("drafting.fields.donor")}
          value={form.donor}
          onChange={(e) => set("donor")(e.target.value)}
        />
        <Field
          label={t("drafting.fields.callReference")}
          value={form.call_reference}
          onChange={(e) => set("call_reference")(e.target.value)}
        />
        <Field
          label={t("drafting.fields.currency")}
          required
          pattern="[A-Za-z]{3}"
          maxLength={3}
          value={form.currency}
          onChange={(e) => set("currency")(e.target.value)}
        />
        <Field
          label={t("drafting.fields.zones")}
          hint={t("drafting.fields.listHint")}
          value={form.zones}
          onChange={(e) => set("zones")(e.target.value)}
        />
        <Field
          label={t("drafting.fields.targetGroups")}
          hint={t("drafting.fields.listHint")}
          value={form.target_groups}
          onChange={(e) => set("target_groups")(e.target.value)}
        />
        <Field
          label={t("drafting.fields.budget")}
          type="number"
          min={0}
          value={form.budget}
          onChange={(e) => set("budget")(e.target.value)}
        />
        <Field
          label={t("drafting.fields.duration")}
          type="number"
          min={1}
          max={120}
          value={form.duration}
          onChange={(e) => set("duration")(e.target.value)}
        />
        <label className="block text-sm font-medium text-slate-700 sm:col-span-2">
          {t("drafting.fields.idea")}
          <textarea
            className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm font-normal"
            rows={4}
            placeholder={t("drafting.fields.ideaPlaceholder")}
            value={form.idea}
            onChange={(e) => set("idea")(e.target.value)}
          />
        </label>
        <div className="flex gap-2 sm:col-span-2">
          <Button type="submit" disabled={create.isPending}>
            {t("drafting.create")}
          </Button>
          <Button type="button" variant="ghost" onClick={onCancel}>
            {t("common.cancel")}
          </Button>
        </div>
        <ErrorText error={create.error} />
      </form>
    </Card>
  );
}

export function DraftingPage() {
  const { t, i18n } = useTranslation();
  const { orgId, role } = useCurrentOrg();
  const drafts = useQuery(draftsQuery(orgId));
  const [creating, setCreating] = useState(false);
  const dates = new Intl.DateTimeFormat(i18n.language, { dateStyle: "medium" });

  if (isLocked(drafts.error)) return <DraftingLocked orgId={orgId} />;
  if (drafts.isPending) return <p className="text-sm text-slate-500">{t("common.loading")}</p>;
  if (drafts.error) return <ErrorText error={drafts.error} />;

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-3">
        <h1 className="text-2xl font-bold tracking-tight text-slate-900">{t("drafting.title")}</h1>
        {draftingRights.write(role) && !creating && (
          <Button className="ml-auto" onClick={() => setCreating(true)}>
            + {t("drafting.new")}
          </Button>
        )}
      </div>
      <p className="max-w-3xl text-sm text-slate-600">{t("drafting.intro")}</p>
      {creating && <NewDraftForm orgId={orgId} onCancel={() => setCreating(false)} />}
      <Card>
        {drafts.data.length === 0 ? (
          <p className="text-sm text-slate-500">{t("drafting.empty")}</p>
        ) : (
          <ul className="divide-y divide-slate-100">
            {drafts.data.map((draft) => (
              <li key={draft.id} className="flex flex-wrap items-center gap-x-3 gap-y-1 py-2.5">
                <Link
                  to="/orgs/$orgId/drafting/$draftId"
                  params={{ orgId, draftId: draft.id }}
                  className="min-w-0 flex-1 text-sm font-medium text-brand-800 hover:underline"
                >
                  {draft.title}
                </Link>
                <Badge tone="brand">{t(`drafting.kinds.${draft.kind}`)}</Badge>
                {draft.status === "archived" && <Badge>{t("drafting.archived")}</Badge>}
                <span className="text-xs text-slate-500">
                  {draft.donor && `${draft.donor} · `}
                  {dates.format(new Date(draft.updated_at))}
                </span>
              </li>
            ))}
          </ul>
        )}
      </Card>
    </div>
  );
}
