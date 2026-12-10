import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { type FormEvent, type ReactNode, useEffect, useState } from "react";
import { useTranslation } from "react-i18next";

import { Button, ErrorText, Field, FileButton } from "@/components/ui";
import { Textarea } from "@/components/ui/input";
import { fetchBlob } from "@/lib/api";
import {
  type CaseMetric,
  type CaseStudy,
  type CaseStudyIn,
  caseStudyApi,
  type Reference,
  type ReferenceIn,
  showcaseApi,
  type Testimonial,
  type TestimonialIn,
} from "@/lib/showcase";

import { BackOfficeTitle } from "./BackOfficeLayout";

const KEY = ["admin", "showcase"];
const CASES_KEY = ["admin", "showcase", "case-studies"];

const EMPTY_CASE: CaseStudyIn = {
  organization: "",
  website: "",
  sector_fr: "",
  sector_en: "",
  location: "",
  title_fr: "",
  title_en: "",
  challenge_fr: "",
  challenge_en: "",
  solution_fr: "",
  solution_en: "",
  results_fr: "",
  results_en: "",
  metrics: [],
  quote_fr: "",
  quote_en: "",
  quote_author: "",
  consent: false,
  position: 0,
  published: false,
};

/** Vitrine de l'accueil : organisations de référence (logos), avis d'experts et études de
 * cas. */
export function SitePage() {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const list = useQuery({ queryKey: KEY, queryFn: showcaseApi.list });
  const cases = useQuery({ queryKey: CASES_KEY, queryFn: caseStudyApi.list });
  const refresh = () => {
    void queryClient.invalidateQueries({ queryKey: KEY });
    void queryClient.invalidateQueries({ queryKey: ["public", "showcase"] });
  };
  const refreshCases = () => {
    void queryClient.invalidateQueries({ queryKey: CASES_KEY });
    void queryClient.invalidateQueries({ queryKey: ["public", "case-studies"] });
  };
  const addCase = useMutation({
    mutationFn: () =>
      caseStudyApi.create({
        ...EMPTY_CASE,
        organization: t("backoffice.site.cases.newCase"),
        position: (cases.data?.length ?? 0) + 1,
      }),
    onSuccess: refreshCases,
  });
  const addReference = useMutation({
    mutationFn: () =>
      showcaseApi.createReference({
        name: t("backoffice.site.newReference"),
        website: "",
        published: false,
        position: (list.data?.references.length ?? 0) + 1,
      }),
    onSuccess: refresh,
  });
  const addTestimonial = useMutation({
    mutationFn: () =>
      showcaseApi.createTestimonial({
        author_name: t("backoffice.site.newTestimonial"),
        role_fr: "",
        role_en: "",
        organization: "",
        quote_fr: "",
        quote_en: "",
        consent: false,
        published: false,
        position: (list.data?.testimonials.length ?? 0) + 1,
      }),
    onSuccess: refresh,
  });

  return (
    <>
      <BackOfficeTitle title={t("backoffice.nav.site")} subtitle={t("backoffice.site.intro")} />
      <p>
        <Link to="/" className="text-sm font-medium text-brand-700 hover:underline">
          {t("backoffice.site.seeHome")} →
        </Link>
      </p>
      <ErrorText error={list.error} />

      <Section
        title={t("backoffice.site.referencesTitle")}
        hint={t("backoffice.site.referencesHint")}
        onAdd={() => addReference.mutate()}
        adding={addReference.isPending}
        error={addReference.error}
        empty={list.data?.references.length === 0}
      >
        {list.data?.references.map((item) => (
          <ReferenceCard key={item.id} item={item} onChange={refresh} />
        ))}
      </Section>

      <Section
        title={t("backoffice.site.testimonialsTitle")}
        hint={t("backoffice.site.testimonialsHint")}
        onAdd={() => addTestimonial.mutate()}
        adding={addTestimonial.isPending}
        error={addTestimonial.error}
        empty={list.data?.testimonials.length === 0}
      >
        {list.data?.testimonials.map((item) => (
          <TestimonialCard key={item.id} item={item} onChange={refresh} />
        ))}
      </Section>

      <Section
        title={t("backoffice.site.cases.heading")}
        hint={t("backoffice.site.cases.hint")}
        onAdd={() => addCase.mutate()}
        adding={addCase.isPending}
        error={cases.error ?? addCase.error}
        empty={cases.data?.length === 0}
      >
        {cases.data?.map((item) => (
          <CaseStudyCard key={item.id} item={item} onChange={refreshCases} />
        ))}
      </Section>
    </>
  );
}

