import { useMutation, useQuery, useQueryClient, useSuspenseQuery } from "@tanstack/react-query";
import { Link, Outlet, useNavigate, useParams, useRouterState } from "@tanstack/react-router";
import { type FormEvent, useEffect, useState } from "react";
import { useTranslation } from "react-i18next";

import { Logo } from "@/components/Logo";
import { Button } from "@/components/ui";
import { NAV_GROUPS, ORG_PAGES, type OrgPage, pageAccess } from "@/lib/access";
import { api, type Organization } from "@/lib/api";
import { type Feature, hasFeature } from "@/lib/billing";
import { DRAFTING } from "@/lib/drafting";

import { useDraftingSoon } from "../drafting/DraftingLocked";
import { countPending } from "@/lib/outbox";
import { permissions } from "@/lib/permissions";
import { meQuery, subscriptionQuery } from "@/lib/queries";
import { endSession } from "@/lib/session";
import { useOnline } from "@/lib/useOnline";
import { useOutboxSync } from "@/lib/useOutboxSync";
import { cn } from "@/lib/utils";
import { LanguageSwitcher } from "@/components/LanguageSwitcher";
import { NotificationBell } from "@/features/notifications/NotificationBell";

/** Adresse et libellé de chaque page du menu. */
const PAGE_LINKS: Record<OrgPage, { to: string; label: string; feature?: Feature }> = {
  myDay: { to: "/orgs/$orgId/ma-journee", label: "nav.myDay" },
  fieldHome: { to: "/orgs/$orgId/saisies", label: "nav.fieldHome" },
  commitments: { to: "/orgs/$orgId/engagements", label: "nav.commitments" },
  projects: { to: "/orgs/$orgId", label: "nav.projects" },
  dashboard: { to: "/orgs/$orgId/dashboard", label: "nav.dashboard" },
  lessons: { to: "/orgs/$orgId/lessons", label: "nav.lessons", feature: "org_lessons" },
  drafting: { to: "/orgs/$orgId/drafting", label: "drafting.nav" },
  templates: { to: "/orgs/$orgId/templates", label: "nav.templates", feature: "templates" },
  members: { to: "/orgs/$orgId/members", label: "nav.members", feature: "team" },
  billing: { to: "/orgs/$orgId/billing", label: "nav.billing" },
  privacy: { to: "/orgs/$orgId/privacy", label: "nav.privacy" },
  audit: { to: "/orgs/$orgId/audit", label: "nav.audit", feature: "team" },
};

/** Pages qu'au moins un rôle peut modifier : « lecture » y signale un accès restreint. */
const editable = (page: OrgPage) => Object.values(ORG_PAGES[page]).includes("edit");

/** La page du menu où se trouve l'adresse affichée (les projets englobent chaque projet). */
function currentPage(path: string): OrgPage | null {
  const match = Object.entries(PAGE_LINKS).find(
    ([page, { to }]) =>
      page !== "projects" &&
      new RegExp(`^${to.replace("$orgId", "[^/]+")}(/|$)`).test(path.replace(/\/$/, "")),
  );
  if (match) return match[0] as OrgPage;
  // À faire, Mon compte… ne sont pas dans le menu : aucune entrée n'est alors surlignée.
  return /^\/orgs\/[^/]+(\/projects(\/.*)?)?\/?$/.test(path) ? "projects" : null;
}

