import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useRef, useState } from "react";
import { useTranslation } from "react-i18next";

import { Button, Card, ErrorText, Field, PageHeader } from "@/components/ui";
import {
  type DocumentTemplate,
  TEMPLATE_KINDS,
  type TemplateIn,
  type TemplateKind,
  templatesApi,
} from "@/lib/api";
import { pageAccess } from "@/lib/access";
import { builtinTemplatesQuery, projectsQuery, templatesQuery } from "@/lib/queries";
import { move, sectionKey, startTemplate } from "@/lib/templates";

import { useCurrentOrg } from "./useCurrentOrg";

function TemplateForm({
  orgId,
  initial,
  templateId,
  onDone,
}: {
  orgId: string;
  initial: TemplateIn;
  templateId?: string;
  onDone: () => void;
}) {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const builtin = useQuery(builtinTemplatesQuery(orgId));
  const projects = useQuery(projectsQuery(orgId));
  const [template, setTemplate] = useState<TemplateIn>(initial);
  const computed = new Map(
    (builtin.data?.[template.kind] ?? []).filter((s) => s.computed).map((s) => [s.key, s.title]),
  );
  const missingComputed = [...computed].filter(
    ([key]) => !template.sections.some((s) => s.key === key),
  );
  const donors = [...new Set((projects.data ?? []).map((p) => p.donor).filter(Boolean))];
  const set = (patch: Partial<TemplateIn>) => setTemplate({ ...template, ...patch });
  const setSection = (index: number, patch: Partial<TemplateIn["sections"][number]>) =>
    set({ sections: template.sections.map((s, i) => (i === index ? { ...s, ...patch } : s)) });
  const invalidate = () =>
    queryClient.invalidateQueries({ queryKey: ["orgs", orgId, "templates"] });
  const save = useMutation({
    mutationFn: () =>
      templateId
        ? templatesApi.update(orgId, templateId, template)
        : templatesApi.create(orgId, template),
    onSuccess: async () => {
      await invalidate();
      onDone();
    },
  });
  const remove = useMutation({
    mutationFn: () => templatesApi.remove(orgId, templateId ?? ""),
    onSuccess: async () => {
      await invalidate();
      onDone();
    },
  });
  const submit = (event: FormEvent) => {
    event.preventDefault();
    save.mutate();
  };

  return (
    <form onSubmit={submit} className="space-y-4">
      <div className="grid gap-3 sm:grid-cols-3">
        <Field
          label={t("templates.name")}
          required
          minLength={2}
          value={template.name}
          onChange={(e) => set({ name: e.target.value })}
        />
        <div>
          <Field
            label={t("templates.donor")}
            hint={t("templates.donorHint")}
            list="template-donors"
            value={template.donor}
            onChange={(e) => set({ donor: e.target.value })}
          />
          <datalist id="template-donors">
            {donors.map((donor) => (
              <option key={donor} value={donor} />
            ))}
          </datalist>
        </div>
        <label className="flex items-center gap-2 pt-6 text-sm">
          <input
            type="checkbox"
            checked={template.is_default}
            onChange={(e) => set({ is_default: e.target.checked })}
          />
          {t("templates.isDefault")}
        </label>
      </div>

      {template.source_name && (
        <div className="flex flex-wrap items-center gap-2 rounded-md border border-violet-200 bg-violet-50 p-3 text-sm text-violet-900">
          <span className="min-w-0 flex-1">
            📄 {t("templates.sourceDocument", { name: template.source_name })}
          </span>
          <button
            type="button"
            className="text-xs font-medium text-red-700 hover:underline"
            onClick={() => set({ source_name: "", source_text: "" })}
          >
            {t("templates.removeSource")}
          </button>
        </div>
      )}

      <div>
        <p className="mb-1 text-sm font-medium text-slate-700">{t("templates.sections")}</p>
        <p className="mb-2 text-xs text-slate-500">{t("templates.sectionsHint")}</p>
        <ol className="space-y-2">
          {template.sections.map((section, index) => (
            <li key={section.key} className="rounded-md border border-slate-200 p-3">
              <div className="flex flex-wrap items-center gap-2">
                <span className="w-6 text-sm text-slate-500 tabular-nums">{index + 1}.</span>
                <input
                  aria-label={t("templates.sectionTitle")}
                  required
                  className="min-w-0 flex-1 rounded-md border border-slate-300 px-2 py-1.5 text-sm"
                  value={section.title}
                  onChange={(e) => setSection(index, { title: e.target.value })}
                />
                {computed.has(section.key) && (
                  <span className="rounded bg-sky-100 px-1.5 py-0.5 text-xs text-sky-800">
                    {t("templates.computed")}
                  </span>
                )}
                <button
                  type="button"
                  aria-label={t("templates.up")}
                  className="px-1 text-slate-500 hover:text-slate-800 disabled:opacity-30"
                  disabled={index === 0}
                  onClick={() => set({ sections: move(template.sections, index, -1) })}
                >
                  ↑
                </button>
                <button
                  type="button"
                  aria-label={t("templates.down")}
                  className="px-1 text-slate-500 hover:text-slate-800 disabled:opacity-30"
                  disabled={index === template.sections.length - 1}
                  onClick={() => set({ sections: move(template.sections, index, 1) })}
                >
                  ↓
                </button>
                <button
                  type="button"
                  aria-label={t("templates.removeSection")}
                  className="px-1 text-red-700 disabled:opacity-30"
                  disabled={template.sections.length === 1}
                  onClick={() => set({ sections: template.sections.filter((_, i) => i !== index) })}
                >
                  ✕
                </button>
              </div>
              {!computed.has(section.key) && (
                <textarea
                  aria-label={t("templates.guidance")}
                  placeholder={t("templates.guidancePlaceholder")}
                  className="mt-2 w-full rounded-md border border-slate-300 px-2 py-1.5 text-sm"
                  rows={1}
                  maxLength={1000}
                  value={section.guidance}
                  onChange={(e) => setSection(index, { guidance: e.target.value })}
                />
              )}
            </li>
          ))}
        </ol>
        <div className="mt-2 flex flex-wrap gap-2">
          <Button
            type="button"
            variant="ghost"
            onClick={() =>
              set({
                sections: [
                  ...template.sections,
                  {
                    key: sectionKey(
                      t("templates.newSection"),
                      template.sections.map((s) => s.key),
                    ),
                    title: t("templates.newSection"),
                    guidance: "",
                  },
                ],
              })
            }
          >
            + {t("templates.addSection")}
          </Button>
          {missingComputed.map(([key, title]) => (
            <Button
              key={key}
              type="button"
              variant="ghost"
              onClick={() =>
                set({ sections: [...template.sections, { key, title, guidance: "" }] })
              }
            >
              + {title}
            </Button>
          ))}
        </div>
      </div>

      <div>
        <p className="mb-2 text-sm font-medium text-slate-700">{t("templates.layout")}</p>
        <div className="grid gap-3 sm:grid-cols-[1fr_1fr_8rem]">
          <Field
            label={t("templates.header")}
            maxLength={200}
            value={template.layout.header}
            onChange={(e) => set({ layout: { ...template.layout, header: e.target.value } })}
          />
          <Field
            label={t("templates.footer")}
            maxLength={200}
            value={template.layout.footer}
            onChange={(e) => set({ layout: { ...template.layout, footer: e.target.value } })}
          />
          <Field
            label={t("templates.color")}
            type="color"
            value={template.layout.color}
            onChange={(e) => set({ layout: { ...template.layout, color: e.target.value } })}
          />
        </div>
      </div>

      <ErrorText error={save.error ?? remove.error} />
      <div className="flex flex-wrap gap-2">
        <Button type="submit" disabled={save.isPending}>
          {t("common.save")}
        </Button>
        <Button type="button" variant="ghost" onClick={onDone}>
          {t("common.cancel")}
        </Button>
        {templateId && (
          <Button
            type="button"
            variant="danger"
            className="ml-auto"
            onClick={() => {
              if (window.confirm(t("templates.confirmDelete"))) remove.mutate();
            }}
          >
            {t("logframe.delete")}
          </Button>
        )}
      </div>
    </form>
  );
}