function Section({
  title,
  hint,
  onAdd,
  adding,
  error,
  empty,
  children,
}: {
  title: string;
  hint: string;
  onAdd: () => void;
  adding: boolean;
  error: unknown;
  empty: boolean;
  children: ReactNode;
}) {
  const { t } = useTranslation();
  return (
    <section className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold text-slate-900">{title}</h2>
          <p className="text-sm text-slate-600">{hint}</p>
        </div>
        <Button type="button" disabled={adding} onClick={onAdd}>
          {t("backoffice.site.add")}
        </Button>
      </div>
      <ErrorText error={error} />
      {empty && (
        <p className="rounded-lg border border-dashed border-slate-300 bg-white p-6 text-center text-sm text-slate-500">
          {t("backoffice.site.empty")}
        </p>
      )}
      <div className="space-y-4">{children}</div>
    </section>
  );
}

function ReferenceCard({ item, onChange }: { item: Reference; onChange: () => void }) {
  const { t } = useTranslation();
  const [values, setValues] = useState<ReferenceIn>({
    name: item.name,
    website: item.website,
    position: item.position,
    published: item.published,
  });
  const save = useMutation({
    mutationFn: () => showcaseApi.updateReference(item.id, values),
    onSuccess: onChange,
  });
  const submit = (event: FormEvent) => {
    event.preventDefault();
    save.mutate();
  };

  return (
    <article className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
      <div className="flex flex-wrap gap-6">
        <ImageBox
          label={t("backoffice.site.logo")}
          emptyLabel={t("backoffice.site.noLogo")}
          path={item.has_logo ? showcaseApi.logoPath(item.id) : null}
          version={item.updated_at}
          onUpload={(file) => showcaseApi.uploadLogo(item.id, file)}
          onRemove={() => showcaseApi.deleteLogo(item.id)}
          onDone={onChange}
        />
        <form onSubmit={submit} className="min-w-[240px] flex-1 space-y-3">
          <Field
            label={t("backoffice.site.name")}
            value={values.name}
            required
            minLength={2}
            onChange={(e) => setValues({ ...values, name: e.target.value })}
          />
          <Field
            label={t("backoffice.site.website")}
            type="url"
            placeholder="https://"
            value={values.website}
            onChange={(e) => setValues({ ...values, website: e.target.value })}
          />
          <PublishRow
            position={values.position}
            published={values.published}
            onPosition={(position) => setValues({ ...values, position })}
            onPublished={(published) => setValues({ ...values, published })}
          />
          <Actions
            name={item.name}
            saving={save.isPending}
            saved={save.isSuccess}
            error={save.error}
            onDelete={() => showcaseApi.deleteReference(item.id)}
            onDeleted={onChange}
          />
        </form>
      </div>
    </article>
  );
}

