import type { QueryClient } from "@tanstack/react-query";
import { RootLayout } from "@/components/RootLayout";
import { NotFoundPage } from "@/components/NotFoundPage";
import {
  createRootRouteWithContext,
  createRoute,
  createRouter,
  lazyRouteComponent,
  redirect,
  type RouterHistory,
} from "@tanstack/react-router";

import { LoginPage } from "@/features/auth/LoginPage";
import { FeatureGate } from "@/features/orgs/FeatureGate";
import { RoleGate } from "@/features/orgs/RoleGate";
import { OrgLayout } from "@/features/orgs/OrgLayout";
import { PROJECT_TABS, type ProjectTab } from "@/features/projects/tabs";
import { homePage } from "@/lib/access";
import type { AccountType } from "@/lib/api";
import { type Cycle, CYCLES } from "@/lib/billing";
import { projectsQuery } from "@/lib/queries";
import { loadProfile } from "@/lib/session";
import { isService, type Service } from "@/lib/services";
import { tokenStore } from "@/lib/tokens";
import { AppError } from "@/components/AppError";

// Chaque page est un fichier JavaScript à part, chargé quand on l'ouvre : le premier affichage
// sur un téléphone en 3G ne télécharge que la coque de l'application et la page demandée. Le
// service worker garde ensuite toutes les pages pour le hors-ligne.
const AccountPage = lazyRouteComponent(
  () => import("@/features/account/AccountPage"),
  "AccountPage",
);
const OrgSettingsPage = lazyRouteComponent(
  () => import("@/features/orgs/OrgSettingsPage"),
  "OrgSettingsPage",
);
const MailSettingsPage = lazyRouteComponent(
  () => import("@/features/orgs/MailSettingsPage"),
  "MailSettingsPage",
);
const OrgProfilePage = lazyRouteComponent(
  () => import("@/features/profiles/OrgProfilePage"),
  "OrgProfilePage",
);
const PersonProfilePage = lazyRouteComponent(
  () => import("@/features/profiles/PersonProfilePage"),
  "PersonProfilePage",
);
const BackOfficeLayout = lazyRouteComponent(
  () => import("@/features/admin/BackOfficeLayout"),
  "BackOfficeLayout",
);
const OverviewPage = lazyRouteComponent(
  () => import("@/features/admin/OverviewPage"),
  "OverviewPage",
);
const SubscriptionsPage = lazyRouteComponent(
  () => import("@/features/admin/SubscriptionsPage"),
  "SubscriptionsPage",
);
const InvoicingPage = lazyRouteComponent(
  () => import("@/features/admin/InvoicingPage"),
  "InvoicingPage",
);
const OrganizationPage = lazyRouteComponent(
  () => import("@/features/admin/OrganizationPage"),
  "OrganizationPage",
);
const AccountsPage = lazyRouteComponent(
  () => import("@/features/admin/AccountsPage"),
  "AccountsPage",
);
const JournalPage = lazyRouteComponent(() => import("@/features/admin/JournalPage"), "JournalPage");
const PaymentsPage = lazyRouteComponent(
  () => import("@/features/admin/PaymentsPage"),
  "PaymentsPage",
);
const NotificationsPage = lazyRouteComponent(
  () => import("@/features/notifications/NotificationsPage"),
  "NotificationsPage",
);
const AuditPage = lazyRouteComponent(() => import("@/features/orgs/AuditPage"), "AuditPage");
const TimesheetPage = lazyRouteComponent(
  () => import("@/features/orgs/TimesheetPage"),
  "TimesheetPage",
);
const CommitmentsPage = lazyRouteComponent(
  () => import("@/features/orgs/CommitmentsPage"),
  "CommitmentsPage",
);
const ChatPage = lazyRouteComponent(() => import("@/features/orgs/ChatPage"), "ChatPage");
const MyDayPage = lazyRouteComponent(() => import("@/features/orgs/MyDayPage"), "MyDayPage");
const FieldHomePage = lazyRouteComponent(
  () => import("@/features/orgs/FieldHomePage"),
  "FieldHomePage",
);
const CaseStudiesPage = lazyRouteComponent(
  () => import("@/features/site/CaseStudiesPage"),
  "CaseStudiesPage",
);
const AudiencePage = lazyRouteComponent(
  () => import("@/features/site/AudiencePage"),
  "AudiencePage",
);
const PrivacyPolicyPage = lazyRouteComponent(
  () => import("@/features/site/PrivacyPolicyPage"),
  "PrivacyPolicyPage",
);
const LegalNoticePage = lazyRouteComponent(
  () => import("@/features/site/legal/LegalPage"),
  "LegalNoticePage",
);
const TermsPage = lazyRouteComponent(() => import("@/features/site/legal/LegalPage"), "TermsPage");
const LicencePage = lazyRouteComponent(
  () => import("@/features/site/legal/LegalPage"),
  "LicencePage",
);
const ForgotPasswordPage = lazyRouteComponent(
  () => import("@/features/auth/ForgotPasswordPage"),
  "ForgotPasswordPage",
);
const RegisterPage = lazyRouteComponent(
  () => import("@/features/auth/RegisterPage"),
  "RegisterPage",
);
const VerifyEmailPage = lazyRouteComponent(
  () => import("@/features/auth/VerifyEmailPage"),
  "VerifyEmailPage",
);
const SharedProjectPage = lazyRouteComponent(
  () => import("@/features/share/SharedProjectPage"),
  "SharedProjectPage",
);
const ResetPasswordPage = lazyRouteComponent(
  () => import("@/features/auth/ResetPasswordPage"),
  "ResetPasswordPage",
);
const DraftingPage = lazyRouteComponent(
  () => import("@/features/drafting/DraftingPage"),
  "DraftingPage",
);
const DraftPage = lazyRouteComponent(() => import("@/features/drafting/DraftPage"), "DraftPage");
const BillingPage = lazyRouteComponent(() => import("@/features/orgs/BillingPage"), "BillingPage");
const MembersPage = lazyRouteComponent(() => import("@/features/orgs/MembersPage"), "MembersPage");
const OrgDashboardPage = lazyRouteComponent(
  () => import("@/features/orgs/OrgDashboardPage"),
  "OrgDashboardPage",
);
const OrgLessonsPage = lazyRouteComponent(
  () => import("@/features/orgs/OrgLessonsPage"),
  "OrgLessonsPage",
);
const PrivacyPage = lazyRouteComponent(() => import("@/features/orgs/PrivacyPage"), "PrivacyPage");
const DataApiPage = lazyRouteComponent(() => import("@/features/orgs/DataApiPage"), "DataApiPage");
const OrgSsoPage = lazyRouteComponent(() => import("@/features/orgs/OrgSsoPage"), "OrgSsoPage");
const TemplatesPage = lazyRouteComponent(
  () => import("@/features/orgs/TemplatesPage"),
  "TemplatesPage",
);
const ProjectPage = lazyRouteComponent(
  () => import("@/features/projects/ProjectPage"),
  "ProjectPage",
);
const ProjectsPage = lazyRouteComponent(
  () => import("@/features/projects/ProjectsPage"),
  "ProjectsPage",
);
const SecurityPage = lazyRouteComponent(
  () => import("@/features/site/SecurityPage"),
  "SecurityPage",
);
const FeaturesPage = lazyRouteComponent(
  () => import("@/features/site/FeaturesPage"),
  "FeaturesPage",
);
const HomePage = lazyRouteComponent(() => import("@/features/site/HomePage"), "HomePage");
const PricingPage = lazyRouteComponent(() => import("@/features/site/PricingPage"), "PricingPage");
const ServicesPage = lazyRouteComponent(
  () => import("@/features/site/ServicesPage"),
  "ServicesPage",
);
const ServiceRequestsPage = lazyRouteComponent(
  () => import("@/features/admin/ServiceRequestsPage"),
  "ServiceRequestsPage",
);
const SitePage = lazyRouteComponent(() => import("@/features/admin/SitePage"), "SitePage");
const MessagingPage = lazyRouteComponent(
  () => import("@/features/admin/MessagingPage"),
  "MessagingPage",
);

