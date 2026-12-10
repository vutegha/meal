import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { useTranslation } from "react-i18next";

import { caseStudiesQuery, publicImage, showcaseQuery } from "@/lib/showcase";

import { SectionTitle } from "./SiteLayout";

/** Organisations de référence (logos gérés dans le back-office) ; rien tant qu'aucune n'est
 * publiée. */
export function TrustedBy() {
  const { t } = useTranslation();
  const { data } = useQuery(showcaseQuery);
  const cases = useQuery(caseStudiesQuery).data ?? [];
  const references = data?.references ?? [];
  if (references.length === 0) return null;
  return (
    <section aria-labelledby="trusted-by" className="border-y border-slate-200 bg-white px-4 py-10">
      <h2
        id="trusted-by"
        className="text-center text-sm font-semibold tracking-wider text-slate-500 uppercase"
      >
        {t("site.home.trustedBy")}
      </h2>
      <ul className="mx-auto mt-6 flex max-w-5xl flex-wrap items-center justify-center gap-x-12 gap-y-6">
        {references.map((reference) => {
          const content = reference.logo_url ? (
            <img
              src={publicImage(reference.logo_url)}
              alt={reference.name}
              className="h-16 w-auto max-w-[300px] object-contain sm:h-20"
              loading="lazy"
            />
          ) : (
            <span className="font-display text-xl font-bold text-slate-700">{reference.name}</span>
          );
          return (
            <li key={reference.id}>
              {reference.website ? (
                <a
                  href={reference.website}
                  target="_blank"
                  rel="noopener noreferrer"
                  title={reference.name}
                  className="block opacity-90 transition hover:opacity-100"
                >
                  {content}
                </a>
              ) : (
                content
              )}
            </li>
          );
        })}
      </ul>
      {cases.length > 0 && (
        <p className="mt-6 text-center">
          <Link
            to="/etudes-de-cas"
            className="text-sm font-semibold text-brand-700 hover:underline"
          >
            {t("site.cases.readThem", { count: cases.length })} →
          </Link>
        </p>
      )}
    </section>
  );
}

/** Avis d'experts publiés avec leur accord ; la version anglaise reprend le français si elle
 * manque. */
export function Testimonials() {
  const { t, i18n } = useTranslation();
  const { data } = useQuery(showcaseQuery);
  const items = data?.testimonials ?? [];
  if (items.length === 0) return null;
  const en = i18n.language.startsWith("en");
  return (
    <section className="bg-brand-50 px-4 py-16">
      <SectionTitle title={t("site.home.expertsTitle")} intro={t("site.home.expertsIntro")} />
      <ul className="mx-auto mt-10 grid max-w-6xl gap-6 md:grid-cols-2 lg:grid-cols-3">
        {items.map((item) => {
          const quote = (en && item.quote_en) || item.quote_fr;
          const role = (en && item.role_en) || item.role_fr;
          return (
            <li key={item.id}>
              <figure className="flex h-full flex-col rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
                <svg aria-hidden="true" viewBox="0 0 32 24" className="h-6 w-8 fill-mango-500">
                  <path d="M0 24V14C0 6.3 4.2 1.6 12.6 0l1.3 3.2C9.6 4.6 7.4 7.2 7.2 11H13v13H0Zm18 0V14c0-7.7 4.2-12.4 12.6-14l1.3 3.2c-4.3 1.4-6.5 4-6.7 7.8H31v13H18Z" />
                </svg>
                <blockquote className="mt-4 flex-1 text-slate-700">{quote}</blockquote>
                <figcaption className="mt-6 flex items-center gap-3">
                  {item.photo_url ? (
                    <img
                      src={publicImage(item.photo_url)}
                      alt=""
                      className="size-12 rounded-full object-cover"
                      loading="lazy"
                    />
                  ) : (
                    <span
                      aria-hidden="true"
                      className="flex size-12 items-center justify-center rounded-full bg-brand-700 font-semibold text-white"
                    >
                      {initials(item.author_name)}
                    </span>
                  )}
                  <span className="text-sm">
                    <span className="block font-semibold text-slate-900">{item.author_name}</span>
                    <span className="block text-slate-600">
                      {[role, item.organization].filter(Boolean).join(", ")}
                    </span>
                  </span>
                </figcaption>
              </figure>
            </li>
          );
        })}
      </ul>
    </section>
  );
}

function initials(name: string): string {
  return name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase())
    .join("");
}
