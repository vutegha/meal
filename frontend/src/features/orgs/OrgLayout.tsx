import { useQuery, useQueryClient, useSuspenseQuery } from "@tanstack/react-query";
import { Link, Outlet, useNavigate, useParams, useRouterState } from "@tanstack/react-router";
import { type ReactNode, useEffect, useState } from "react";
import { useTranslation } from "react-i18next";

import { Icon, type IconName } from "@/components/icons";
import { Logo } from "@/components/Logo";
import { Button } from "@/components/ui";
import { NAV_GROUPS, ORG_PAGES, ORG_SECTION, type OrgPage, pageAccess } from "@/lib/access";
import { type Organization } from "@/lib/api";
import { type Feature, hasFeature } from "@/lib/billing";
import { DRAFTING } from "@/lib/drafting";
import { useOpenProject } from "@/lib/openProject";

import { useDraftingSoon } from "../drafting/DraftingLocked";
import { countPending } from "@/lib/outbox";
import { permissions } from "@/lib/permissions";
import { chatUnreadQuery, meQuery, subscriptionQuery } from "@/lib/queries";
import { endSession } from "@/lib/session";
import { useOnline } from "@/lib/useOnline";
import { useOutboxSync } from "@/lib/useOutboxSync";
import { initials } from "@/lib/schedule";
import { cn } from "@/lib/utils";
import { LanguageSwitcher } from "@/components/LanguageSwitcher";
import { OpenProjectBadge } from "./OpenProjectNotice";
import { OrgLogo } from "./OrgLogo";
import { NotificationBell } from "@/features/notifications/NotificationBell";

/** Adresse et libellé de chaque page du menu. */
const PAGE_LINKS: Record<
  OrgPage,
  { to: string; label: string; icon: IconName; feature?: Feature }
> = {
  myDay: { to: "/orgs/$orgId/ma-journee", label: "nav.myDay", icon: "sun" },
  fieldHome: { to: "/orgs/$orgId/saisies", label: "nav.fieldHome", icon: "clipboard" },
  chat: { to: "/orgs/$orgId/discussion", label: "nav.chat", icon: "comment", feature: "team" },
  commitments: { to: "/orgs/$orgId/engagements", label: "nav.commitments", icon: "target" },
  timesheet: { to: "/orgs/$orgId/timesheet", label: "nav.timesheet", icon: "clock" },
  projects: { to: "/orgs/$orgId", label: "nav.projects", icon: "folder" },
  dashboard: { to: "/orgs/$orgId/dashboard", label: "nav.dashboard", icon: "chart" },
  lessons: {
    to: "/orgs/$orgId/lessons",
    label: "nav.lessons",
    icon: "bulb",
    feature: "org_lessons",
  },
  drafting: { to: "/orgs/$orgId/drafting", label: "drafting.nav", icon: "pen" },
  templates: {
    to: "/orgs/$orgId/templates",
    label: "nav.templates",
    icon: "layers",
    feature: "templates",
  },
  orgProfile: { to: "/orgs/$orgId/organisation", label: "nav.orgProfile", icon: "building" },
  members: { to: "/orgs/$orgId/members", label: "nav.members", icon: "users", feature: "team" },
  billing: { to: "/orgs/$orgId/billing", label: "nav.billing", icon: "card" },
  privacy: { to: "/orgs/$orgId/privacy", label: "nav.privacy", icon: "shield" },
  dataApi: {
    to: "/orgs/$orgId/acces-api",
    label: "nav.dataApi",
    icon: "globe",
    feature: "data_api",
  },
  sso: {
    to: "/orgs/$orgId/connexion-unique",
    label: "nav.sso",
    icon: "shield",
    feature: "sso",
  },
  audit: { to: "/orgs/$orgId/audit", label: "nav.audit", icon: "list", feature: "team" },
  mail: { to: "/orgs/$orgId/messagerie", label: "nav.mail", icon: "inbox" },
  settings: { to: "/orgs/$orgId/reglages", label: "nav.settings", icon: "settings" },
};

