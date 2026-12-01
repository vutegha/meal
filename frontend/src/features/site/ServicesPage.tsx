import { useMutation } from "@tanstack/react-query";
import { Link, useSearch } from "@tanstack/react-router";
import { type FormEvent, useEffect, useId, useState } from "react";
import { useTranslation } from "react-i18next";

import { ErrorText, Field, Select } from "@/components/ui";
import { buttonVariants } from "@/components/ui/button";
import { Textarea } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { type Service, SERVICES, SERVICES_EMAIL, servicesApi } from "@/lib/services";
import { cn } from "@/lib/utils";

import { ServiceIcon } from "./ServiceIcon";
import { cta, SectionTitle, SiteLayout } from "./SiteLayout";

const APPROACH = ["listen", "offer", "deliver", "transfer"] as const;
export const FORM_ID = "demande";

/** Services de conseil de l'éditeur, en plus de l'abonnement, et demande de devis. */
export function ServicesPage() {
  const { t } = useTranslation();
  const { service } = useSearch({ from: "/services" });

  // Arrivée depuis « Demander ce service » : on descend jusqu'au formulaire.
  useEffect(() => {
    if (service) document.getElementById(FORM_ID)?.scrollIntoView({ block: "start" });
  }, [service]);

  return (
    <SiteLayout>
      <section className="bg-gradient-to-b from-brand-50 to-white px-4 pt-14 pb-10">
        <div className="mx-auto max-w-3xl text-center">
          <p className="text-sm font-semibold tracking-wide text-brand-700 uppercase">
            {t("site.services.eyebrow")}
          </p>
          <h1 className="mt-3 text-3xl font-bold tracking-tight text-slate-900 sm:text-4xl">
            {t("site.services.title")}
          </h1>
          <p className="mt-4 text-lg text-slate-600">{t("site.services.intro")}</p>
          <a href={`#${FORM_ID}`} className={cn(buttonVariants({ size: "lg" }), cta, "mt-8")}>
            {t("site.services.ctaQuote")}
          </a>
        </div>
      </section>

      <section className="mx-auto grid max-w-6xl gap-6 px-4 pb-16 sm:grid-cols-2 lg:grid-cols-3">
        {SERVICES.map((key) => (
          <article
            key={key}
            aria-labelledby={`service-${key}`}
            className="flex flex-col rounded-xl border border-slate-200 bg-white p-6 shadow-sm"
          >
            <span className="flex size-11 items-center justify-center rounded-lg bg-brand-50 text-brand-700">
              <ServiceIcon service={key} className="size-6" />
            </span>
            <h2 id={`service-${key}`} className="mt-4 text-lg font-semibold text-slate-900">
              {t(`site.services.items.${key}.title`)}
            </h2>
            <p className="mt-2 text-sm text-slate-600">{t(`site.services.items.${key}.text`)}</p>
            <ul className="mt-4 flex-1 space-y-1.5 text-sm text-slate-700">
              {(t(`site.services.items.${key}.points`, { returnObjects: true }) as string[]).map(
                (point) => (
                  <li key={point} className="flex gap-2">
                    <span aria-hidden="true" className="text-brand-600">
                      ✓
                    </span>
                    {point}
                  </li>
                ),
              )}
            </ul>
            <Link
              to="/services"
              search={{ service: key }}
              resetScroll={false}
              className="mt-5 self-start text-sm font-medium text-brand-700 hover:underline"
            >
              {t("site.services.requestThis")} →
            </Link>
          </article>
        ))}
        <div className="flex flex-col justify-center rounded-xl bg-brand-700 p-6 text-white sm:col-span-2 lg:col-span-2">
          <h2 className="text-lg font-semibold">{t("site.services.otherTitle")}</h2>
          <p className="mt-2 text-sm text-brand-50">{t("site.services.otherText")}</p>
          <Link
            to="/services"
            search={{ service: "other" }}
            resetScroll={false}
            className={cn(buttonVariants(), cta, "mt-5 self-start")}
          >
            {t("site.services.ctaQuote")}
          </Link>
        </div>
      </section>

      <section className="border-y border-slate-200 bg-slate-50 px-4 py-16">
        <SectionTitle title={t("site.services.approachTitle")} />
        <ol className="mx-auto mt-10 grid max-w-6xl gap-6 sm:grid-cols-2 lg:grid-cols-4">
          {APPROACH.map((step, index) => (
            <li key={step} className="rounded-xl border border-slate-200 bg-white p-6">
              <span className="flex size-9 items-center justify-center rounded-full bg-brand-700 font-semibold text-white">
                {index + 1}
              </span>
              <h3 className="mt-4 font-semibold text-slate-900">
                {t(`site.services.approach.${step}.title`)}
              </h3>
              <p className="mt-2 text-sm text-slate-600">
                {t(`site.services.approach.${step}.text`)}
              </p>
            </li>
          ))}
        </ol>
      </section>

      <section id={FORM_ID} className="scroll-mt-20 px-4 py-16">
        <div className="mx-auto max-w-2xl">
          <SectionTitle
            title={t("site.services.form.title")}
            intro={t("site.services.form.intro")}
          />
          <QuoteForm key={service ?? ""} initial={service} />
          <p className="mt-6 text-center text-sm text-slate-600">
            {t("site.services.form.direct")}{" "}
            <a
              href={`mailto:${SERVICES_EMAIL}`}
              className="font-medium text-brand-700 hover:underline"
            >
              {SERVICES_EMAIL}
            </a>
          </p>
        </div>
      </section>
    </SiteLayout>
  );
}