export function OrgLayout() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const { orgId } = useParams({ from: "/orgs/$orgId" });
  const online = useOnline();
  const path = useRouterState({ select: (state) => state.location.pathname });
  const active = currentPage(path);
  const draftingSoon = useDraftingSoon();
  // Une page de projet porte son propre menu vertical : on lui laisse plus de largeur.
  const width = /\/projects\/[^/]+/.test(path) ? "max-w-7xl" : "max-w-5xl";
  useOutboxSync();
  const { data: me } = useSuspenseQuery(meQuery);
  const org = me.organizations.find((o) => o.id === orgId);
  // Titre de l'onglet du navigateur : la page, puis l'espace (la page d'un projet pose le sien).
  useEffect(() => {
    if (/\/projects\/[^/]+/.test(path)) return;
    const label = path.endsWith("/notifications")
      ? t("notifications.bell")
      : path.endsWith("/account")
        ? t("account.title")
        : active
          ? t(PAGE_LINKS[active].label)
          : "";
    document.title = [label, org?.name, "Tracéo"].filter(Boolean).join(" · ");
  }, [path, active, org?.name, t]);
  const role = org?.role;
  // Le menu du téléphone s'ouvre pour la page affichée et se referme quand on en change.
  const [menuPath, setMenuPath] = useState<string | null>(null);
  const menuOpen = menuPath === path;
  const setMenuOpen = (open: boolean) => setMenuPath(open ? path : null);
  useEffect(() => {
    if (!menuOpen) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") setMenuPath(null);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [menuOpen]);

  const logout = async () => {
    // La file d'envoi est effacée avec la session : prévenir s'il reste des saisies non envoyées.
    const pending = await countPending();
    if (pending > 0 && !window.confirm(t("auth.logoutPending", { count: pending }))) return;
    await endSession(queryClient);
    await navigate({ to: "/login" });
  };

  const visible = (page: OrgPage) => {
    if (!pageAccess(page, role)) return false;
    const feature = PAGE_LINKS[page].feature;
    // Les pages réservées aux organisations n'apparaissent pas dans un compte individuel.
    return !feature || !org || hasFeature(org, feature);
  };

  const sidebar = (
    <div className="flex h-full flex-col gap-5 overflow-y-auto px-3 py-4">
      {/* Sur téléphone, le logo et la cloche sont déjà dans la barre du haut. */}
      <div className="hidden items-center justify-between gap-2 px-2 md:flex">
        <Link to="/orgs/$orgId" params={{ orgId }} aria-label={t("app.name")}>
          <Logo className="text-base" />
        </Link>
        <NotificationBell orgId={orgId} />
      </div>
      <OrgSwitcher orgs={me.organizations} current={org} />
      <nav aria-label={t("nav.main")} className="flex flex-col gap-4">
        {NAV_GROUPS.map((group) => {
          const pages = group.pages.filter(visible);
          if (pages.length === 0) return null;
          return (
            <div key={group.key} className="flex flex-col gap-0.5">
              <p className="px-2 pb-1 text-[11px] font-semibold tracking-wider text-slate-500 uppercase">
                {t(`nav.groups.${group.key}`)}
              </p>
              {pages.map((page) => {
                const link = PAGE_LINKS[page];
                const access = pageAccess(page, role);
                return (
                  <Link
                    key={page}
                    to={link.to}
                    params={{ orgId }}
                    // L'accueil est « Ma journée » ou « Mes saisies » : « Projets » ouvre la liste.
                    search={page === "projects" ? { projets: true } : {}}
                    aria-current={active === page ? "page" : undefined}
                    className={cn(
                      "flex items-center justify-between gap-2 rounded-md px-2 py-1.5 text-sm",
                      active === page
                        ? "bg-brand-50 font-semibold text-brand-800"
                        : "text-slate-700 hover:bg-slate-100",
                    )}
                  >
                    <span>{t(link.label)}</span>
                    {page === "drafting" && org && !org.features.includes(DRAFTING) ? (
                      <span className="rounded bg-mango-50 px-1 py-0.5 text-[10px] font-semibold text-mango-700 uppercase">
                        {t(draftingSoon ? "drafting.soon" : "drafting.option")}
                      </span>
                    ) : (
                      access === "read" &&
                      editable(page) && (
                        <span className="text-[10px] font-semibold tracking-wide text-slate-500 uppercase">
                          {t("access.readOnly")}
                        </span>
                      )
                    )}
                  </Link>
                );
              })}
            </div>
          );
        })}
      </nav>
      <div className="mt-auto flex flex-col gap-1 border-t border-slate-200 pt-3 text-sm">
        {!online && (
          <span
            role="status"
            className="mb-1 self-start rounded bg-mango-100 px-2 py-0.5 text-xs font-medium text-mango-700"
          >
            {t("offline.badge")}
          </span>
        )}
        <LanguageSwitcher className="mb-1 self-start" />
        <Link
          to="/orgs/$orgId/account"
          params={{ orgId }}
          className="rounded-md px-2 py-1.5 hover:bg-slate-100 [&.active]:bg-brand-50"
        >
          <span className="block font-medium text-slate-900">{me.full_name}</span>
          <span className="block text-xs text-slate-500">
            {role ? t(`roles.${role}`) : ""} · {t("account.nav")}
          </span>
        </Link>
        {me.is_platform_admin && (
          <Link
            to="/back-office"
            className="rounded-md px-2 py-1.5 text-slate-700 hover:bg-slate-100"
          >
            {t("backoffice.open")}
          </Link>
        )}
        <button
          type="button"
          onClick={logout}
          className="rounded-md px-2 py-1.5 text-left text-slate-700 hover:bg-slate-100"
        >
          {t("common.logout")}
        </button>
      </div>
    </div>
  );

  return (
    <div className="min-h-screen md:flex">
      {/* Téléphone : barre du haut et menu en tiroir. */}
      <header className="sticky top-0 z-50 flex h-14 items-center gap-3 border-b border-slate-200 bg-white px-4 md:hidden">
        <Link to="/orgs/$orgId" params={{ orgId }} aria-label={t("app.name")}>
          <Logo className="text-base" />
        </Link>
        {!online && (
          <span className="rounded bg-mango-100 px-2 py-0.5 text-xs font-medium text-mango-700">
            {t("offline.badge")}
          </span>
        )}
        <NotificationBell orgId={orgId} className="ml-auto" />
        <Button
          variant="ghost"
          className="border border-slate-300"
          aria-expanded={menuOpen}
          aria-controls="org-menu"
          onClick={() => setMenuOpen(!menuOpen)}
        >
          {t("site.nav.menu")}
        </Button>
      </header>
      {menuOpen && (
        <div
          className="fixed inset-x-0 top-14 bottom-0 z-30 bg-slate-900/30 md:hidden"
          onClick={() => setMenuOpen(false)}
          aria-hidden="true"
        />
      )}
      <aside
        id="org-menu"
        className={cn(
          "fixed top-14 bottom-0 left-0 z-40 w-72 max-w-[85vw] border-r border-slate-200 bg-white shadow-xl md:sticky md:top-0 md:z-auto md:block md:h-screen md:w-60 md:shrink-0 md:shadow-none",
          menuOpen ? "block" : "hidden",
        )}
      >
        {sidebar}
      </aside>
      <div className="min-w-0 flex-1">
        <SecurityBanner orgId={orgId} width={width} />
        <SubscriptionBanner org={org} width={width} />
        <main className={`mx-auto ${width} space-y-6 px-4 pt-6 pb-24 md:pb-6`}>
          {org?.suspended ? (
            <div
              role="alert"
              className="rounded-xl border border-red-200 bg-red-50 p-5 text-red-900"
            >
              <h1 className="text-lg font-semibold">{t("orgs.suspendedTitle")}</h1>
              <p className="mt-1 text-sm">{t("orgs.suspendedText")}</p>
            </div>
          ) : (
            <Outlet />
          )}
        </main>
      </div>
      <BottomNav orgId={orgId} active={active} path={path} visible={visible} />
    </div>
  );
}

/** Téléphone : les quatre destinations du quotidien, toujours à portée de pouce. */
function BottomNav({
  orgId,
  active,
  path,
  visible,
}: {
  orgId: string;
  active: OrgPage | null;
  path: string;
  visible: (page: OrgPage) => boolean;
}) {
  const { t } = useTranslation();
  const third: OrgPage | null = visible("fieldHome")
    ? "fieldHome"
    : visible("dashboard")
      ? "dashboard"
      : null;
  const pages = (["myDay", "projects", third] as (OrgPage | null)[]).filter(
    (page): page is OrgPage => !!page && visible(page),
  );
  const item = (current: boolean) =>
    cn(
      "flex flex-1 flex-col items-center justify-center gap-0.5 px-1 py-2 text-[11px] font-medium",
      current ? "text-brand-800" : "text-slate-600",
    );
  return (
    <nav
      aria-label={t("nav.bottom")}
      className="fixed inset-x-0 bottom-0 z-30 flex border-t border-slate-200 bg-white pb-[env(safe-area-inset-bottom)] md:hidden"
    >
      {pages.map((page) => (
        <Link
          key={page}
          to={PAGE_LINKS[page].to}
          params={{ orgId }}
          search={page === "projects" ? { projets: true } : {}}
          aria-current={active === page ? "page" : undefined}
          className={item(active === page)}
        >
          <span
            aria-hidden="true"
            className={cn(
              "h-1 w-6 rounded-full",
              active === page ? "bg-brand-700" : "bg-transparent",
            )}
          />
          {t(PAGE_LINKS[page].label)}
        </Link>
      ))}
      <Link
        to="/orgs/$orgId/notifications"
        params={{ orgId }}
        aria-current={path.endsWith("/notifications") ? "page" : undefined}
        className={item(path.endsWith("/notifications"))}
      >
        <span
          aria-hidden="true"
          className={cn(
            "h-1 w-6 rounded-full",
            path.endsWith("/notifications") ? "bg-brand-700" : "bg-transparent",
          )}
        />
        {t("notifications.bell")}
      </Link>
    </nav>
  );
}

/** Organisation courante ; ouvre la liste des autres et la création d'une nouvelle. */
function OrgSwitcher({
  orgs,
  current,
}: {
  orgs: Organization[];
  current: Organization | undefined;
}) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [open, setOpen] = useState(false);
  const [name, setName] = useState("");

  const create = useMutation({
    mutationFn: () => api.createOrganization(name),
    onSuccess: async (created) => {
      await queryClient.invalidateQueries({ queryKey: ["me"] });
      setOpen(false);
      setName("");
      await navigate({ to: "/orgs/$orgId", params: { orgId: created.id } });
    },
  });
  const submit = (event: FormEvent) => {
    event.preventDefault();
    create.mutate();
  };

  return (
    <div className="rounded-lg border border-slate-200">
      <button
        type="button"
        aria-expanded={open}
        aria-label={t("orgs.switch")}
        onClick={() => setOpen((v) => !v)}
        className="flex w-full items-center justify-between gap-2 px-3 py-2 text-left"
      >
        <span className="min-w-0">
          <span className="block truncate text-sm font-semibold text-slate-900">
            {current?.name ?? "—"}
          </span>
          {current?.plan && (
            <span className="block truncate text-xs text-slate-500">
              {t(`billing.plans.${current.plan}`, { defaultValue: current.plan })}
            </span>
          )}
        </span>
        <span aria-hidden="true" className="text-slate-400">
          {open ? "▴" : "▾"}
        </span>
      </button>
      {open && (
        <div className="border-t border-slate-200 p-2">
          <ul className="flex flex-col gap-0.5">
            {orgs.map((o) => (
              <li key={o.id}>
                <Link
                  to="/orgs/$orgId"
                  params={{ orgId: o.id }}
                  onClick={() => setOpen(false)}
                  aria-current={o.id === current?.id ? "true" : undefined}
                  className={cn(
                    "block truncate rounded-md px-2 py-1.5 text-sm hover:bg-slate-100",
                    o.id === current?.id && "font-semibold text-brand-800",
                  )}
                >
                  {o.name}
                </Link>
              </li>
            ))}
          </ul>
          <form
            onSubmit={submit}
            className="mt-2 flex flex-col gap-2 border-t border-slate-100 pt-2"
          >
            <input
              aria-label={t("orgs.newOrganization")}
              placeholder={t("orgs.newOrganization")}
              className="rounded-md border border-slate-300 px-2 py-1.5 text-sm"
              required
              minLength={2}
              value={name}
              onChange={(e) => setName(e.target.value)}
            />
            <Button type="submit" size="sm" disabled={create.isPending}>
              {t("orgs.create")}
            </Button>
          </form>
        </div>
      )}
    </div>
  );
}

