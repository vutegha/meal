import { useQuery } from "@tanstack/react-query";
import { Link, useLocation } from "@tanstack/react-router";
import { type ReactNode, useEffect, useState } from "react";
import { useTranslation } from "react-i18next";

import { Logo } from "@/components/Logo";
import { buttonVariants } from "@/components/ui/button";
import { demoAddress, demoQuery } from "@/lib/demo";
import { useFreeLaunch } from "@/lib/launch";
import { SERVICES } from "@/lib/services";
import { caseStudiesQuery } from "@/lib/showcase";
import { publisherQuery } from "@/lib/publisher";
import { pageSeo } from "@/lib/seo";
import { tokenStore } from "@/lib/tokens";
import { cn } from "@/lib/utils";
import { LanguageSwitcher } from "@/components/LanguageSwitcher";
import { SITE_LANGUAGES } from "@/i18n";

/** Accent mangue : réservé aux appels à l'action du site public. */
export const cta = "bg-mango-500 text-ink hover:bg-mango-300";

const navLink =
  "rounded-md px-3 py-2 text-sm font-medium text-slate-700 hover:bg-slate-100 " +
  "[&.active]:text-brand-800";

/** Gabarit des pages publiques : présentation, fonctionnalités, tarifs. */
export function SiteLayout({ children }: { children: ReactNode }) {
  const { t, i18n } = useTranslation();
  // Lien « Études de cas » seulement quand au moins une étude est publiée.
  const hasCaseStudies = (useQuery(caseStudiesQuery).data?.length ?? 0) > 0;
  const [open, setOpen] = useState(false);
  const pathname = useLocation({ select: (location) => location.pathname });
  // Titre de l'onglet propre à chaque page publique (le HTML préconstruit l'a déjà au chargement).
  useEffect(() => {
    const seo = pageSeo(pathname, i18n.language);
    if (seo) document.title = seo.title;
  }, [pathname, i18n.language]);
  const signedIn = !!tokenStore.get();
  // Éditeur réglé au back-office (Factures), avec les valeurs de la facture modèle en attendant.
  const publisher = useQuery(publisherQuery).data;
  const company = publisher?.company_name || "LED Initiatives SARL";
  const brand = company.replace(/\s+SARL$/i, "");
  const site = publisher?.website || "www.ledinitiatives.com";
  const website = /^https?:\/\//.test(site) ? site : `https://${site}`;
  const demo = useQuery(demoQuery).data;
  const free = useFreeLaunch();

  const links = (
    <>
      <Link to="/fonctionnalites" className={navLink} onClick={() => setOpen(false)}>
        {t("site.nav.features")}
      </Link>
      <Link to="/tarifs" className={navLink} onClick={() => setOpen(false)}>
        {t(free ? "site.nav.pricingFree" : "site.nav.pricing")}
      </Link>
      <Link to="/pour-qui" className={navLink} onClick={() => setOpen(false)}>
        {t("site.nav.audience")}
      </Link>
      <Link to="/services" className={navLink} onClick={() => setOpen(false)}>
        {t("site.services.nav")}
      </Link>
    </>
  );
  const account = signedIn ? (
    <Link to="/" className={buttonVariants()}>
      {t("site.nav.openApp")}
    </Link>
  ) : (
    <>
      <a href={demoAddress(demo)} className={cn(navLink, "text-mango-700")}>
        {t("demo.try")}
      </a>
      <Link to="/login" className={navLink}>
        {t("site.nav.login")}
      </Link>
      <Link to="/register" className={cn(buttonVariants(), cta)}>
        {t("site.nav.signup")}
      </Link>
    </>
  );

  return (
    <div className="flex min-h-screen flex-col bg-white">
      <header className="sticky top-0 z-20 border-b border-slate-200 bg-white/90 backdrop-blur">
        <div className="mx-auto flex max-w-6xl items-center gap-2 px-4 py-3">
          <Link to="/" aria-label={t("app.name")} className="mr-4">
            <Logo />
          </Link>
          <nav className="hidden items-center gap-1 md:flex">{links}</nav>
          <div className="ml-auto hidden items-center gap-1 md:flex">
            <LanguageSwitcher className="mr-2" languages={SITE_LANGUAGES} />
            {account}
          </div>
          <LanguageSwitcher className="ml-auto md:hidden" languages={SITE_LANGUAGES} />
          <button
            type="button"
            className={cn(buttonVariants({ variant: "outline" }), "ml-2 md:hidden")}
            aria-expanded={open}
            onClick={() => setOpen((v) => !v)}
          >
            {t("site.nav.menu")}
          </button>
        </div>
        {open && (
          <nav className="flex flex-col gap-1 border-t border-slate-200 px-4 py-3 md:hidden">
            {links}
            <div className="mt-2 flex flex-wrap gap-2">{account}</div>
          </nav>
        )}
      </header>
      <main className="flex-1">{children}</main>
      <footer className="border-t border-slate-200 bg-slate-50">
        <div className="mx-auto grid max-w-6xl gap-8 px-4 py-10 text-sm sm:grid-cols-2 lg:grid-cols-[2fr_1fr_1fr_1fr_1fr]">
          <div className="space-y-2">
            <Logo className="text-base" />
            <p className="max-w-sm text-slate-600">{t("site.footer.tagline")}</p>
            <p className="text-slate-500">
              {t("site.footer.rights", { year: new Date().getFullYear() })}
            </p>
            <p className="text-slate-500">
              {t("site.footer.poweredBy")}{" "}
              <a
                href={website}
                target="_blank"
                rel="noopener noreferrer"
                className="font-medium text-brand-700 hover:underline"
              >
                {brand}
              </a>
            </p>
          </div>
          <div className="space-y-2">
            <p className="font-semibold text-slate-900">{t("site.footer.product")}</p>
            <ul className="space-y-1 text-slate-600">
              <li>
                <Link to="/fonctionnalites" className="hover:text-brand-700">
                  {t("site.nav.features")}
                </Link>
              </li>
              <li>
                <Link to="/tarifs" className="hover:text-brand-700">
                  {t(free ? "site.nav.pricingFree" : "site.nav.pricing")}
                </Link>
              </li>
              <li>
                <Link to="/securite" className="hover:text-brand-700">
                  {t("site.security.nav")}
                </Link>
              </li>
              <li>
                <Link to="/pour-qui" className="hover:text-brand-700">
                  {t("site.nav.audience")}
                </Link>
              </li>
              {hasCaseStudies && (
                <li>
                  <Link to="/etudes-de-cas" className="hover:text-brand-700">
                    {t("site.cases.nav")}
                  </Link>
                </li>
              )}
            </ul>
          </div>
          <div className="space-y-2">
            <p className="font-semibold text-slate-900">{t("site.services.footerTitle")}</p>
            <ul className="space-y-1 text-slate-600">
              {SERVICES.map((key) => (
                <li key={key}>
                  <Link to="/services" search={{ service: key }} className="hover:text-brand-700">
                    {t(`site.services.items.${key}.title`)}
                  </Link>
                </li>
              ))}
            </ul>
          </div>
          <div className="space-y-2">
            <p className="font-semibold text-slate-900">{t("site.footer.legal")}</p>
            <ul className="space-y-1 text-slate-600">
              <li>
                <Link to="/mentions-legales" className="hover:text-brand-700">
                  {t("site.legal.notice")}
                </Link>
              </li>
              <li>
                <Link to="/conditions-generales" className="hover:text-brand-700">
                  {t("site.legal.terms")}
                </Link>
              </li>
              <li>
                <Link to="/licence" className="hover:text-brand-700">
                  {t("site.legal.licence")}
                </Link>
              </li>
              <li>
                <Link to="/confidentialite" className="hover:text-brand-700">
                  {t("site.nav.privacy")}
                </Link>
              </li>
            </ul>
          </div>
          <div className="space-y-2">
            <p className="font-semibold text-slate-900">{t("site.footer.account")}</p>
            <ul className="space-y-1 text-slate-600">
              <li>
                <Link to="/login" className="hover:text-brand-700">
                  {t("site.nav.login")}
                </Link>
              </li>
              <li>
                <Link to="/register" className="hover:text-brand-700">
                  {t("site.nav.signup")}
                </Link>
              </li>
            </ul>
          </div>
        </div>
      </footer>
    </div>
  );
}

export function SectionTitle({ title, intro }: { title: string; intro?: string }) {
  return (
    <div className="mx-auto max-w-2xl text-center">
      <h2 className="text-2xl font-bold tracking-tight text-slate-900 sm:text-3xl">{title}</h2>
      {intro && <p className="mt-3 text-slate-600">{intro}</p>}
    </div>
  );
}