function QuoteForm({ initial }: { initial?: Service }) {
  const { t, i18n } = useTranslation();
  const consentId = useId();
  const messageId = useId();
  const empty = {
    service: initial ?? ("meal_system" as Service),
    full_name: "",
    organization: "",
    email: "",
    phone: "",
    country: "",
    message: "",
    consent: false,
    website: "",
  };
  const [form, setForm] = useState(empty);
  const set = (field: keyof typeof empty) => (event: { target: { value: string } }) =>
    setForm((f) => ({ ...f, [field]: event.target.value }));
  const send = useMutation({
    mutationFn: () =>
      servicesApi.request({ ...form, language: i18n.language === "en" ? "en" : "fr" }),
  });

  const submit = (event: FormEvent) => {
    event.preventDefault();
    send.mutate();
  };

  if (send.isSuccess)
    return (
      <div
        role="status"
        className="mt-8 rounded-xl border border-brand-200 bg-brand-50 p-6 text-center"
      >
        <p className="text-lg font-semibold text-brand-900">
          {t("site.services.form.successTitle")}
        </p>
        <p className="mt-2 text-sm text-slate-700">{t("site.services.form.successText")}</p>
        <button
          type="button"
          className={cn(buttonVariants({ variant: "outline" }), "mt-5")}
          onClick={() => {
            setForm(empty);
            send.reset();
          }}
        >
          {t("site.services.form.another")}
        </button>
      </div>
    );

  return (
    <form
      onSubmit={submit}
      className="mt-8 space-y-4 rounded-xl border border-slate-200 bg-white p-6 shadow-sm"
    >
      <Select
        label={t("site.services.form.service")}
        value={form.service}
        onChange={set("service")}
      >
        {[...SERVICES, "other" as const].map((key) => (
          <option key={key} value={key}>
            {t(`site.services.items.${key}.title`)}
          </option>
        ))}
      </Select>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field
          label={t("site.services.form.fullName")}
          autoComplete="name"
          required
          minLength={2}
          value={form.full_name}
          onChange={set("full_name")}
        />
        <Field
          label={t("site.services.form.organization")}
          autoComplete="organization"
          value={form.organization}
          onChange={set("organization")}
        />
        <Field
          label={t("site.services.form.email")}
          type="email"
          autoComplete="email"
          required
          value={form.email}
          onChange={set("email")}
        />
        <Field
          label={t("site.services.form.phone")}
          type="tel"
          autoComplete="tel"
          value={form.phone}
          onChange={set("phone")}
        />
      </div>
      <Field
        label={t("site.services.form.country")}
        autoComplete="country-name"
        value={form.country}
        onChange={set("country")}
      />
      <div className="space-y-1">
        <Label htmlFor={messageId}>{t("site.services.form.message")}</Label>
        <Textarea
          id={messageId}
          rows={5}
          required
          minLength={10}
          maxLength={5000}
          placeholder={t("site.services.form.messageHint")}
          value={form.message}
          onChange={set("message")}
        />
      </div>
      {/* Piège à robots : invisible pour les personnes, rempli par les robots. */}
      <div aria-hidden="true" className="absolute -left-[9999px] h-0 overflow-hidden">
        <label>
          Website
          <input tabIndex={-1} autoComplete="off" value={form.website} onChange={set("website")} />
        </label>
      </div>
      <div className="flex items-start gap-2 text-sm text-slate-700">
        <input
          id={consentId}
          type="checkbox"
          required
          className="mt-0.5 size-4 accent-brand-700"
          checked={form.consent}
          onChange={(e) => setForm((f) => ({ ...f, consent: e.target.checked }))}
        />
        <label htmlFor={consentId}>
          {t("site.services.form.consent")}{" "}
          <Link to="/confidentialite" className="text-brand-700 underline">
            {t("site.services.form.consentLink")}
          </Link>
          .
        </label>
      </div>
      <ErrorText error={send.error} />
      <button
        type="submit"
        disabled={send.isPending}
        className={cn(buttonVariants({ size: "lg" }), cta, "w-full")}
      >
        {send.isPending ? t("site.services.form.sending") : t("site.services.form.submit")}
      </button>
    </form>
  );
}