/** Pages qu'au moins un rôle peut modifier : « lecture » y signale un accès restreint. */
const editable = (page: OrgPage) =>
  page !== "orgProfile" && Object.values(ORG_PAGES[page]).includes("edit");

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
  // Les onglets de l'espace « Organisation » allument son unique entrée du menu.
  const inSection = active !== null && ORG_SECTION.includes(active);
  const navActive: OrgPage | null = inSection ? "orgProfile" : active;
  const draftingSoon = useDraftingSoon();
  // Une page de projet porte son propre menu vertical : on lui laisse plus de largeur.
  const width = /\/projects\/[^/]+/.test(path) ? "max-w-7xl" : "max-w-5xl";
  useOutboxSync();
  const { data: me } = useSuspenseQuery(meQuery);
  const org = me.organizations.find((o) => o.id === orgId);
  const pageLabel = path.endsWith("/notifications")
    ? t("notifications.bell")
    : path.endsWith("/account")
      ? t("account.title")
      : /\/people\/[^/]+$/.test(path)
        ? t("person.eyebrow")
        : active
          ? t(
              inSection && active !== "orgProfile"
                ? `orgSection.tabs.${active}`
                : PAGE_LINKS[active].label,
            )
          : "";
  // Titre de l'onglet du navigateur : la page, puis l'espace (la page d'un projet pose le sien).
  useEffect(() => {
    if (/\/projects\/[^/]+/.test(path)) return;
    document.title = [pageLabel, org?.name, "Trasséo"].filter(Boolean).join(" · ");
  }, [path, pageLabel, org?.name]);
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
    // Compte individuel : réglages par défaut décrits dans les CGU, pas de page à régler.
    if (page === "privacy" && org?.account_type === "individual") return false;
    const feature = PAGE_LINKS[page].feature;
    // Les pages réservées aux organisations n'apparaissent pas dans un compte individuel.
    return !feature || !org || hasFeature(org, feature);
  };

  const usable = !!org && !org.suspended && !org.access_suspended;
  const { data: chat } = useQuery({
    ...chatUnreadQuery(orgId),
    enabled: online && usable && visible("chat"),
  });
  const chatUnread = chat?.unread ?? 0;

  const openProject = useOpenProject(orgId);
  const sidebar = (
    <div className="flex h-full flex-col gap-5 overflow-y-auto px-3 py-5">
      {/* Le logo est déjà dans la barre du haut sur téléphone ; la cloche y est sur tout écran. */}
      <div className="hidden items-center gap-2 px-2 md:flex">
        <Link to="/orgs/$orgId" params={{ orgId }} aria-label={t("app.name")}>
          <Logo className="text-base" />
        </Link>
      </div>
      <OrgSwitcher orgs={me.organizations} current={org} />
      {openProject && <OpenProjectBadge orgId={orgId} project={openProject} />}
      <nav aria-label={t("nav.main")} className="flex flex-col gap-4">
        {NAV_GROUPS.map((group) => {
          const pages = group.pages.filter(visible);
          if (pages.length === 0) return null;
          return (
            <div
              key={group.key}
              className={cn(
                "flex flex-col gap-0.5",
                group.key === "organization" && "border-t border-slate-200/80 pt-3",
              )}
            >
              {group.key !== "organization" && (
                <p className="px-2.5 pb-1 text-[11px] font-semibold tracking-wider text-slate-400 uppercase">
                  {t(`nav.groups.${group.key}`)}
                </p>
              )}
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
                    aria-current={navActive === page ? "page" : undefined}
                    className={cn(
                      "group flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-sm transition-colors",
                      navActive === page
                        ? "bg-brand-50 font-semibold text-brand-800 ring-1 ring-brand-100"
                        : "text-slate-600 hover:bg-slate-100 hover:text-slate-900",
                    )}
                  >
                    <Icon
                      name={link.icon}
                      className={cn(
                        "size-[18px]",
                        navActive === page
                          ? "text-brand-700"
                          : "text-slate-400 group-hover:text-slate-600",
                      )}
                    />
                    <span className="flex-1 truncate">{t(link.label)}</span>
                    {page === "chat" && <ChatBadge unread={chatUnread} />}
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
      <div className="mt-auto flex flex-col gap-2 border-t border-slate-200/80 pt-4 text-sm">
        <div className="flex items-center justify-between gap-2 px-1">
          <LanguageSwitcher />
          {!online && (
            <span
              role="status"
              className="inline-flex items-center gap-1 rounded-full bg-mango-50 px-2 py-0.5 text-xs font-medium text-mango-700 ring-1 ring-mango-100"
            >
              <Icon name="wifiOff" className="size-3.5" />
              {t("offline.badge")}
            </span>
          )}
        </div>
        <Link
          to="/orgs/$orgId/people/$userId"
          params={{ orgId, userId: me.id }}
          className="flex items-center gap-2.5 rounded-lg p-2 hover:bg-slate-100 md:hidden [&.active]:bg-brand-50"
        >
          <span
            aria-hidden="true"
            className="inline-flex size-9 shrink-0 items-center justify-center rounded-full bg-brand-700 text-xs font-semibold text-white"
          >
            {initials(me.full_name)}
          </span>
          <span className="min-w-0">
            <span className="block truncate font-medium text-slate-900">{me.full_name}</span>
            <span className="block truncate text-xs text-slate-500">
              {role ? t(`roles.${role}`) : ""} · {t("topbar.myProfile")}
            </span>
          </span>
        </Link>
        {me.is_platform_admin && (
          <Link
            to="/back-office"
            className="flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-slate-600 hover:bg-slate-100 hover:text-slate-900 md:hidden"
          >
            <Icon name="settings" className="size-[18px] text-slate-400" />
            {t("backoffice.open")}
          </Link>
        )}
        <button
          type="button"
          onClick={logout}
          className="flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-left text-slate-600 hover:bg-slate-100 hover:text-slate-900 md:hidden"
        >
          <Icon name="logout" className="size-[18px] text-slate-400" />
          {t("common.logout")}
        </button>
      </div>
    </div>
  );

  return (
    <div className="min-h-screen md:flex">
      {/* Téléphone : barre du haut et menu en tiroir. */}
      <header className="sticky top-0 z-50 flex h-14 print:hidden items-center gap-2 border-b border-slate-200/80 bg-white/90 px-4 backdrop-blur md:hidden">
        <Link to="/orgs/$orgId" params={{ orgId }} aria-label={t("app.name")}>
          <Logo className="text-base" />
        </Link>
        {!online && (
          <span className="inline-flex items-center gap-1 rounded-full bg-mango-50 px-2 py-0.5 text-xs font-medium text-mango-700 ring-1 ring-mango-100">
            <Icon name="wifiOff" className="size-3.5" />
            {t("offline.badge")}
          </span>
        )}
        <NotificationBell orgId={orgId} className="ml-auto" />
        <Button
          variant="ghost"
          size="icon"
          aria-label={t("site.nav.menu")}
          aria-expanded={menuOpen}
          aria-controls="org-menu"
          onClick={() => setMenuOpen(!menuOpen)}
        >
          <Icon name={menuOpen ? "close" : "menu"} className="size-5" />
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
          "fixed top-14 bottom-0 left-0 z-40 w-72 max-w-[85vw] border-r border-slate-200/80 bg-white shadow-xl md:sticky md:top-0 md:z-auto md:block md:h-screen md:w-64 md:shrink-0 md:shadow-none print:hidden",
          menuOpen ? "block" : "hidden",
        )}
      >
        {sidebar}
      </aside>
      <div className="min-w-0 flex-1">
        <TopBar
          orgId={orgId}
          orgName={org?.name ?? ""}
          pageLabel={pageLabel}
          me={{ id: me.id, name: me.full_name, platformAdmin: me.is_platform_admin }}
          roleLabel={role ? t(`roles.${role}`) : ""}
          onLogout={logout}
        />
        <main className={`mx-auto ${width} space-y-6 px-4 pt-6 pb-24 sm:px-6 md:pt-8 md:pb-10`}>
          <SecurityBanner orgId={orgId} />
          <SubscriptionBanner org={org} />
          {org?.suspended ? (
            <div
              role="alert"
              className="rounded-xl border border-red-200 bg-red-50 p-5 text-red-900"
            >
              <h1 className="text-lg font-semibold">{t("orgs.suspendedTitle")}</h1>
              <p className="mt-1 text-sm">{t("orgs.suspendedText")}</p>
            </div>
          ) : org?.access_suspended ? (
            <div
              role="alert"
              className="rounded-xl border border-red-200 bg-red-50 p-5 text-red-900"
            >
              <h1 className="text-lg font-semibold">{t("team.memberSuspendedTitle")}</h1>
              <p className="mt-1 text-sm">{t("team.memberSuspendedText")}</p>
            </div>
          ) : (
            <>
              {inSection && (
                <OrgSectionTabs
                  orgId={orgId}
                  orgName={org?.name ?? ""}
                  active={active}
                  pages={ORG_SECTION.filter(visible)}
                />
              )}
              <Outlet />
            </>
          )}
        </main>
      </div>
      <BottomNav
        orgId={orgId}
        active={active}
        path={path}
        visible={visible}
        chatUnread={chatUnread}
      />
    </div>
  );
}

/** Espace « Organisation » : profil, équipe, messagerie, abonnement, données et journal réunis
 * sous une même barre d'onglets. */
function OrgSectionTabs({
  orgId,
  orgName,
  active,
  pages,
}: {
  orgId: string;
  orgName: string;
  active: OrgPage | null;
  pages: OrgPage[];
}) {
  const { t } = useTranslation();
  if (pages.length < 2) return null;
  return (
    <nav
      aria-label={t("orgSection.label", { name: orgName })}
      className="-mx-4 overflow-x-auto border-b border-slate-200/80 px-4 sm:mx-0 sm:px-0"
    >
      <ul className="flex min-w-max gap-1">
        {pages.map((page) => {
          const link = PAGE_LINKS[page];
          const current = active === page;
          return (
            <li key={page}>
              <Link
                to={link.to}
                params={{ orgId }}
                aria-current={current ? "page" : undefined}
                className={cn(
                  "-mb-px inline-flex items-center gap-2 border-b-2 px-3 py-2.5 text-sm transition-colors",
                  current
                    ? "border-brand-700 font-semibold text-brand-800"
                    : "border-transparent text-slate-600 hover:border-slate-300 hover:text-slate-900",
                )}
              >
                <Icon
                  name={link.icon}
                  className={cn("size-4", current ? "text-brand-700" : "text-slate-400")}
                />
                {t(`orgSection.tabs.${page}`)}
              </Link>
            </li>
          );
        })}
      </ul>
    </nav>
  );
}

/** Messages non lus de la discussion de groupe. */
function ChatBadge({ unread, className }: { unread: number; className?: string }) {
  const { t } = useTranslation();
  if (unread === 0) return null;
  return (
    <span
      className={cn(
        "min-w-[1.1rem] rounded-full bg-red-600 px-1 text-center text-[10px] leading-[1.1rem] font-semibold text-white",
        className,
      )}
    >
      <span aria-hidden="true">{unread > 99 ? "99+" : unread}</span>
      <span className="sr-only">{t("chat.unread", { count: unread })}</span>
    </span>
  );
}

/** Téléphone : les destinations du quotidien, toujours à portée de pouce. */
function BottomNav({
  orgId,
  active,
  path,
  visible,
  chatUnread,
}: {
  orgId: string;
  active: OrgPage | null;
  path: string;
  visible: (page: OrgPage) => boolean;
  chatUnread: number;
}) {
  const { t } = useTranslation();
  const third: OrgPage | null = visible("fieldHome")
    ? "fieldHome"
    : visible("dashboard")
      ? "dashboard"
      : null;
  const pages = (["myDay", "projects", third, "chat"] as (OrgPage | null)[]).filter(
    (page): page is OrgPage => !!page && visible(page),
  );
  const item = (current: boolean) =>
    cn(
      "flex flex-1 flex-col items-center justify-center gap-1 px-1 pt-2 pb-1.5 text-[11px] font-medium",
      current ? "text-brand-800" : "text-slate-500",
    );
  const icon = (name: IconName, current: boolean) => (
    <span
      className={cn(
        "inline-flex h-7 w-12 items-center justify-center rounded-full transition-colors",
        current ? "bg-brand-50 text-brand-700" : "text-slate-500",
      )}
    >
      <Icon name={name} className="size-5" />
    </span>
  );
  return (
    <nav
      aria-label={t("nav.bottom")}
      className="fixed inset-x-0 bottom-0 z-30 flex border-t border-slate-200/80 bg-white/95 pb-[env(safe-area-inset-bottom)] backdrop-blur md:hidden"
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
          <span className="relative inline-flex">
            {icon(PAGE_LINKS[page].icon, active === page)}
            {page === "chat" && (
              <ChatBadge unread={chatUnread} className="absolute -top-0.5 right-1" />
            )}
          </span>
          {/* Cinq entrées : le libellé long ne tient pas sur un petit téléphone. */}
          {t(page === "dashboard" ? "nav.dashboardShort" : PAGE_LINKS[page].label)}
        </Link>
      ))}
      <Link
        to="/orgs/$orgId/notifications"
        params={{ orgId }}
        aria-current={path.endsWith("/notifications") ? "page" : undefined}
        className={item(path.endsWith("/notifications"))}
      >
        {icon("inbox", path.endsWith("/notifications"))}
        {t("notifications.bell")}
      </Link>
    </nav>
  );
}

