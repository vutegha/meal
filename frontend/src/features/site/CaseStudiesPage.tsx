import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { useTranslation } from "react-i18next";

import { buttonVariants } from "@/components/ui/button";
import { caseStudiesQuery, publicImage, type PublicCaseStudy } from "@/lib/showcase";
import { cn } from "@/lib/utils";

import { cta, SiteLayout } from "./SiteLayout";

/** Études de cas publiées avec l'accord écrit de chaque organisation (back-office > Site
 * public). La version anglaise reprend le français là où elle manque. */
export function CaseStudiesPage() {
  const { t } = useTranslation();
  const { data, isPending } = useQuery(caseStudiesQuery);
  const items = data ?? [];
  return (
    <SiteLayout>
      <section className="bg-gradient-to-b from-brand-50 to-white px-4 pt-14 pb-10">
        <div className="mx-auto max-w-3xl text-center">
          <h1 className="text-3xl font-bold tracking-tight text-slate-900 sm:text-4xl">
            {t("site.cases.title")}
          </h1>
          <p className="mt-4 text-lg text-slate-600">{t("site.cases.intro")}</p>
        </div>
      </section>
      <div className="mx-auto max-w-5xl space-y-10 px-4 pb-16">
        {!isPending && items.length === 0 && (
          <p className="rounded-xl border border-dashed border-slate-300 bg-white p-8 text-center text-slate-600">
            {t("site.cases.empty")}
          </p>
        )}
        {items.map((item) => (
          <CaseStudyArticle key={item.id} item={item} />
        ))}
        <div className="text-center">
          <Link to="/register" className={cn(buttonVariants(), cta)}>
            {t("site.cases.cta")}
          </Link>
        </div>
      </div>
    </SiteLayout>
  );
}

// Autant de colonnes que de résultats, pour ne pas laisser de case vide.
const METRIC_COLS: Record<number, string> = {
  1: "sm:grid-cols-1",
  3: "lg:grid-cols-3",
  4: "lg:grid-cols-4",
};

function CaseStudyArticle({ item }: { item: PublicCaseStudy }) {
  const { t, i18n } = useTranslation();
  const en = i18n.language.startsWith("en");
  const pick = (fr: string, english: string) => (en && english) || fr;
  const blocks = [
    ["challenge", pick(item.challenge_fr, item.challenge_en)],
    ["solution", pick(item.solution_fr, item.solution_en)],
    ["results", pick(item.results_fr, item.results_en)],
  ] as const;
  const quote = pick(item.quote_fr, item.quote_en);
  const meta = [pick(item.sector_fr, item.sector_en), item.location].filter(Boolean).join(" · ");

  return (
    <article
      id={item.id}
      className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm"
    >
      <header className="flex flex-wrap items-center gap-5 border-b border-slate-100 p-6">
        {item.logo_url && (
          <img
            src={publicImage(item.logo_url)}
            alt={item.organization}
            className="h-14 w-auto max-w-[180px] object-contain"
            loading="lazy"
          />
        )}
        <div className="min-w-0 flex-1">
          <p className="text-sm font-semibold text-brand-700">
            {item.website ? (
              <a
                href={item.website}
                target="_blank"
                rel="noopener noreferrer"
                className="hover:underline"
              >
                {item.organization}
              </a>
            ) : (
              item.organization
            )}
            {meta && <span className="font-normal text-slate-500"> · {meta}</span>}
          </p>
          <h2 className="mt-1 text-xl font-bold text-slate-900 sm:text-2xl">
            {pick(item.title_fr, item.title_en)}
          </h2>
        </div>
      </header>

      {item.metrics.length > 0 && (
        <dl
          className={cn(
            "grid gap-px bg-slate-100 sm:grid-cols-2",
            METRIC_COLS[item.metrics.length],
          )}
        >
          {item.metrics.map((metric, index) => (
            <div key={index} className="bg-brand-50 p-5">
              <dt className="text-sm text-slate-600">
                {pick(metric.label_fr, metric.label_en ?? "")}
              </dt>
              <dd className="mt-2">
                {metric.before && (
                  <span className="mr-2 text-sm text-slate-500 line-through decoration-slate-400">
                    {metric.before}
                  </span>
                )}
                <span className="text-2xl font-bold text-brand-800">{metric.after}</span>
              </dd>
            </div>
          ))}
        </dl>
      )}

      <div className="grid gap-6 p-6 md:grid-cols-3">
        {blocks
          .filter(([, text]) => text)
          .map(([key, text]) => (
            <section key={key}>
              <h3 className="text-sm font-semibold tracking-wide text-slate-500 uppercase">
                {t(`site.cases.${key}`)}
              </h3>
              <p className="mt-2 whitespace-pre-line text-slate-700">{text}</p>
            </section>
          ))}
      </div>

      {quote && (
        <figure className="border-t border-slate-100 bg-slate-50 px-6 py-5">
          <blockquote className="text-lg text-slate-800 italic">
            {en ? `“${quote}”` : `« ${quote} »`}
          </blockquote>
          {item.quote_author && (
            <figcaption className="mt-2 text-sm text-slate-600">{item.quote_author}</figcaption>
          )}
        </figure>
      )}
    </article>
  );
}