interface RouterContext {
  queryClient: QueryClient;
}

const rootRoute = createRootRouteWithContext<RouterContext>()({
  component: RootLayout,
  notFoundComponent: NotFoundPage,
});

const requireAuth = () => {
  if (!tokenStore.get()) throw redirect({ to: "/login" });
};

async function loadMe(queryClient: QueryClient) {
  // Hors ligne, le profil gardé sur l'appareil suffit : l'agent garde accès à sa saisie.
  const me = await loadProfile(queryClient).catch(() => null);
  if (!me) throw redirect({ to: "/login" });
  return me;
}

// Accueil du site public ; une personne connectée va directement à son espace.
const indexRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/",
  beforeLoad: async ({ context }) => {
    if (!tokenStore.get()) return;
    const me = await loadMe(context.queryClient);
    const first = me.organizations[0];
    if (first) throw redirect({ to: "/orgs/$orgId", params: { orgId: first.id } });
    // Équipe de la plateforme sans organisation : son espace est le back-office.
    if (me.is_platform_admin) throw redirect({ to: "/back-office" });
  },
  component: HomePage,
});

const featuresRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/fonctionnalites",
  component: FeaturesPage,
});

const securityRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/securite",
  component: SecurityPage,
});

const pricingRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/tarifs",
  component: PricingPage,
});

