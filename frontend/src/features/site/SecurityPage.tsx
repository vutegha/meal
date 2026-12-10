import { Link } from "@tanstack/react-router";
import { useTranslation } from "react-i18next";

import { SiteLayout } from "./SiteLayout";

const SECTIONS = ["hosting", "access", "personal", "ai", "service", "partners"] as const;

/**
 * Page publique « Sécurité et hébergement » (comparaison C3) : ce qu'un appel d'offres d'ONG
 * internationale demande (lieu des données, sauvegardes, accès, IA, engagement de service,
 * sous-traitants). Chaque affirmation correspond à ce que fait le code ; les valeurs propres à
 * l'hébergement réel sont entre crochets tant que l'éditeur ne les a pas fixées.
 */
export function SecurityPage() {
  const { t } = useTranslation();
  return (
    <SiteLayout>
      <section className="bg-gradient-to-b from-brand-50 to-white px-4 pt-14 pb-10">
        <div className="mx-auto max-w-3xl text-center">
          <h1 className="text-3xl font-bold tracking-tight text-slate-900 sm:text-4xl">
            {t("site.security.title")}
          </h1>
          <p className="mt-4 text-lg text-slate-600">{t("site.security.intro")}</p>
        </div>
      </section>
      <section className="mx-auto grid max-w-6xl gap-6 px-4 pb-10 md:grid-cols-2">
        {SECTIONS.map((key) => {
          const items = t(`site.security.sections.${key}.items`, {
            returnObjects: true,
          }) as string[];
          return (
            <div key={key} className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
              <h2 className="text-lg font-semibold text-slate-900">
                {t(`site.security.sections.${key}.title`)}
              </h2>
              <ul className="mt-4 space-y-2.5 text-sm text-slate-700">
                {items.map((item) => (
                  <li key={item} className="flex gap-2">
                    <span aria-hidden className="font-bold text-brand-600">
                      ✓
                    </span>
                    <span>{item}</span>
                  </li>
                ))}
              </ul>
            </div>
          );
        })}
      </section>
      <section className="mx-auto max-w-3xl px-4 pb-16 text-center text-sm text-slate-600">
        <p>{t("site.security.documents")}</p>
        <p className="mt-3">
          <Link to="/confidentialite" className="font-medium text-brand-700 hover:underline">
            {t("site.security.privacyLink")}
          </Link>
          {" · "}
          <a
            href="mailto:info@ledinitiatives.com"
            className="font-medium text-brand-700 hover:underline"
          >
            info@ledinitiatives.com
          </a>
        </p>
      </section>
    </SiteLayout>
  );
}
