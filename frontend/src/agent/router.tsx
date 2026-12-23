import type { QueryClient } from "@tanstack/react-query";
import {
  createRootRouteWithContext,
  createRoute,
  createRouter,
  lazyRouteComponent,
  redirect,
  type RouterHistory,
} from "@tanstack/react-router";

import { AppError } from "@/components/AppError";
import { RootLayout } from "@/components/RootLayout";
import { ForgotPasswordPage } from "@/features/auth/ForgotPasswordPage";
import { LoginPage } from "@/features/auth/LoginPage";
import { ChatPage } from "@/features/orgs/ChatPage";
import { MyDayPage } from "@/features/orgs/MyDayPage";
import { PROJECT_TABS, type ProjectTab } from "@/features/projects/tabs";
import { loadProfile } from "@/lib/session";
import { tokenStore } from "@/lib/tokens";

import { AgentLayout } from "./AgentLayout";
import { AgentProjectPage } from "./AgentProjectPage";
import { CapturePage } from "./CapturePage";
import { MePage } from "./MePage";
import { OutboxPage } from "./OutboxPage";
import { PreparePage } from "./PreparePage";
import { WebOnly } from "./WebOnly";

/**
 * Écrans de l'application mobile. Les adresses sont celles du site (src/router.tsx) : les
 * composants partagés gardent leurs liens et leurs paramètres. Une adresse du site absente
 * d'ici affiche « À faire sur le site web ».
 */
const AccountPage = lazyRouteComponent(
  () => import("@/features/account/AccountPage"),
  "AccountPage",
);
const NotificationsPage = lazyRouteComponent(
  () => import("@/features/notifications/NotificationsPage"),
  "NotificationsPage",
);
const PersonProfilePage = lazyRouteComponent(
  () => import("@/features/profiles/PersonProfilePage"),
  "PersonProfilePage",
);

const rootRoute = createRootRouteWithContext<{ queryClient: QueryClient }>()({
  component: RootLayout,
  notFoundComponent: WebOnly,
});

async function requireMe(queryClient: QueryClient) {
  if (!tokenStore.get()) throw redirect({ to: "/login" });
  // Sans réseau, le profil gardé sur le téléphone suffit.
  const me = await loadProfile(queryClient).catch(() => null);
  if (!me) throw redirect({ to: "/login" });
  return me;
}

const indexRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/",
  beforeLoad: async ({ context }) => {
    const me = await requireMe(context.queryClient);
    const first = me.organizations[0];
    if (first) throw redirect({ to: "/orgs/$orgId/ma-journee", params: { orgId: first.id } });
  },
  component: WebOnly,
});

const loginRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/login",
  validateSearch: (search: Record<string, unknown>): { sso_error?: string } => ({
    sso_error: typeof search.sso_error === "string" ? search.sso_error : undefined,
  }),
  component: LoginPage,
});

const forgotPasswordRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/forgot-password",
  component: ForgotPasswordPage,
});

const orgRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/orgs/$orgId",
  beforeLoad: async ({ context }) => {
    await requireMe(context.queryClient);
  },
  component: AgentLayout,
  notFoundComponent: WebOnly,
});

const orgIndexRoute = createRoute({
  getParentRoute: () => orgRoute,
  path: "/",
  beforeLoad: ({ params }) => {
    throw redirect({ to: "/orgs/$orgId/ma-journee", params });
  },
});

const screens = {
  "/ma-journee": MyDayPage,
  "/saisies": CapturePage,
  "/preparer": PreparePage,
  "/envois": OutboxPage,
  "/discussion": ChatPage,
  "/moi": MePage,
  "/account": AccountPage,
  "/notifications": NotificationsPage,
  "/people/$userId": PersonProfilePage,
};

const projectRoute = createRoute({
  getParentRoute: () => orgRoute,
  path: "/projects/$projectId",
  validateSearch: (search: Record<string, unknown>) => {
    const text = (key: string) =>
      typeof search[key] === "string" ? (search[key] as string) : undefined;
    return {
      tab: PROJECT_TABS.includes(search.tab as ProjectTab)
        ? (search.tab as ProjectTab)
        : ("execution" as const),
      task: text("task"),
      execution: text("execution"),
      activity: text("activity"),
      form: text("form"),
    };
  },
  component: AgentProjectPage,
});

const routeTree = rootRoute.addChildren([
  indexRoute,
  loginRoute,
  forgotPasswordRoute,
  orgRoute.addChildren([
    orgIndexRoute,
    ...Object.entries(screens).map(([path, component]) =>
      createRoute({ getParentRoute: () => orgRoute, path, component }),
    ),
    projectRoute,
  ]),
]);

export function createAgentRouter(queryClient: QueryClient, history?: RouterHistory) {
  return createRouter({
    routeTree,
    history,
    context: { queryClient },
    defaultErrorComponent: AppError,
  });
}