// Services de conseil de l'éditeur ; `service` préremplit la demande de devis.
const servicesRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/services",
  validateSearch: (search: Record<string, unknown>): { service?: Service } => ({
    service: isService(search.service) ? search.service : undefined,
  }),
  component: ServicesPage,
});

const caseStudiesRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/etudes-de-cas",
  component: CaseStudiesPage,
});

const audienceRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/pour-qui",
  component: AudiencePage,
});

const privacyPolicyRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/confidentialite",
  component: PrivacyPolicyPage,
});

const legalNoticeRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/mentions-legales",
  component: LegalNoticePage,
});

const termsRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/conditions-generales",
  component: TermsPage,
});

const licenceRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/licence",
  component: LicencePage,
});

const loginRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/login",
  // Retour de Google / Microsoft sans succès : motif court (unknown, mfa, unverified…).
  validateSearch: (search: Record<string, unknown>): { sso_error?: string } => ({
    sso_error: typeof search.sso_error === "string" ? search.sso_error : undefined,
  }),
  component: LoginPage,
});

const verifyEmailRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/verify-email",
  validateSearch: (search: Record<string, unknown>): { token?: string } => ({
    token: typeof search.token === "string" ? search.token : undefined,
  }),
  component: VerifyEmailPage,
});

const forgotPasswordRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/forgot-password",
  component: ForgotPasswordPage,
});

const resetPasswordRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/reset-password",
  validateSearch: (search: Record<string, unknown>): { token?: string } => ({
    token: typeof search.token === "string" ? search.token : undefined,
  }),
  component: ResetPasswordPage,
});

// Consultation d'un projet par un bailleur ou un partenaire, sans compte.
const sharedProjectRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/partage/$token",
  component: SharedProjectPage,
});

const registerRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/register",
  // Formule choisie sur la page Tarifs.
  validateSearch: (
    search: Record<string, unknown>,
  ): { type?: AccountType; plan?: string; cycle?: Cycle } => ({
    type: search.type === "individual" || search.type === "organization" ? search.type : undefined,
    plan: typeof search.plan === "string" ? search.plan : undefined,
    cycle: CYCLES.includes(search.cycle as Cycle) ? (search.cycle as Cycle) : undefined,
  }),
  component: RegisterPage,
});

