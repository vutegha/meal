import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, Outlet, useNavigate, useRouterState } from "@tanstack/react-router";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { Logo } from "@/components/Logo";
import { Button } from "@/components/ui";
import { meQuery } from "@/lib/queries";
import { endSession } from "@/lib/session";
import { cn } from "@/lib/utils";
import { LanguageSwitcher } from "@/components/LanguageSwitcher";
import { SITE_LANGUAGES } from "@/i18n";

const SECTIONS = [
  {
    key: "steering",
    links: [
      { to: "/back-office", label: "overview", exact: true },
      { to: "/back-office/journal", label: "journal", exact: false },
    ],
  },
  {
    key: "clients",
    links: [
      {
        to: "/back-office/abonnements",
        label: "subscriptions",
        exact: false,
        also: "/back-office/clients",
      },
      { to: "/back-office/paiements", label: "payments", exact: false },
      { to: "/back-office/factures", label: "invoicing", exact: false },
    ],
  },
  {
    key: "consulting",
    links: [{ to: "/back-office/demandes", label: "requests", exact: false }],
  },
  {
    key: "platform",
    links: [
      { to: "/back-office/site", label: "site", exact: false },
      { to: "/back-office/messagerie", label: "messaging", exact: false },
      { to: "/back-office/comptes", label: "accounts", exact: false },
    ],
  },
] as const;

/** Back-office de la plateforme : habillage sombre et bandeau permanent, pour ne jamais le
 * confondre avec l'espace d'un client. Il ne montre aucune donnée de projet. */
export function BackOfficeLayout() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const { data: me } = useQuery(meQuery);
  const path = useRouterState({ select: (s) => s.location.pathname.replace(/\/$/, "") });
  // Le menu du téléphone s'ouvre pour la page affichée et se referme quand on en change.
  const [menuPath, setMenuPath] = useState<string | null>(null);
  const menuOpen = menuPath === path;
  const setMenuOpen = (open: boolean) => setMenuPath(open ? path : null);
  const home = me?.organizations[0];

  const logout = async () => {
    await endSession(queryClient);
    await navigate({ to: "/login" });
  };

  const linkClass = (active: boolean) =>
    cn(
      "block rounded-md px-2 py-1.5 text-sm",
      active ? "bg-slate-800 font-semibold text-white" : "text-slate-300 hover:bg-slate-800",
    );

  const sidebar = (
    <div className="flex h-full flex-col gap-5 overflow-y-auto px-3 py-4">
      <Link to="/back-office" aria-label={t("app.name")} className="px-2">
        <Logo tone="light" mono className="text-base" />
      </Link>
      <p className="rounded-md bg-mango-500 px-2 py-1.5 text-center text-[11px] font-bold tracking-wider text-ink uppercase">
        {t("backoffice.badge")}
      </p>
      <nav aria-label={t("backoffice.badge")} className="flex flex-col gap-4">
        {SECTIONS.map((section) => (
          <div key={section.key} className="flex flex-col gap-0.5">
            <p className="px-2 pb-1 text-[11px] font-semibold tracking-wider text-slate-500 uppercase">
              {t(`backoffice.groups.${section.key}`)}
            </p>
            {section.links.map((link) => {
              const active = link.exact
                ? path === link.to
                : path.startsWith(link.to) || ("also" in link && path.startsWith(link.also));
              return (
                <Link
                  key={link.to}
                  to={link.to}
                  aria-current={active ? "page" : undefined}
                  className={linkClass(active)}
                >
                  {t(`backoffice.nav.${link.label}`)}
                </Link>
              );
            })}
          </div>
        ))}
      </nav>
      <div className="mt-auto flex flex-col gap-1 border-t border-slate-800 pt-3 text-sm">
        <LanguageSwitcher tone="dark" className="mb-1 self-start" languages={SITE_LANGUAGES} />
        <Link to="/back-office/compte" className={linkClass(path === "/back-office/compte")}>
          <span className="block font-medium text-white">{me?.full_name}</span>
          <span className="block text-xs text-slate-400">
            {me?.platform_role === "support" ? t("backoffice.supportRole") : t("backoffice.role")}
          </span>
        </Link>
        {home && (
          <Link to="/orgs/$orgId" params={{ orgId: home.id }} className={linkClass(false)}>
            {t("backoffice.leave")}
          </Link>
        )}
        <button
          type="button"
          onClick={logout}
          className="rounded-md px-2 py-1.5 text-left text-slate-300 hover:bg-slate-800"
        >
          {t("common.logout")}
        </button>
      </div>
    </div>
  );

  return (
    <div className="min-h-screen bg-slate-100 md:flex">
      <header className="sticky top-0 z-30 flex items-center gap-3 bg-ink px-4 py-2.5 md:hidden">
        <Logo tone="light" mono className="text-base" />
        <span className="rounded bg-mango-500 px-1.5 py-0.5 text-[10px] font-bold text-ink uppercase">
          {t("backoffice.short")}
        </span>
        <Button
          variant="ghost"
          className="ml-auto border border-slate-600 text-white hover:bg-slate-800"
          aria-expanded={menuOpen}
          aria-controls="bo-menu"
          onClick={() => setMenuOpen(!menuOpen)}
        >
          {t("site.nav.menu")}
        </Button>
      </header>
      {menuOpen && (
        <div
          className="fixed inset-0 z-30 bg-slate-900/40 md:hidden"
          onClick={() => setMenuOpen(false)}
          aria-hidden="true"
        />
      )}
      <aside
        id="bo-menu"
        className={cn(
          "fixed inset-y-0 left-0 z-40 w-64 bg-ink md:sticky md:top-0 md:z-auto md:block md:h-screen md:w-56 md:shrink-0",
          menuOpen ? "block" : "hidden",
        )}
      >
        {sidebar}
      </aside>
      <main className="min-w-0 flex-1">
        <div className="mx-auto max-w-7xl space-y-6 px-4 py-6">
          <Outlet />
        </div>
      </main>
    </div>
  );
}

export function BackOfficeTitle({ title, subtitle }: { title: string; subtitle?: string }) {
  const { t } = useTranslation();
  return (
    <div className="flex flex-wrap items-end justify-between gap-3">
      <div>
        <h1 className="text-2xl font-semibold text-slate-900">{title}</h1>
        {subtitle && <p className="mt-1 text-sm text-slate-600">{subtitle}</p>}
      </div>
      <p className="rounded-md border border-slate-200 bg-white px-2.5 py-1.5 text-xs text-slate-600">
        {t("backoffice.guard")}
      </p>
    </div>
  );
}
