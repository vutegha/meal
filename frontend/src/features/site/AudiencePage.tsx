import { Link } from "@tanstack/react-router";
import { useTranslation } from "react-i18next";

import { buttonVariants } from "@/components/ui/button";
import { cn } from "@/lib/utils";

import { cta, SiteLayout } from "./SiteLayout";

const AUDIENCES = [
  { key: "ngo", type: "organization" },
  { key: "network", type: "organization" },
  { key: "consultant", type: "individual" },
] as const;

/** « Pour qui ? » : les publics de We MEAL et la formule qui convient à chacun. */
export function AudiencePage() {
  const { t } = useTranslation();
  return (
    <SiteLayout>
      <section className="bg-gradient-to-b from-brand-50 to-white px-4 pt-14 pb-10">
        <div className="mx-auto max-w-3xl text-center">
          <h1 className="text-3xl font-bold tracking-tight text-slate-900 sm:text-4xl">
            {t("site.audience.title")}
          </h1>
          <p className="mt-4 text-lg text-slate-600">{t("site.audience.intro")}</p>
        </div>
      </section>
      <section className="mx-auto grid max-w-6xl gap-6 px-4 pb-16 md:grid-cols-3">
        {AUDIENCES.map(({ key, type }) => (
          <article
            key={key}
            className="flex flex-col rounded-xl border border-slate-200 bg-white p-6 shadow-sm"
          >
            <h2 className="text-lg font-semibold text-slate-900">
              {t(`site.audience.items.${key}.title`)}
            </h2>
            <p className="mt-2 text-sm text-slate-600">{t(`site.audience.items.${key}.text`)}</p>
            <ul className="mt-4 flex-1 space-y-1.5 text-sm text-slate-700">
              {(t(`site.audience.items.${key}.points`, { returnObjects: true }) as string[]).map(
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
              to="/register"
              search={{ type }}
              className={cn(buttonVariants(), cta, "mt-6 self-start")}
            >
              {t(`site.audience.items.${key}.action`)}
            </Link>
          </article>
        ))}
      </section>
      <section className="border-t border-slate-200 bg-slate-50 px-4 py-12">
        <div className="mx-auto max-w-3xl">
          <h2 className="text-2xl font-bold text-slate-900">{t("site.audience.rolesTitle")}</h2>
          <p className="mt-2 text-slate-600">{t("site.audience.rolesIntro")}</p>
          <dl className="mt-6 grid gap-4 sm:grid-cols-2">
            {(
              [
                "admin",
                "project_manager",
                "meal_officer",
                "finance",
                "field_agent",
                "viewer",
              ] as const
            ).map((role) => (
              <div key={role} className="rounded-lg border border-slate-200 bg-white p-4">
                <dt className="font-semibold text-slate-900">{t(`roles.${role}`)}</dt>
                <dd className="mt-1 text-sm text-slate-600">{t(`site.audience.roles.${role}`)}</dd>
              </div>
            ))}
          </dl>
        </div>
      </section>
    </SiteLayout>
  );
}