/** Téléverser un document : Trasséo en propose un modèle, que l'équipe relit avant de l'enregistrer. */
function ImportButton({
  orgId,
  kind,
  onProposal,
}: {
  orgId: string;
  kind: TemplateKind;
  onProposal: (proposal: TemplateIn, filename: string) => void;
}) {
  const { t } = useTranslation();
  const input = useRef<HTMLInputElement>(null);
  const analyse = useMutation({
    mutationFn: (file: File) => templatesApi.importFile(orgId, kind, file),
    onSuccess: (proposal, file) => onProposal(proposal, file.name),
    onSettled: () => {
      if (input.current) input.current.value = "";
    },
  });
  return (
    <>
      <input
        ref={input}
        type="file"
        className="hidden"
        accept=".docx,.pdf,.txt,.md"
        aria-label={t("templates.importFile", { kind: t(`templates.kinds.${kind}`) })}
        onChange={(e) => {
          const file = e.target.files?.[0];
          if (file) analyse.mutate(file);
        }}
      />
      <Button variant="ghost" onClick={() => input.current?.click()} disabled={analyse.isPending}>
        ⬆ {analyse.isPending ? t("templates.importing") : t("templates.import")}
      </Button>
      <ErrorText error={analyse.error} />
    </>
  );
}

function DonorFormats({
  orgId,
  onPick,
}: {
  orgId: string;
  onPick: (template: TemplateIn, name: string) => void;
}) {
  const { t, i18n } = useTranslation();
  const formats = useQuery({
    queryKey: ["orgs", orgId, "templates", "donor-formats", i18n.language],
    queryFn: () => templatesApi.donorFormats(orgId),
  });
  if (!formats.data?.length) return null;
  return (
    <div className="mt-4 border-t border-slate-100 pt-3">
      <p className="text-sm font-medium text-slate-900">{t("templates.donorFormats")}</p>
      <p className="mt-0.5 text-xs text-slate-500">{t("templates.donorFormatsHint")}</p>
      <ul className="mt-2 divide-y divide-slate-100">
        {formats.data.map((f) => (
          <li key={f.id} className="flex flex-wrap items-start gap-2 py-2 text-sm">
            <div className="min-w-0 flex-1">
              <p className="font-medium">{f.name}</p>
              <p className="text-xs text-slate-500">{f.description}</p>
            </div>
            <Button variant="ghost" onClick={() => onPick(f.template, f.name)}>
              {t("templates.useFormat")}
            </Button>
          </li>
        ))}
      </ul>
    </div>
  );
}