// Back-office de la plateforme ; l'API répond 404 aux autres comptes.
const backOfficeRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/back-office",
  beforeLoad: async ({ context }) => {
    requireAuth();
    const me = await loadMe(context.queryClient);
    if (!me.is_platform_admin) throw redirect({ to: "/" });
  },
  component: BackOfficeLayout,
});

const backOfficeIndexRoute = createRoute({
  getParentRoute: () => backOfficeRoute,
  path: "/",
  component: OverviewPage,
});

const backOfficeSubscriptionsRoute = createRoute({
  getParentRoute: () => backOfficeRoute,
  path: "/abonnements",
  component: SubscriptionsPage,
});

const backOfficeClientRoute = createRoute({
  getParentRoute: () => backOfficeRoute,
  path: "/clients/$orgId",
  component: OrganizationPage,
});

const backOfficeAccountsRoute = createRoute({
  getParentRoute: () => backOfficeRoute,
  path: "/comptes",
  component: AccountsPage,
});

const backOfficeJournalRoute = createRoute({
  getParentRoute: () => backOfficeRoute,
  path: "/journal",
  component: JournalPage,
});

const backOfficePaymentsRoute = createRoute({
  getParentRoute: () => backOfficeRoute,
  path: "/paiements",
  component: PaymentsPage,
});

const backOfficeInvoicingRoute = createRoute({
  getParentRoute: () => backOfficeRoute,
  path: "/factures",
  component: InvoicingPage,
});

const backOfficeRequestsRoute = createRoute({
  getParentRoute: () => backOfficeRoute,
  path: "/demandes",
  component: ServiceRequestsPage,
});

const backOfficeSiteRoute = createRoute({
  getParentRoute: () => backOfficeRoute,
  path: "/site",
  component: SitePage,
});

const backOfficeMessagingRoute = createRoute({
  getParentRoute: () => backOfficeRoute,
  path: "/messagerie",
  component: MessagingPage,
});

const backOfficeAccountRoute = createRoute({
  getParentRoute: () => backOfficeRoute,
  path: "/compte",
  component: AccountPage,
});

// Ancienne adresse du back-office.
const adminRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/admin",
  beforeLoad: () => {
    throw redirect({ to: "/back-office" });
  },
});

const orgRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/orgs/$orgId",
  beforeLoad: async ({ context }) => {
    requireAuth();
    await loadMe(context.queryClient);
  },
  component: OrgLayout,
});

const orgIndexRoute = createRoute({
  getParentRoute: () => orgRoute,
  path: "/",
  // L'agent de terrain commence par ses saisies, les autres par « Ma journée » dès que l'espace a
  // un projet (un espace neuf s'ouvre sur la liste pour créer le premier). La liste des projets
  // reste à un clic (?projets).
  beforeLoad: async ({ context, params, search }) => {
    if ((search as { projets?: boolean }).projets) return;
    const me = await loadMe(context.queryClient);
    const role = me.organizations.find((o) => o.id === params.orgId)?.role;
    if (homePage(role) === "fieldHome")
      throw redirect({ to: "/orgs/$orgId/saisies", params: { orgId: params.orgId } });
    const projects = await context.queryClient
      .ensureQueryData(projectsQuery(params.orgId))
      .catch(() => []);
    if (projects.length > 0)
      throw redirect({ to: "/orgs/$orgId/ma-journee", params: { orgId: params.orgId } });
  },
  validateSearch: (search: Record<string, unknown>): { projets?: boolean } => ({
    projets: search.projets === true ? true : undefined,
  }),
  component: ProjectsPage,
});

const myDayRoute = createRoute({
  getParentRoute: () => orgRoute,
  path: "/ma-journee",
  component: MyDayPage,
});

