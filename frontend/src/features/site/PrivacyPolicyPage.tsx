import { useTranslation } from "react-i18next";

import { SiteLayout } from "./SiteLayout";

const SECTIONS = [
  "data",
  "purposes",
  "protection",
  "recordings",
  "chat",
  "mobile",
  "sensitive",
  "defaults",
  "rights",
  "contact",
] as const;

/** Engagements de confidentialité de la plateforme, en langage simple. */
export function PrivacyPolicyPage() {
  const { t } = useTranslation();
  return (
    <SiteLayout>
      <article className="mx-auto max-w-3xl px-4 py-14">
        <h1 className="text-3xl font-bold tracking-tight text-slate-900">
          {t("site.privacy.title")}
        </h1>
        <p className="mt-4 text-lg text-slate-600">{t("site.privacy.intro")}</p>
        <div className="mt-10 space-y-8">
          {SECTIONS.map((key) => (
            <section key={key}>
              <h2 className="text-xl font-semibold text-slate-900">
                {t(`site.privacy.sections.${key}.title`)}
              </h2>
              <p className="mt-2 leading-relaxed text-slate-700">
                {t(`site.privacy.sections.${key}.text`)}
              </p>
            </section>
          ))}
        </div>
      </article>
    </SiteLayout>
  );
}