/** Modèles de TdR et de rapports de l'organisation, avec leurs variantes par bailleur. */
export function TemplatesPage() {
  const { t } = useTranslation();
  const { orgId, role } = useCurrentOrg();
  // Administrateur, chefs de projet et chargés de suivi-évaluation (comme l'API).
  const canEdit = pageAccess("templates", role) === "edit";
  const templates = useQuery(templatesQuery(orgId));
  const builtin = useQuery(builtinTemplatesQuery(orgId));
  const [editing, setEditing] = useState<DocumentTemplate | TemplateKind | null>(null);
  const [proposal, setProposal] = useState<{
    template: TemplateIn;
    filename: string;
    preset?: boolean;
  } | null>(null);

  if (proposal)
    return (
      <Card title={t("templates.newOf", { kind: t(`templates.kinds.${proposal.template.kind}`) })}>
        <p className="mb-4 rounded-md border border-emerald-200 bg-emerald-50 p-3 text-sm text-emerald-900">
          {proposal.preset
            ? t("templates.formatProposal", { name: proposal.filename })
            : t("templates.proposal", {
                name: proposal.filename,
                count: proposal.template.sections.length,
              })}
        </p>
        <TemplateForm orgId={orgId} initial={proposal.template} onDone={() => setProposal(null)} />
      </Card>
    );

  if (editing)
    return (
      <Card
        title={
          typeof editing === "string"
            ? t("templates.newOf", { kind: t(`templates.kinds.${editing}`) })
            : editing.name
        }
      >
        {builtin.data && (
          <TemplateForm
            orgId={orgId}
            initial={typeof editing === "string" ? startTemplate(editing, builtin.data) : editing}
            templateId={typeof editing === "string" ? undefined : editing.id}
            onDone={() => setEditing(null)}
          />
        )}
      </Card>
    );

  return (
    <div className="space-y-4">
      <PageHeader title={t("templates.title")} description={t("templates.intro")} />
      {canEdit && <p className="text-sm text-slate-600">⬆ {t("templates.importHint")}</p>}
      <ErrorText error={templates.error} />
      {TEMPLATE_KINDS.map((kind) => {
        const rows = (templates.data ?? []).filter((tpl) => tpl.kind === kind);
        return (
          <Card key={kind} title={t(`templates.kinds.${kind}`)}>
            {rows.length ? (
              <ul className="mb-3 divide-y divide-slate-100">
                {rows.map((tpl) => (
                  <li key={tpl.id} className="flex flex-wrap items-center gap-2 py-2 text-sm">
                    <span className="min-w-0 flex-1 font-medium">{tpl.name}</span>
                    <span className="text-xs text-slate-500">
                      {tpl.donor
                        ? t("templates.forDonor", { donor: tpl.donor })
                        : t("templates.forOrg")}
                    </span>
                    {tpl.is_default && (
                      <span className="rounded bg-brand-50 px-1.5 py-0.5 text-xs text-brand-800">
                        {t("templates.default")}
                      </span>
                    )}
                    <span className="text-xs text-slate-500">
                      {t("templates.sectionCount", { count: tpl.sections.length })}
                    </span>
                    {tpl.source_name && (
                      <span
                        className="rounded bg-violet-50 px-1.5 py-0.5 text-xs text-violet-800"
                        title={tpl.source_name}
                      >
                        📄 {t("templates.withSource")}
                      </span>
                    )}
                    {canEdit && (
                      <button
                        className="text-brand-700 hover:underline"
                        onClick={() => setEditing(tpl)}
                      >
                        {t("report.edit")}
                      </button>
                    )}
                  </li>
                ))}
              </ul>
            ) : (
              <p className="mb-3 text-sm text-slate-500">{t("templates.builtinUsed")}</p>
            )}
            {canEdit && (
              <div className="flex flex-wrap items-start gap-2">
                <Button variant="ghost" onClick={() => setEditing(kind)} disabled={!builtin.data}>
                  + {t("templates.new")}
                </Button>
                <ImportButton
                  orgId={orgId}
                  kind={kind}
                  onProposal={(template, filename) => setProposal({ template, filename })}
                />
              </div>
            )}
            {canEdit && kind === "periodic" && (
              <DonorFormats
                orgId={orgId}
                onPick={(template, name) => setProposal({ template, filename: name, preset: true })}
              />
            )}
          </Card>
        );
      })}
    </div>
  );
}