/** Organisation courante ; ouvre la liste des autres espaces dont la personne est membre.
 * Pas de création ici : un espace se crée à l'inscription, pas depuis un autre espace. */
function OrgSwitcher({
  orgs,
  current,
}: {
  orgs: Organization[];
  current: Organization | undefined;
}) {
  const { t } = useTranslation();
  const [open, setOpen] = useState(false);

  return (
    <div className="rounded-xl border border-slate-200/80 bg-slate-50/60">
      <button
        type="button"
        aria-expanded={open}
        aria-label={t("orgs.switch")}
        onClick={() => setOpen((v) => !v)}
        className="flex w-full items-center gap-2.5 rounded-xl p-2 text-left hover:bg-slate-100/70"
      >
        <OrgLogo
          orgId={current?.id ?? ""}
          name={current?.name ?? ""}
          version={current?.logo_version}
          className="size-9 shrink-0 rounded-lg bg-white text-xs font-bold text-brand-800 shadow-sm ring-1 ring-slate-200"
        />
        <span className="min-w-0 flex-1">
          <span className="block truncate text-sm font-semibold text-slate-900">
            {current?.name ?? "—"}
          </span>
          {current?.plan && (
            <span className="block truncate text-xs text-slate-500">
              {t(`billing.plans.${current.plan}`, { defaultValue: current.plan })}
            </span>
          )}
        </span>
        <Icon
          name="chevronDown"
          className={cn("text-slate-400 transition-transform", open && "rotate-180")}
        />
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
        </div>
      )}
    </div>
  );
}

