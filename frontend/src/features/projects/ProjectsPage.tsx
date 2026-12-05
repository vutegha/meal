import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate } from "@tanstack/react-router";
import { type DragEvent, type FormEvent, useRef, useState } from "react";
import { useTranslation } from "react-i18next";

import { Icon } from "@/components/icons";
import { Button, Card, ErrorText, Field, PageHeader } from "@/components/ui";
import { aiApi, projectsApi } from "@/lib/api";
import { permissions } from "@/lib/permissions";
import { projectsQuery } from "@/lib/queries";
import { useCurrentOrg } from "@/features/orgs/useCurrentOrg";

import { ACCEPT } from "./DocumentsTab";
import { StatusBadge } from "./StatusBadge";

const emptyForm = { code: "", title: "", donor: "", currency: "USD", start_date: "", end_date: "" };

export function ProjectsPage() {
  const { t } = useTranslation();
  const { orgId, role } = useCurrentOrg();
  const queryClient = useQueryClient();
  const projects = useQuery(projectsQuery(orgId));
  const [form, setForm] = useState(emptyForm);
  const [open, setOpen] = useState(false);
  const navigate = useNavigate();
  const input = useRef<HTMLInputElement>(null);
  const [files, setFiles] = useState<File[]>([]);
  const [dragOver, setDragOver] = useState(false);
  const [step, setStep] = useState<string | null>(null);

  // Création en une fois : le projet, puis ses documents ; l'onglet Documents lance ensuite
  // l'extraction qui pré-remplit le cadre logique, les indicateurs, le budget et le chronogramme.
  const create = useMutation({
    mutationFn: async () => {
      setStep(t("projects.setup.creating"));
      const project = await projectsApi.create(orgId, {
        ...form,
        currency: form.currency.toUpperCase(),
        start_date: form.start_date || null,
        end_date: form.end_date || null,
      });
      // Le projet existe déjà : un import refusé (format, taille) se reprend dans son onglet
      // Documents plutôt que de recréer le projet.
      let uploaded = true;
      for (const file of files) {
        setStep(t("projects.setup.uploading", { name: file.name }));
        try {
          await aiApi.upload(orgId, project.id, file);
        } catch {
          uploaded = false;
        }
      }
      return { project, uploaded };
    },
    onSettled: () => setStep(null),
    onSuccess: async ({ project, uploaded }) => {
      const withDocuments = files.length > 0;
      setForm(emptyForm);
      setFiles([]);
      setOpen(false);
      await queryClient.invalidateQueries({ queryKey: ["orgs", orgId, "projects"] });
      await navigate({
        to: "/orgs/$orgId/projects/$projectId",
        params: { orgId, projectId: project.id },
        search: withDocuments
          ? { tab: "documents", setup: uploaded || undefined }
          : { tab: "dashboard" },
      });
    },
  });

  const addFiles = (list: FileList | null) => {
    const added = Array.from(list ?? []);
    if (added.length) setFiles((current) => [...current, ...added]);
  };
  const onDrop = (event: DragEvent) => {
    event.preventDefault();
    setDragOver(false);
    addFiles(event.dataTransfer.files);
  };

  const submit = (event: FormEvent) => {
    event.preventDefault();
    create.mutate();
  };
  const set = (key: keyof typeof emptyForm) => (e: { target: { value: string } }) =>
    setForm((f) => ({ ...f, [key]: e.target.value }));

  return (
    <>
      <PageHeader
        title={t("projects.title")}
        actions={
          permissions.manageProjects(role) && (
            <Button onClick={() => setOpen((v) => !v)}>
              <Icon name="plus" />
              {t("projects.new")}
            </Button>
          )
        }
      />

      {open && (
        <Card title={t("projects.new")}>
          <form onSubmit={submit} className="space-y-3">
            <div className="grid gap-3 sm:grid-cols-[8rem_1fr]">
              <Field label={t("projects.code")} required value={form.code} onChange={set("code")} />
              <Field
                label={t("projects.name")}
                required
                minLength={2}
                value={form.title}
                onChange={set("title")}
              />
            </div>
            <div className="grid gap-3 sm:grid-cols-4">
              <Field label={t("projects.donor")} value={form.donor} onChange={set("donor")} />
              <Field
                label={t("projects.currency")}
                required
                pattern="[A-Za-z]{3}"
                maxLength={3}
                value={form.currency}
                onChange={set("currency")}
              />
              <Field
                label={t("projects.startDate")}
                type="date"
                value={form.start_date}
                onChange={set("start_date")}
              />
              <Field
                label={t("projects.endDate")}
                type="date"
                value={form.end_date}
                onChange={set("end_date")}
              />
            </div>
            <p className="text-xs text-slate-500">{t("projects.setup.optional")}</p>

            <div
              onDragOver={(e) => {
                e.preventDefault();
                setDragOver(true);
              }}
              onDragLeave={() => setDragOver(false)}
              onDrop={onDrop}
              className={`rounded-lg border-2 border-dashed p-4 ${
                dragOver ? "border-brand-600 bg-brand-50" : "border-slate-300"
              }`}
            >
              <p className="text-sm font-medium">{t("projects.setup.documents")}</p>
              <p className="mt-0.5 text-xs text-slate-600">{t("projects.setup.documentsHint")}</p>
              <div className="mt-3 flex flex-wrap items-center gap-2">
                <input
                  ref={input}
                  type="file"
                  multiple
                  accept={ACCEPT}
                  className="hidden"
                  aria-label={t("projects.setup.choose")}
                  onChange={(e) => {
                    addFiles(e.target.files);
                    e.target.value = "";
                  }}
                />
                <Button type="button" variant="ghost" onClick={() => input.current?.click()}>
                  {t("projects.setup.choose")}
                </Button>
                <span className="text-xs text-slate-500">
                  {t("projects.setup.drop")} · {t("documents.formats")}
                </span>
              </div>
              {files.length > 0 && (
                <ul className="mt-3 divide-y divide-slate-100 rounded-md bg-white text-sm">
                  {files.map((file, index) => (
                    <li
                      key={`${file.name}-${index}`}
                      className="flex items-center gap-2 px-2 py-1.5"
                    >
                      <span className="min-w-0 flex-1 truncate">{file.name}</span>
                      <button
                        type="button"
                        className="rounded px-1.5 text-xs text-red-700 hover:bg-red-50"
                        onClick={() => setFiles(files.filter((_, i) => i !== index))}
                      >
                        {t("common.remove")}
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            </div>

            <ErrorText error={create.error} />
            <div className="flex flex-wrap items-center gap-3">
              <Button type="submit" disabled={create.isPending}>
                {files.length
                  ? t("projects.setup.createWithDocuments", { count: files.length })
                  : t("projects.create")}
              </Button>
              {step && (
                <span role="status" className="text-sm text-slate-600">
                  {step}
                </span>
              )}
            </div>
          </form>
        </Card>
      )}

      {projects.isPending ? (
        <p className="text-sm text-slate-500">{t("common.loading")}</p>
      ) : projects.data?.length ? (
        <ul className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
          {projects.data.map((project) => (
            <li key={project.id}>
              <Link
                to="/orgs/$orgId/projects/$projectId"
                params={{ orgId, projectId: project.id }}
                search={{ tab: "dashboard" }}
                className="group flex h-full flex-col rounded-xl border border-slate-200/80 bg-white p-5 shadow-[0_1px_2px_rgba(23,36,42,0.04)] transition hover:-translate-y-0.5 hover:border-brand-200 hover:shadow-md"
              >
                <span className="flex items-center justify-between gap-2">
                  <span className="font-mono text-xs text-slate-500">{project.code}</span>
                  <StatusBadge status={project.status} />
                </span>
                <span className="mt-3 font-display text-base leading-snug font-semibold break-words text-slate-900 group-hover:text-brand-800">
                  {project.title}
                </span>
                {project.donor && (
                  <span className="mt-1 text-sm text-slate-500">{project.donor}</span>
                )}
                <span className="mt-auto flex flex-wrap items-center gap-x-4 gap-y-1 pt-4 text-xs text-slate-500">
                  {project.start_date && project.end_date && (
                    <span className="inline-flex items-center gap-1">
                      <Icon name="calendar" className="size-3.5" />
                      {project.start_date.slice(0, 4)} – {project.end_date.slice(0, 4)}
                    </span>
                  )}
                  {project.zones.length > 0 && (
                    <span className="inline-flex min-w-0 items-center gap-1">
                      <Icon name="mapPin" className="size-3.5" />
                      <span className="truncate">{project.zones.join(", ")}</span>
                    </span>
                  )}
                </span>
              </Link>
            </li>
          ))}
        </ul>
      ) : (
        <Card>
          <div className="flex flex-col items-center gap-3 py-8 text-center">
            <span className="inline-flex size-12 items-center justify-center rounded-full bg-brand-50 text-brand-700 ring-1 ring-brand-100">
              <Icon name="folder" className="size-6" />
            </span>
            <p className="max-w-md text-sm text-slate-600">{t("projects.empty")}</p>
          </div>
        </Card>
      )}
      <ArchivedProjects orgId={orgId} />
    </>
  );
}

/** Projets archivés : affichés à la demande, en lecture seule. */
function ArchivedProjects({ orgId }: { orgId: string }) {
  const { t } = useTranslation();
  const [open, setOpen] = useState(false);
  const archived = useQuery({
    queryKey: ["orgs", orgId, "projects", "archived"],
    queryFn: () => projectsApi.listArchived(orgId),
    enabled: open,
  });
  return (
    <section className="mt-6">
      <button
        type="button"
        className="inline-flex items-center gap-1 text-sm font-medium text-slate-600 hover:text-brand-700"
        aria-expanded={open}
        onClick={() => setOpen(!open)}
      >
        <Icon name="folder" className="size-4" />
        {t(open ? "projects.archivedHide" : "projects.archivedList")}
      </button>
      {open &&
        (archived.isPending ? (
          <p className="mt-2 text-sm text-slate-500">{t("common.loading")}</p>
        ) : archived.data?.length ? (
          <ul className="mt-3 divide-y divide-slate-100 rounded-xl border border-slate-200/80 bg-white">
            {archived.data.map((project) => (
              <li key={project.id}>
                <Link
                  to="/orgs/$orgId/projects/$projectId"
                  params={{ orgId, projectId: project.id }}
                  search={{ tab: "dashboard" }}
                  className="flex items-center gap-3 px-4 py-3 text-sm hover:bg-slate-50"
                >
                  <span className="font-mono text-xs text-slate-500">{project.code}</span>
                  <span className="min-w-0 flex-1 truncate text-slate-800">{project.title}</span>
                </Link>
              </li>
            ))}
          </ul>
        ) : (
          <p className="mt-2 text-sm text-slate-500">{t("projects.archivedEmpty")}</p>
        ))}
    </section>
  );
}