function TestimonialCard({ item, onChange }: { item: Testimonial; onChange: () => void }) {
  const { t } = useTranslation();
  const [values, setValues] = useState<TestimonialIn>({
    author_name: item.author_name,
    role_fr: item.role_fr,
    role_en: item.role_en,
    organization: item.organization,
    quote_fr: item.quote_fr,
    quote_en: item.quote_en,
    consent: item.consent,
    position: item.position,
    published: item.published,
  });
  const set = (patch: Partial<TestimonialIn>) => setValues({ ...values, ...patch });
  const save = useMutation({
    mutationFn: () => showcaseApi.updateTestimonial(item.id, values),
    onSuccess: onChange,
  });
  const submit = (event: FormEvent) => {
    event.preventDefault();
    save.mutate();
  };

  return (
    <article className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
      <div className="flex flex-wrap gap-6">
        <ImageBox
          round
          label={t("backoffice.site.photo")}
          emptyLabel={t("backoffice.site.noPhoto")}
          path={item.has_photo ? showcaseApi.photoPath(item.id) : null}
          version={item.updated_at}
          onUpload={(file) => showcaseApi.uploadPhoto(item.id, file)}
          onRemove={() => showcaseApi.deletePhoto(item.id)}
          onDone={onChange}
        />
        <form onSubmit={submit} className="min-w-[240px] flex-1 space-y-3">
          <div className="grid gap-3 sm:grid-cols-2">
            <Field
              label={t("backoffice.site.authorName")}
              value={values.author_name}
              required
              minLength={2}
              onChange={(e) => set({ author_name: e.target.value })}
            />
            <Field
              label={t("backoffice.site.organization")}
              value={values.organization}
              onChange={(e) => set({ organization: e.target.value })}
            />
            <Field
              label={t("backoffice.site.roleFr")}
              value={values.role_fr}
              onChange={(e) => set({ role_fr: e.target.value })}
            />
            <Field
              label={t("backoffice.site.roleEn")}
              value={values.role_en}
              onChange={(e) => set({ role_en: e.target.value })}
            />
          </div>
          <TextArea
            label={t("backoffice.site.quoteFr")}
            value={values.quote_fr}
            onChange={(quote_fr) => set({ quote_fr })}
          />
          <TextArea
            label={t("backoffice.site.quoteEn")}
            value={values.quote_en}
            onChange={(quote_en) => set({ quote_en })}
          />
          <label className="flex items-start gap-2 text-sm text-slate-700">
            <input
              type="checkbox"
              className="mt-0.5"
              checked={values.consent}
              onChange={(e) =>
                set({ consent: e.target.checked, published: e.target.checked && values.published })
              }
            />
            {t("backoffice.site.consent")}
          </label>
          <PublishRow
            position={values.position}
            published={values.published}
            disabled={!values.consent}
            onPosition={(position) => set({ position })}
            onPublished={(published) => set({ published })}
          />
          <Actions
            name={item.author_name}
            saving={save.isPending}
            saved={save.isSuccess}
            error={save.error}
            onDelete={() => showcaseApi.deleteTestimonial(item.id)}
            onDeleted={onChange}
          />
        </form>
      </div>
    </article>
  );
}