/** Mot de passe initial à remplacer, ou double authentification conseillée à un administrateur. */
function SecurityBanner({ orgId }: { orgId: string }) {
  const { t } = useTranslation();
  const { data: me } = useSuspenseQuery(meQuery);
  const onAccount = useRouterState({ select: (s) => s.location.pathname.endsWith("/account") });
  if (onAccount || !(me.must_change_password || me.mfa_recommended)) return null;
  return (
    <Notice tone="warning" icon="shield">
      <span className="flex-1">
        {me.must_change_password ? t("account.mustChange") : t("account.mfaRecommended")}
      </span>
      <Link
        to="/orgs/$orgId/account"
        params={{ orgId }}
        className="inline-flex shrink-0 items-center gap-1 font-semibold underline-offset-2 hover:underline"
      >
        {t("account.goToAccount")}
        <Icon name="arrowRight" className="size-3.5" />
      </Link>
    </Notice>
  );
}

/** Essai en cours, abonnement expiré ou crédits épuisés. Le détail de l'abonnement est réservé à
 * l'administrateur ; les autres membres ne voient que l'expiration, qui bloque leur travail. */
function SubscriptionBanner({ org }: { org: Organization | undefined }) {
  const { t } = useTranslation();
  const isAdmin = permissions.manageOrg(org?.role);
  const { data: sub } = useQuery({
    ...subscriptionQuery(org?.id ?? ""),
    enabled: !!org && isAdmin,
  });
  const [now] = useState(() => Date.now());
  if (!org) return null;
  let text = "";
  let tone: NoticeTone = "info";
  if (!isAdmin) {
    if (org.subscription_status !== "expired") return null;
    text = t("billing.banner.expiredMember");
    tone = "danger";
  } else if (!sub || sub.free_launch) {
    // Lancement gratuit : ni essai, ni échéance, ni crédits à racheter.
    return null;
  } else if (sub.status === "expired") {
    text = t("billing.banner.expired");
    tone = "danger";
  } else if (sub.status === "trialing" && sub.trial_ends_at) {
    const days = Math.max(0, Math.ceil((Date.parse(sub.trial_ends_at) - now) / 86_400_000));
    text = t("billing.banner.trial", { count: days });
  } else if (sub.cycle === "usage" && sub.credits === 0) {
    text = t("billing.banner.noCredits");
    tone = "warning";
  }
  if (!text) return null;
  return (
    <Notice tone={tone} icon={tone === "info" ? "clock" : "alert"}>
      <span className="flex-1">{text}</span>
      {isAdmin && (
        <Link
          to="/orgs/$orgId/billing"
          params={{ orgId: org.id }}
          className="inline-flex shrink-0 items-center gap-1 font-semibold underline-offset-2 hover:underline"
        >
          {t("billing.banner.action")}
          <Icon name="arrowRight" className="size-3.5" />
        </Link>
      )}
    </Notice>
  );
}

