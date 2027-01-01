import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { buttonVariants } from "@/components/ui/button";
import { type Cycle, FEATURES, formatPrice } from "@/lib/billing";
import { useFreeLaunch } from "@/lib/launch";
import { catalogQuery } from "@/lib/queries";
import { cn } from "@/lib/utils";

import { CycleToggle, PlanCard } from "./plans";
import { SectionTitle, SiteLayout } from "./SiteLayout";

const FAQ = ["credit", "trial", "switch", "cancel", "currency"] as const;

export function PricingPage() {
  const { t, i18n } = useTranslation();
  const [cycle, setCycle] = useState<Cycle>("monthly");
  const { data: catalog, error } = useQuery(catalogQuery);
  const plans = catalog?.plans ?? [];
  // Lancement gratuit : formules sans prix, ni cycle de paiement, ni questions sur le paiement.
  const free = useFreeLaunch();
  // Ce qui distingue les formules ; le reste est commun à toutes.
  const different = FEATURES.filter(
    (feature) => !plans.every((plan) => plan.features.includes(feature)),
  );

  return (
    <SiteLayout>
      <section className="bg-gradient-to-b from-brand-50 to-white px-4 pt-14 pb-10">
        <div className="mx-auto max-w-3xl text-center">
          <h1 className="text-3xl font-bold tracking-tight text-slate-900 sm:text-4xl">
            {t(free ? "site.pricing.free.title" : "site.pricing.title")}
          </h1>
          <p className="mt-4 text-lg text-slate-600">
            {t(free ? "site.pricing.free.subtitle" : "site.pricing.subtitle")}
          </p>
          {!free && (
            <div className="mt-8">
              <CycleToggle value={cycle} onChange={setCycle} />
            </div>
          )}
        </div>
      </section>

      <section className="mx-auto max-w-6xl px-4 pb-16">
        {error && (
          <p role="alert" className="text-center text-sm text-red-700">
            {t("common.error")}
          </p>
        )}
        {!catalog && !error && <p className="text-center text-slate-500">{t("common.loading")}</p>}
        <div className="grid gap-6 sm:grid-cols-2 lg:grid-cols-4">
          {catalog &&
            plans.map((plan, index) => (
              <PlanCard
                key={plan.id}
                plan={plan}
                previous={index > 0 ? plans[index - 1] : undefined}
                cycle={cycle}
                catalog={catalog}
                highlighted={plan.id === "team"}
                summary
                action={
                  <Link
                    to="/register"
                    search={{
                      type: plan.account_type,
                      plan: plan.id,
                      ...(free ? {} : { cycle }),
                    }}
                    className={cn(
                      buttonVariants({
                        variant: plan.id === "team" ? "default" : "outline",
                        size: "lg",
                      }),
                      "w-full",
                    )}
                  >
                    {t("site.pricing.choose", { plan: t(`billing.plans.${plan.id}`) })}
                  </Link>
                }
              />
            ))}
        </div>
      </section>

      {catalog && different.length > 0 && (
        <section className="bg-slate-50 px-4 py-16">
          <SectionTitle title={t("site.pricing.compareTitle")} />
          <div className="mx-auto mt-8 max-w-5xl overflow-x-auto rounded-xl border border-slate-200 bg-white">
            <table className="w-full text-xs sm:text-sm">
              <thead>
                <tr className="border-b border-slate-200 text-left">
                  <th className="p-2 font-medium text-slate-500 sm:p-3">
                    {t("site.features.feature")}
                  </th>
                  {plans.map((plan) => (
                    <th
                      key={plan.id}
                      className="px-1 py-2 text-center font-semibold text-slate-900 sm:p-3"
                    >
                      {t(`billing.plans.${plan.id}`)}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {different.map((feature) => (
                  <tr key={feature} className="border-b border-slate-100 last:border-0">
                    <th scope="row" className="p-2 text-left font-normal text-slate-700 sm:p-3">
                      {t(`billing.features.${feature}`)}
                    </th>
                    {plans.map((plan) => {
                      const ok = plan.features.includes(feature);
                      return (
                        <td key={plan.id} className="px-1 py-2 text-center sm:p-3">
                          <span
                            className={ok ? "font-bold text-brand-600" : "text-slate-300"}
                            aria-label={t(
                              ok ? "site.pricing.included" : "site.pricing.notIncluded",
                            )}
                          >
                            {ok ? "✓" : "–"}
                          </span>
                        </td>
                      );
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="mt-4 text-center text-sm text-slate-600">
            {t("site.pricing.compareRest")}{" "}
            <Link to="/fonctionnalites" className="font-medium text-brand-700 hover:underline">
              {t("site.pricing.seeFeatures")}
            </Link>
          </p>
        </section>
      )}

      {catalog && catalog.addons.length > 0 && (
        <section className={cn("px-4 pt-16", free && "pb-16")}>
          <SectionTitle title={t("site.pricing.addonsTitle")} />
          <p className="mx-auto mt-3 max-w-2xl text-center text-slate-600">
            {t(free ? "site.pricing.free.addonsIntro" : "site.pricing.addonsIntro")}
          </p>
          <div className="mx-auto mt-8 grid max-w-3xl gap-4">
            {catalog.addons.map((addon) => (
              <div key={addon.id} className="rounded-xl border border-slate-200 p-6">
                <h3 className="text-lg font-semibold text-slate-900">
                  {t(`billing.addons.names.${addon.id}`)}
                </h3>
                <p className="mt-2 text-sm text-slate-600">
                  {t(`billing.addons.descriptions.${addon.id}`)}
                </p>
                <p className="mt-3 text-sm font-medium text-slate-900">
                  {free
                    ? t("billing.addons.includedFree")
                    : addon.available &&
                        addon.prices.monthly !== null &&
                        addon.prices.annual !== null
                      ? t("billing.addons.price", {
                          monthly: formatPrice(
                            addon.prices.monthly,
                            catalog.currency,
                            i18n.language,
                          ),
                          annual: formatPrice(addon.prices.annual, catalog.currency, i18n.language),
                          count: addon.monthly_credits ?? 0,
                        })
                      : t("billing.addons.soon")}
                </p>
              </div>
            ))}
          </div>
        </section>
      )}

      {/* Essai et paiements : la FAQ revient avec les prix, à la fin du lancement gratuit. */}
      {!free && (
        <section className="px-4 py-16">
          <SectionTitle title={t("site.pricing.faqTitle")} />
          <div className="mx-auto mt-8 max-w-3xl divide-y divide-slate-200 rounded-xl border border-slate-200">
            {FAQ.map((key) => (
              <details key={key} className="group p-5">
                <summary className="cursor-pointer list-none font-medium text-slate-900 marker:hidden">
                  <span className="mr-2 inline-block text-brand-600 transition group-open:rotate-90">
                    ›
                  </span>
                  {t(`site.pricing.faq.${key}.q`)}
                </summary>
                <p className="mt-3 pl-5 text-sm text-slate-600">{t(`site.pricing.faq.${key}.a`)}</p>
              </details>
            ))}
          </div>
        </section>
      )}
    </SiteLayout>
  );
}