const settingsRoute = createRoute({
  getParentRoute: () => orgRoute,
  path: "/reglages",
  component: () => (
    <RoleGate page="settings">
      <OrgSettingsPage />
    </RoleGate>
  ),
});

const mailRoute = createRoute({
  getParentRoute: () => orgRoute,
  path: "/messagerie",
  component: () => (
    <RoleGate page="mail">
      <MailSettingsPage />
    </RoleGate>
  ),
});

const orgProfileRoute = createRoute({
  getParentRoute: () => orgRoute,
  path: "/organisation",
  component: OrgProfilePage,
});

const personRoute = createRoute({
  getParentRoute: () => orgRoute,
  path: "/people/$userId",
  component: PersonProfilePage,
});

const timesheetRoute = createRoute({
  getParentRoute: () => orgRoute,
  path: "/timesheet",
  component: TimesheetPage,
});

const chatRoute = createRoute({
  getParentRoute: () => orgRoute,
  path: "/discussion",
  component: () => (
    <FeatureGate feature="team">
      <ChatPage />
    </FeatureGate>
  ),
});

const commitmentsRoute = createRoute({
  getParentRoute: () => orgRoute,
  path: "/engagements",
  component: CommitmentsPage,
});

const fieldHomeRoute = createRoute({
  getParentRoute: () => orgRoute,
  path: "/saisies",
  component: () => (
    <RoleGate page="fieldHome">
      <FieldHomePage />
    </RoleGate>
  ),
});

const orgDashboardRoute = createRoute({
  getParentRoute: () => orgRoute,
  path: "/dashboard",
  component: () => (
    <RoleGate page="dashboard">
      <OrgDashboardPage />
    </RoleGate>
  ),
});

const auditRoute = createRoute({
  getParentRoute: () => orgRoute,
  path: "/audit",
  component: () => (
    <RoleGate page="audit">
      <FeatureGate feature="team">
        <AuditPage />
      </FeatureGate>
    </RoleGate>
  ),
});

const membersRoute = createRoute({
  getParentRoute: () => orgRoute,
  path: "/members",
  component: () => (
    <RoleGate page="members">
      <FeatureGate feature="team">
        <MembersPage />
      </FeatureGate>
    </RoleGate>
  ),
});

const lessonsRoute = createRoute({
  getParentRoute: () => orgRoute,
  path: "/lessons",
  component: () => (
    <RoleGate page="lessons">
      <FeatureGate feature="org_lessons">
        <OrgLessonsPage />
      </FeatureGate>
    </RoleGate>
  ),
});

const templatesRoute = createRoute({
  getParentRoute: () => orgRoute,
  path: "/templates",
  component: () => (
    <RoleGate page="templates">
      <FeatureGate feature="templates">
        <TemplatesPage />
      </FeatureGate>
    </RoleGate>
  ),
});

const privacyRoute = createRoute({
  getParentRoute: () => orgRoute,
  path: "/privacy",
  component: () => (
    <RoleGate page="privacy">
      <PrivacyPage />
    </RoleGate>
  ),
});

const dataApiRoute = createRoute({
  getParentRoute: () => orgRoute,
  path: "/acces-api",
  component: () => (
    <RoleGate page="dataApi">
      <FeatureGate feature="data_api">
        <DataApiPage />
      </FeatureGate>
    </RoleGate>
  ),
});

const ssoRoute = createRoute({
  getParentRoute: () => orgRoute,
  path: "/connexion-unique",
  component: () => (
    <RoleGate page="sso">
      <FeatureGate feature="sso">
        <OrgSsoPage />
      </FeatureGate>
    </RoleGate>
  ),
});

const notificationsRoute = createRoute({
  getParentRoute: () => orgRoute,
  path: "/notifications",
  component: NotificationsPage,
});

const accountRoute = createRoute({
  getParentRoute: () => orgRoute,
  path: "/account",
  component: AccountPage,
});