function CaseStudyCard({ item, onChange }: { item: CaseStudy; onChange: () => void }) {
  const { t } = useTranslation();
  const [values, setValues] = useState<CaseStudyIn>(() => {
    const rest: Partial<CaseStudy> = { ...item };
    delete rest.id;
    delete rest.has_logo;
    delete rest.updated_at;
    return rest as CaseStudyIn;
  });
  const set = (patch: Partial<CaseStudyIn>) => setValues({ ...values, ...patch });
  const metrics = values.metrics ?? [];
  const save = useMutation({
    mutationFn: () => caseStudyApi.update(item.id, values),
    onSuccess: onChange,
  });
  const submit = (event: FormEvent) => {
    event.preventDefault();
    save.mutate();
  };
  const setMetric = (index: number, patch: Partial<CaseMetric>) =>
    set({ metrics: metrics.map((m, i) => (i === index ? { ...m, ...patch } : m)) });
  const pair = (key: "title" | "sector" | "challenge" | "solution" | "results" | "quote") => {
    const fr = `${key}_fr` as const;
    const en = `${key}_en` as const;
    const long = key !== "title" && key !== "sector";
    const label = t(`backoffice.site.cases.${key}`);
    return long ? (
      <div className="grid gap-3 sm:grid-cols-2">
        <TextArea
          label={`${label} (FR)`}
          value={values[fr]}
          max={key === "quote" ? 1000 : 2000}
          onChange={(v) => set({ [fr]: v })}
        />
        <TextArea
          label={`${label} (EN)`}
          value={values[en]}
          max={key === "quote" ? 1000 : 2000}
          onChange={(v) => set({ [en]: v })}
        />
      </div>
    ) : (
      <div className="grid gap-3 sm:grid-cols-2">
        <Field
          label={`${label} (FR)`}
          value={values[fr]}
          maxLength={key === "title" ? 300 : 200}
          onChange={(e) => set({ [fr]: e.target.value })}
        />
        <Field
          label={`${label} (EN)`}
          value={values[en]}
          maxLength={key === "title" ? 300 : 200}
          onChange={(e) => set({ [en]: e.target.value })}
        />
      </div>
    );
  };

  return (
    <article className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
      <div className="flex flex-wrap gap-6">
        <ImageBox
          label={t("backoffice.site.logo")}
          emptyLabel={t("backoffice.site.noLogo")}
          path={item.has_logo ? caseStudyApi.logoPath(item.id) : null}
          version={item.updated_at}
          onUpload={(file) => caseStudyApi.uploadLogo(item.id, file)}
          onRemove={() => caseStudyApi.deleteLogo(item.id)}
          onDone={onChange}
        />
        <form onSubmit={submit} className="min-w-[280px] flex-1 space-y-3">
          <div className="grid gap-3 sm:grid-cols-3">
            <Field
              label={t("backoffice.site.name")}
              value={values.organization}
              required
              minLength={2}
              onChange={(e) => set({ organization: e.target.value })}
            />
            <Field
              label={t("backoffice.site.cases.location")}
              value={values.location}
              onChange={(e) => set({ location: e.target.value })}
            />
            <Field
              label={t("backoffice.site.website")}
              type="url"
              placeholder="https://"
              value={values.website}
              onChange={(e) => set({ website: e.target.value })}
            />
          </div>
          {pair("title")}
          {pair("sector")}
          {pair("challenge")}
          {pair("solution")}

          <fieldset className="space-y-2 rounded-lg border border-slate-200 p-3">
            <legend className="px-1 text-sm font-semibold text-slate-800">
              {t("backoffice.site.cases.metrics")}
            </legend>
            <p className="text-xs text-slate-600">{t("backoffice.site.cases.metricsHint")}</p>
            {metrics.map((metric, index) => (
              <div key={index} className="grid items-end gap-2 sm:grid-cols-[2fr_2fr_1fr_1fr_auto]">
                <Field
                  label={t("backoffice.site.cases.metricLabelFr")}
                  value={metric.label_fr}
                  required
                  maxLength={120}
                  onChange={(e) => setMetric(index, { label_fr: e.target.value })}
                />
                <Field
                  label={t("backoffice.site.cases.metricLabelEn")}
                  value={metric.label_en ?? ""}
                  maxLength={120}
                  onChange={(e) => setMetric(index, { label_en: e.target.value })}
                />
                <Field
                  label={t("backoffice.site.cases.before")}
                  value={metric.before ?? ""}
                  maxLength={40}
                  onChange={(e) => setMetric(index, { before: e.target.value })}
                />
                <Field
                  label={t("backoffice.site.cases.after")}
                  value={metric.after}
                  required
                  maxLength={40}
                  onChange={(e) => setMetric(index, { after: e.target.value })}
                />
                <Button
                  type="button"
                  variant="ghost"
                  aria-label={t("backoffice.site.cases.removeMetric")}
                  onClick={() => set({ metrics: metrics.filter((_, i) => i !== index) })}
                >
                  ✕
                </Button>
              </div>
            ))}
            {metrics.length < 4 && (
              <Button
                type="button"
                variant="ghost"
                onClick={() =>
                  set({
                    metrics: [...metrics, { label_fr: "", label_en: "", before: "", after: "" }],
                  })
                }
              >
                + {t("backoffice.site.cases.addMetric")}
              </Button>
            )}
          </fieldset>

          {pair("results")}
          {pair("quote")}
          <Field
            label={t("backoffice.site.cases.quoteAuthor")}
            value={values.quote_author}
            maxLength={200}
            onChange={(e) => set({ quote_author: e.target.value })}
          />
          <label className="flex items-start gap-2 text-sm text-slate-700">
            <input
              type="checkbox"
              className="mt-0.5"
              checked={values.consent}
              onChange={(e) =>
                set({ consent: e.target.checked, published: e.target.checked && values.published })
              }
            />
            {t("backoffice.site.cases.consent")}
          </label>
          <PublishRow
            position={values.position ?? 0}
            published={values.published ?? false}
            disabled={!values.consent}
            onPosition={(position) => set({ position })}
            onPublished={(published) => set({ published })}
          />
          <Actions
            name={item.organization}
            saving={save.isPending}
            saved={save.isSuccess}
            error={save.error}
            onDelete={() => caseStudyApi.remove(item.id)}
            onDeleted={onChange}
          />
        </form>
      </div>
    </article>
  );
}

function TextArea({
  label,
  value,
  max = 1500,
  onChange,
}: {
  label: string;
  value: string;
  max?: number;
  onChange: (value: string) => void;
}) {
  return (
    <label className="block space-y-1 text-sm font-medium text-slate-700">
      <span>{label}</span>
      <Textarea rows={3} maxLength={max} value={value} onChange={(e) => onChange(e.target.value)} />
    </label>
  );
}

