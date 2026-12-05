import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { useTranslation } from "react-i18next";

import { buttonVariants } from "@/components/ui/button";
import { formatPrice } from "@/lib/billing";
import { catalogQuery } from "@/lib/queries";
import { type Service, SERVICES } from "@/lib/services";
import { cn } from "@/lib/utils";

import { ServiceIcon } from "./ServiceIcon";
import { Testimonials, TrustedBy } from "./Showcase";

import { cta, SectionTitle, SiteLayout } from "./SiteLayout";

const STEPS = ["plan", "prepare", "collect", "report"] as const;
const TRUST = ["validation", "offline", "security"] as const;
const FAQ = ["security", "offline", "payment", "donor"] as const;

export function HomePage() {
  const { t, i18n } = useTranslation();
  const { data: catalog } = useQuery(catalogQuery);
  const trialDays = catalog?.trial_days ?? 14;
  // Prix d'entrée : la formule mensuelle la moins chère du catalogue.
  const lowest = catalog?.plans?.length
    ? Math.min(...catalog.plans.map((plan) => Number(plan.prices.monthly)))
    : null;

  return (
    <SiteLayout>
      <section className="overflow-hidden bg-gradient-to-b from-brand-50 via-white to-white px-4 pt-16 pb-12">
        <div className="mx-auto grid max-w-6xl items-center gap-12 lg:grid-cols-[1fr_1.1fr]">
          <div>
            <h1 className="text-4xl font-bold tracking-tight text-slate-900 sm:text-5xl">
              {t("site.home.title")}
            </h1>
            <p className="mt-5 text-lg text-slate-600">{t("site.home.subtitle")}</p>
            <div className="mt-8 flex flex-wrap gap-3">
              <Link to="/register" className={cn(buttonVariants({ size: "lg" }), cta)}>
                {t("site.home.ctaPrimary")}
              </Link>
              <Link
                to="/services"
                search={{ service: "consulting" }}
                hash="demande"
                className={buttonVariants({ size: "lg", variant: "outline" })}
              >
                {t("site.home.ctaDemo")}
              </Link>
            </div>
            <p className="mt-3 text-sm text-slate-500">
              {t("site.home.trialNote", { days: trialDays })}
            </p>
            <ul className="mt-6 flex flex-wrap gap-2 text-sm">
              {lowest !== null && catalog && (
                <li>
                  <Link
                    to="/tarifs"
                    className="inline-flex rounded-full bg-white px-3 py-1 font-medium text-brand-800 ring-1 ring-brand-200 hover:ring-brand-600"
                  >
                    {t("site.home.offer.price", {
                      price: formatPrice(lowest, catalog.currency, i18n.language),
                    })}
                  </Link>
                </li>
              )}
              {(["payment", "proforma"] as const).map((key) => (
                <li
                  key={key}
                  className="rounded-full bg-white px-3 py-1 text-slate-700 ring-1 ring-slate-200"
                >
                  {t(`site.home.offer.${key}`)}
                </li>
              ))}
            </ul>
          </div>
          <div className="rounded-xl border border-slate-200 bg-white p-2 shadow-xl shadow-brand-900/10">
            <img
              src="/site/apercu.webp"
              alt={t("site.home.previewAlt")}
              className="w-full rounded-lg"
              width={1280}
              height={800}
            />
          </div>
        </div>
      </section>

      <TrustedBy />

      <section className="px-4 pt-16">
        <SectionTitle title={t("site.home.videoTitle")} intro={t("site.home.videoIntro")} />
        <div className="mx-auto mt-8 max-w-4xl overflow-hidden rounded-xl border border-slate-200 bg-ink shadow-xl shadow-brand-900/10">
          <video
            controls
            preload="none"
            playsInline
            poster="/site/videos/traceo-presentation-poster.jpg"
            aria-label={t("site.home.videoLabel")}
            className="aspect-video w-full"
          >
            <source src="/site/videos/traceo-presentation-16x9.mp4" type="video/mp4" />
          </video>
        </div>
      </section>

      <section className="px-4 py-16">
        <SectionTitle title={t("site.home.cycleTitle")} intro={t("site.home.cycleIntro")} />
        <ol className="mx-auto mt-10 grid max-w-6xl gap-6 sm:grid-cols-2 lg:grid-cols-4">
          {STEPS.map((step, index) => (
            <li key={step} className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
              <span className="flex size-9 items-center justify-center rounded-full bg-brand-700 font-semibold text-white">
                {index + 1}
              </span>
              <h3 className="mt-4 text-lg font-semibold text-slate-900">
                {t(`site.home.steps.${step}.title`)}
              </h3>
              <p className="mt-2 text-sm text-slate-600">{t(`site.home.steps.${step}.text`)}</p>
            </li>
          ))}
        </ol>
      </section>

      <section className="bg-brand-900 px-4 py-16 text-white">
        <div className="mx-auto max-w-6xl">
          <h2 className="text-center text-2xl font-bold tracking-tight sm:text-3xl">
            {t("site.home.trustTitle")}
          </h2>
          <div className="mt-10 grid gap-8 md:grid-cols-3">
            {TRUST.map((key) => (
              <div key={key}>
                <h3 className="text-lg font-semibold">{t(`site.home.trust.${key}.title`)}</h3>
                <p className="mt-2 text-sm text-brand-100">{t(`site.home.trust.${key}.text`)}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      <Testimonials />

      <section className="px-4 py-16">
        <SectionTitle title={t("site.home.audienceTitle")} />
        <div className="mx-auto mt-10 grid max-w-4xl gap-6 md:grid-cols-2">
          {(["individual", "organization"] as const).map((type) => (
            <div
              key={type}
              className={cn(
                "flex flex-col rounded-xl border p-6",
                type === "organization" ? "border-brand-600 bg-brand-50" : "border-slate-200",
              )}
            >
              <h3 className="text-lg font-semibold text-slate-900">
                {t(`site.home.${type}.title`)}
              </h3>
              <p className="mt-2 flex-1 text-sm text-slate-600">{t(`site.home.${type}.text`)}</p>
              <Link
                to="/register"
                search={{ type }}
                className={cn(buttonVariants({ variant: "outline" }), "mt-5 self-start")}
              >
                {t("site.nav.signup")}
              </Link>
            </div>
          ))}
        </div>
        <div className="mx-auto mt-6 max-w-4xl rounded-xl border border-slate-200 bg-white p-6">
          <h3 className="text-lg font-semibold text-slate-900">{t("site.home.business.title")}</h3>
          <p className="mt-2 text-sm text-slate-600">{t("site.home.business.text")}</p>
          <Link
            to="/services"
            search={{ service: "impact_study" }}
            className="mt-3 inline-block text-sm font-medium text-brand-700 hover:underline"
          >
            {t("site.home.business.link")} →
          </Link>
        </div>
        <p className="mt-6 text-center">
          <Link
            to="/fonctionnalites"
            className="text-sm font-medium text-brand-700 hover:underline"
          >
            {t("site.home.compare")} →
          </Link>
        </p>
      </section>

      <section className="border-y border-slate-200 bg-slate-50 px-4 py-16">
        <SectionTitle title={t("site.services.homeTitle")} intro={t("site.services.homeIntro")} />
        <ul className="mx-auto mt-10 grid max-w-6xl gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {SERVICES.slice(0, 4).map((key) => (
            <ServiceTeaser key={key} service={key} />
          ))}
        </ul>
        <ul className="mx-auto mt-4 grid max-w-6xl gap-4 sm:grid-cols-3">
          {SERVICES.slice(4).map((key) => (
            <ServiceTeaser key={key} service={key} />
          ))}
        </ul>
        <div className="mt-8 flex flex-wrap justify-center gap-3">
          <Link to="/services" className={buttonVariants({ variant: "outline" })}>
            {t("site.services.ctaAll")}
          </Link>
          <Link to="/services" hash="demande" className={cn(buttonVariants(), cta)}>
            {t("site.services.ctaQuote")}
          </Link>
        </div>
      </section>

      <section className="px-4 pt-16">
        <SectionTitle title={t("site.home.faqTitle")} />
        <div className="mx-auto mt-8 max-w-3xl divide-y divide-slate-200 rounded-xl border border-slate-200 bg-white">
          {FAQ.map((key) => (
            <details key={key} className="group p-5">
              <summary className="flex cursor-pointer list-none items-center justify-between gap-4 font-semibold text-slate-900">
                {t(`site.home.faq.${key}.q`)}
                <span
                  aria-hidden="true"
                  className="text-xl text-brand-700 transition group-open:rotate-45"
                >
                  +
                </span>
              </summary>
              <p className="mt-3 text-sm text-slate-600">{t(`site.home.faq.${key}.a`)}</p>
            </details>
          ))}
        </div>
        <p className="mt-4 text-center">
          <Link to="/tarifs" className="text-sm font-medium text-brand-700 hover:underline">
            {t("site.home.offer.seePricing")} →
          </Link>
        </p>
      </section>

      <section className="px-4 pb-20 pt-16">
        <div className="mx-auto max-w-4xl rounded-2xl bg-brand-700 px-6 py-12 text-center text-white">
          <h2 className="text-2xl font-bold tracking-tight">{t("site.home.finalTitle")}</h2>
          <p className="mx-auto mt-3 max-w-xl text-brand-50">{t("site.home.finalText")}</p>
          <Link
            to="/register"
            className={cn(
              buttonVariants({ size: "lg", variant: "secondary" }),
              "mt-6 bg-white text-brand-800",
            )}
          >
            {t("site.home.ctaPrimary")}
          </Link>
        </div>
      </section>
    </SiteLayout>
  );
}

function ServiceTeaser({ service }: { service: Service }) {
  const { t } = useTranslation();
  return (
    <li>
      <Link
        to="/services"
        search={{ service }}
        className="flex h-full gap-3 rounded-xl border border-slate-200 bg-white p-5 shadow-sm transition hover:border-brand-600"
      >
        <ServiceIcon service={service} className="size-6 shrink-0 text-brand-700" />
        <span>
          <span className="block font-semibold text-slate-900">
            {t(`site.services.items.${service}.title`)}
          </span>
          <span className="mt-1 block text-sm text-slate-600">
            {t(`site.services.items.${service}.text`)}
          </span>
        </span>
      </Link>
    </li>
  );
}