/** Mot de passe initial à remplacer, ou double authentification conseillée à un administrateur. */
function SecurityBanner({ orgId, width }: { orgId: string; width: string }) {
  const { t } = useTranslation();
  const { data: me } = useSuspenseQuery(meQuery);
  const onAccount = useRouterState({ select: (s) => s.location.pathname.endsWith("/account") });
  if (onAccount || !(me.must_change_password || me.mfa_recommended)) return null;
  return (
    <div className="bg-mango-50 text-mango-700">
      <div
        className={`mx-auto flex ${width} flex-wrap items-center gap-x-3 gap-y-0.5 px-4 py-1.5 text-xs sm:py-2 sm:text-sm`}
      >
        <span>
          {me.must_change_password ? t("account.mustChange") : t("account.mfaRecommended")}
        </span>
        <Link
          to="/orgs/$orgId/account"
          params={{ orgId }}
          className="font-medium underline underline-offset-2"
        >
          {t("account.goToAccount")}
        </Link>
      </div>
    </div>
  );
}

/** Essai en cours, abonnement expiré ou crédits épuisés. Le détail de l'abonnement est réservé à
 * l'administrateur ; les autres membres ne voient que l'expiration, qui bloque leur travail. */
function SubscriptionBanner({ org, width }: { org: Organization | undefined; width: string }) {
  const { t } = useTranslation();
  const isAdmin = permissions.manageOrg(org?.role);
  const { data: sub } = useQuery({
    ...subscriptionQuery(org?.id ?? ""),
    enabled: !!org && isAdmin,
  });
  const [now] = useState(() => Date.now());
  if (!org) return null;
  let text = "";
  let tone = "bg-brand-50 text-brand-900";
  if (!isAdmin) {
    if (org.subscription_status !== "expired") return null;
    text = t("billing.banner.expiredMember");
    tone = "bg-red-50 text-red-900";
  } else if (!sub) {
    return null;
  } else if (sub.status === "expired") {
    text = t("billing.banner.expired");
    tone = "bg-red-50 text-red-900";
  } else if (sub.status === "trialing" && sub.trial_ends_at) {
    const days = Math.max(0, Math.ceil((Date.parse(sub.trial_ends_at) - now) / 86_400_000));
    text = t("billing.banner.trial", { count: days });
  } else if (sub.cycle === "usage" && sub.credits === 0) {
    text = t("billing.banner.noCredits");
    tone = "bg-mango-50 text-mango-700";
  }
  if (!text) return null;
  return (
    <div className={tone}>
      <div
        className={`mx-auto flex ${width} flex-wrap items-center gap-x-3 gap-y-0.5 px-4 py-1.5 text-xs sm:py-2 sm:text-sm`}
      >
        <span>{text}</span>
        {isAdmin && (
          <Link
            to="/orgs/$orgId/billing"
            params={{ orgId: org.id }}
            className="font-medium underline underline-offset-2"
          >
            {t("billing.banner.action")}
          </Link>
        )}
      </div>
    </div>
  );
}