type NoticeTone = "info" | "warning" | "danger";

const NOTICE_TONES: Record<NoticeTone, string> = {
  info: "border-brand-100 bg-brand-50/70 text-brand-900 [&_svg]:text-brand-700",
  warning: "border-mango-100 bg-mango-50 text-mango-700 [&_svg]:text-mango-600",
  danger: "border-red-200 bg-red-50 text-red-900 [&_svg]:text-red-600",
};

/** Bandeau d'information en tête de page (sécurité, abonnement). */
function Notice({
  tone,
  icon,
  children,
}: {
  tone: NoticeTone;
  icon: IconName;
  children: ReactNode;
}) {
  return (
    <div
      className={cn(
        "flex flex-col gap-1.5 rounded-xl border px-3.5 py-2.5 text-[13px] leading-snug sm:flex-row sm:items-center sm:gap-3 sm:px-4 sm:py-3 sm:text-sm",
        NOTICE_TONES[tone],
      )}
    >
      <Icon name={icon} className="hidden size-5 sm:block" />
      {children}
    </div>
  );
}

/** Écran large : barre horizontale en haut de page, avec l'espace et la page en cours, la cloche
 * et le menu du compte (mon profil, mon compte, profil de l'organisation, déconnexion). */
function TopBar({
  orgId,
  orgName,
  pageLabel,
  me,
  roleLabel,
  onLogout,
}: {
  orgId: string;
  orgName: string;
  pageLabel: string;
  me: { id: string; name: string; platformAdmin: boolean };
  roleLabel: string;
  onLogout: () => void;
}) {
  const { t } = useTranslation();
  const [open, setOpen] = useState(false);
  useEffect(() => {
    if (!open) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") setOpen(false);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open]);
  const item =
    "flex w-full items-center gap-2.5 rounded-md px-2.5 py-2 text-left text-sm text-slate-700 hover:bg-slate-100 hover:text-slate-900";
  return (
    <header className="sticky top-0 z-30 hidden h-16 print:hidden items-center gap-4 border-b border-slate-200/80 bg-white/85 px-6 backdrop-blur md:flex">
      <nav aria-label={t("topbar.orgProfile")} className="flex min-w-0 items-center gap-2 text-sm">
        <Link
          to="/orgs/$orgId/organisation"
          params={{ orgId }}
          className="inline-flex min-w-0 items-center gap-2 rounded-md px-1.5 py-1 font-medium text-slate-600 hover:bg-slate-100 hover:text-slate-900"
        >
          <Icon name="building" className="text-slate-400" />
          <span className="truncate">{orgName}</span>
        </Link>
        {pageLabel && (
          <>
            <Icon name="chevronRight" className="size-3.5 text-slate-300" />
            <span className="truncate font-semibold text-slate-900">{pageLabel}</span>
          </>
        )}
      </nav>
      <div className="ml-auto flex items-center gap-2">
        <NotificationBell orgId={orgId} />
        <div className="relative">
          <button
            type="button"
            aria-label={t("topbar.userMenu")}
            aria-expanded={open}
            aria-haspopup="menu"
            onClick={() => setOpen((v) => !v)}
            className="flex items-center gap-2.5 rounded-full py-1 pr-2 pl-1 hover:bg-slate-100"
          >
            <span
              aria-hidden="true"
              className="inline-flex size-8 items-center justify-center rounded-full bg-brand-700 text-xs font-semibold text-white"
            >
              {initials(me.name)}
            </span>
            <span className="hidden text-left lg:block">
              <span className="block max-w-40 truncate text-sm leading-tight font-medium text-slate-900">
                {me.name}
              </span>
              <span className="block text-xs leading-tight text-slate-500">{roleLabel}</span>
            </span>
            <Icon
              name="chevronDown"
              className={cn("text-slate-400 transition-transform", open && "rotate-180")}
            />
          </button>
          {open && (
            <>
              <div
                className="fixed inset-0 z-10"
                aria-hidden="true"
                onClick={() => setOpen(false)}
              />
              <div
                role="menu"
                className="absolute right-0 z-20 mt-2 w-60 rounded-xl border border-slate-200 bg-white p-1.5 shadow-lg"
              >
                <Link
                  role="menuitem"
                  to="/orgs/$orgId/people/$userId"
                  params={{ orgId, userId: me.id }}
                  onClick={() => setOpen(false)}
                  className={item}
                >
                  <Icon name="user" className="text-slate-400" />
                  {t("topbar.myProfile")}
                </Link>
                <Link
                  role="menuitem"
                  to="/orgs/$orgId/account"
                  params={{ orgId }}
                  onClick={() => setOpen(false)}
                  className={item}
                >
                  <Icon name="settings" className="text-slate-400" />
                  {t("topbar.account")}
                </Link>
                <Link
                  role="menuitem"
                  to="/orgs/$orgId/organisation"
                  params={{ orgId }}
                  onClick={() => setOpen(false)}
                  className={item}
                >
                  <Icon name="building" className="text-slate-400" />
                  {t("topbar.orgProfile")}
                </Link>
                {me.platformAdmin && (
                  <Link role="menuitem" to="/back-office" className={item}>
                    <Icon name="shield" className="text-slate-400" />
                    {t("backoffice.open")}
                  </Link>
                )}
                <div className="my-1 border-t border-slate-100" />
                <button
                  role="menuitem"
                  type="button"
                  onClick={() => {
                    setOpen(false);
                    onLogout();
                  }}
                  className={item}
                >
                  <Icon name="logout" className="text-slate-400" />
                  {t("common.logout")}
                </button>
              </div>
            </>
          )}
        </div>
      </div>
    </header>
  );
}