const billingRoute = createRoute({
  getParentRoute: () => orgRoute,
  path: "/billing",
  component: () => (
    <RoleGate page="billing">
      <BillingPage />
    </RoleGate>
  ),
});

// Module Rédaction de projets (option) : la page elle-même gère l'absence de l'option (402),
// car une organisation qui l'a retirée garde ses brouillons en lecture seule.
const draftingRoute = createRoute({
  getParentRoute: () => orgRoute,
  path: "/drafting",
  component: () => (
    <RoleGate page="drafting">
      <DraftingPage />
    </RoleGate>
  ),
});

const draftRoute = createRoute({
  getParentRoute: () => orgRoute,
  path: "/drafting/$draftId",
  component: DraftPage,
});

const projectRoute = createRoute({
  getParentRoute: () => orgRoute,
  path: "/projects/$projectId",
  validateSearch: (
    search: Record<string, unknown>,
  ): {
    tab: ProjectTab;
    tor?: string;
    /** Tâche dont la fiche (détails et commentaires) est ouverte dans l'onglet Tâches. */
    task?: string;
    execution?: string;
    /** Nouvelle exécution de cette activité (bouton « Saisir une exécution » d'une fiche). */
    activity?: string;
    periodic?: string;
    form?: string;
    setup?: boolean;
  } => ({
    tab: PROJECT_TABS.includes(search.tab as ProjectTab) ? (search.tab as ProjectTab) : "dashboard",
    tor: typeof search.tor === "string" ? search.tor : undefined,
    task: typeof search.task === "string" ? search.task : undefined,
    execution: typeof search.execution === "string" ? search.execution : undefined,
    activity: typeof search.activity === "string" ? search.activity : undefined,
    periodic: typeof search.periodic === "string" ? search.periodic : undefined,
    form: typeof search.form === "string" ? search.form : undefined,
    // Projet tout juste créé avec ses documents : l'extraction démarre d'elle-même.
    setup: search.setup === true ? true : undefined,
  }),
  component: ProjectPage,
});

const routeTree = rootRoute.addChildren([
  indexRoute,
  featuresRoute,
  pricingRoute,
  securityRoute,
  audienceRoute,
  caseStudiesRoute,
  servicesRoute,
  privacyPolicyRoute,
  legalNoticeRoute,
  termsRoute,
  licenceRoute,
  loginRoute,
  forgotPasswordRoute,
  resetPasswordRoute,
  sharedProjectRoute,
  registerRoute,
  verifyEmailRoute,
  adminRoute,
  backOfficeRoute.addChildren([
    backOfficeIndexRoute,
    backOfficeSubscriptionsRoute,
    backOfficePaymentsRoute,
    backOfficeClientRoute,
    backOfficeAccountsRoute,
    backOfficeJournalRoute,
    backOfficeInvoicingRoute,
    backOfficeRequestsRoute,
    backOfficeSiteRoute,
    backOfficeMessagingRoute,
    backOfficeAccountRoute,
  ]),
  orgRoute.addChildren([
    orgIndexRoute,
    myDayRoute,
    chatRoute,
    commitmentsRoute,
    timesheetRoute,
    orgProfileRoute,
    mailRoute,
    settingsRoute,
    personRoute,
    fieldHomeRoute,
    orgDashboardRoute,
    auditRoute,
    lessonsRoute,
    templatesRoute,
    membersRoute,
    billingRoute,
    accountRoute,
    notificationsRoute,
    privacyRoute,
    dataApiRoute,
    ssoRoute,
    draftingRoute,
    draftRoute,
    projectRoute,
  ]),
]);

export function createAppRouter(queryClient: QueryClient, history?: RouterHistory) {
  return createRouter({
    routeTree,
    history,
    context: { queryClient },
    defaultPreload: "intent",
    defaultErrorComponent: AppError,
  });
}

declare module "@tanstack/react-router" {
  interface Register {
    router: ReturnType<typeof createAppRouter>;
  }
}