function PublishRow({
  position,
  published,
  disabled = false,
  onPosition,
  onPublished,
}: {
  position: number;
  published: boolean;
  disabled?: boolean;
  onPosition: (value: number) => void;
  onPublished: (value: boolean) => void;
}) {
  const { t } = useTranslation();
  return (
    <div className="flex flex-wrap items-end gap-4">
      <div className="w-36">
        <Field
          label={t("backoffice.site.position")}
          type="number"
          min={0}
          value={position}
          onChange={(e) => onPosition(Number(e.target.value) || 0)}
        />
      </div>
      <label className="flex items-center gap-2 pb-2 text-sm text-slate-700">
        <input
          type="checkbox"
          checked={published}
          disabled={disabled}
          onChange={(e) => onPublished(e.target.checked)}
        />
        {t("backoffice.site.published")}
      </label>
      <span
        className={
          published
            ? "mb-2 rounded-full bg-emerald-100 px-2 py-0.5 text-xs font-semibold text-emerald-800"
            : "mb-2 rounded-full bg-slate-100 px-2 py-0.5 text-xs font-semibold text-slate-600"
        }
      >
        {published ? t("backoffice.site.live") : t("backoffice.site.draft")}
      </span>
    </div>
  );
}

function Actions({
  name,
  saving,
  saved,
  error,
  onDelete,
  onDeleted,
}: {
  name: string;
  saving: boolean;
  saved: boolean;
  error: unknown;
  onDelete: () => Promise<unknown>;
  onDeleted: () => void;
}) {
  const { t } = useTranslation();
  const [confirming, setConfirming] = useState(false);
  const remove = useMutation({ mutationFn: onDelete, onSuccess: onDeleted });
  return (
    <div className="space-y-2">
      <ErrorText error={error ?? remove.error} />
      <div className="flex flex-wrap items-center gap-2">
        <Button type="submit" disabled={saving}>
          {t("backoffice.site.save")}
        </Button>
        {saved && (
          <span role="status" className="text-sm text-emerald-700">
            {t("backoffice.site.saved")}
          </span>
        )}
        {confirming ? (
          <span className="flex flex-wrap items-center gap-2 text-sm text-red-800">
            {t("backoffice.site.confirmDelete", { name })}
            <Button type="button" variant="danger" onClick={() => remove.mutate()}>
              {t("backoffice.site.delete")}
            </Button>
            <Button type="button" variant="ghost" onClick={() => setConfirming(false)}>
              {t("backoffice.site.cancel")}
            </Button>
          </span>
        ) : (
          <Button type="button" variant="ghost" onClick={() => setConfirming(true)}>
            {t("backoffice.site.delete")}
          </Button>
        )}
      </div>
    </div>
  );
}

function ImageBox({
  label,
  emptyLabel,
  path,
  version,
  round = false,
  onUpload,
  onRemove,
  onDone,
}: {
  label: string;
  emptyLabel: string;
  path: string | null;
  version: string;
  round?: boolean;
  onUpload: (file: File) => Promise<unknown>;
  onRemove: () => Promise<unknown>;
  onDone: () => void;
}) {
  const { t } = useTranslation();
  const [src, setSrc] = useState<string | null>(null);
  useEffect(() => {
    if (!path) return;
    let url: string | null = null;
    let live = true;
    fetchBlob(path)
      .then((blob) => {
        url = URL.createObjectURL(blob);
        if (live) setSrc(url);
      })
      .catch(() => live && setSrc(null));
    return () => {
      live = false;
      if (url) URL.revokeObjectURL(url);
    };
  }, [path, version]);
  const upload = useMutation({ mutationFn: onUpload, onSuccess: onDone });
  const remove = useMutation({ mutationFn: onRemove, onSuccess: onDone });
  const shown = path ? src : null;

  return (
    <div className="w-56 space-y-2 text-sm">
      <p className="font-medium text-slate-700">{label}</p>
      <div
        className={
          round
            ? "flex size-24 items-center justify-center overflow-hidden rounded-full border border-slate-200 bg-slate-50"
            : "flex h-24 w-56 items-center justify-center rounded-md border border-slate-200 bg-white p-2"
        }
      >
        {shown ? (
          <img
            src={shown}
            alt={label}
            className={round ? "size-full object-cover" : "max-h-full max-w-full"}
          />
        ) : (
          <span className="px-2 text-center text-xs text-slate-500">{emptyLabel}</span>
        )}
      </div>
      <FileButton
        label={t("backoffice.site.upload")}
        accept="image/png,image/jpeg"
        disabled={upload.isPending}
        onFile={(file) => upload.mutate(file)}
      />
      {path && (
        <Button variant="ghost" disabled={remove.isPending} onClick={() => remove.mutate()}>
          {t("backoffice.site.removeImage")}
        </Button>
      )}
      <ErrorText error={upload.error ?? remove.error} />
    </div>
  );
}
