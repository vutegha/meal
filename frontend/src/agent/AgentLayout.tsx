import { useQuery } from "@tanstack/react-query";
import { Link, Outlet, useParams, useRouterState } from "@tanstack/react-router";
import { useEffect } from "react";
import { useTranslation } from "react-i18next";

import { Icon, type IconName } from "@/components/icons";
import { Logo } from "@/components/Logo";
import { NotificationBell } from "@/features/notifications/NotificationBell";
import { useCurrentOrg } from "@/features/orgs/useCurrentOrg";
import { hasFeature } from "@/lib/billing";
import { useOutbox } from "@/lib/outbox";
import { chatUnreadQuery } from "@/lib/queries";
import { useOnline } from "@/lib/useOnline";
import { useOutboxSync } from "@/lib/useOutboxSync";
import { cn } from "@/lib/utils";

import { PushInvite } from "./PushCard";

/** Les cinq écrans de l'application, toujours à portée de pouce. */
const SCREENS: { key: string; to: string; icon: IconName; match: RegExp }[] = [
  { key: "today", to: "/orgs/$orgId/ma-journee", icon: "sun", match: /\/ma-journee/ },
  {
    key: "capture",
    to: "/orgs/$orgId/saisies",
    icon: "clipboard",
    match: /\/(saisies|projects|preparer)/,
  },
  { key: "outbox", to: "/orgs/$orgId/envois", icon: "upload", match: /\/envois/ },
  { key: "chat", to: "/orgs/$orgId/discussion", icon: "comment", match: /\/discussion/ },
  { key: "me", to: "/orgs/$orgId/moi", icon: "user", match: /\/(moi|account|people)/ },
];

function Count({ value, label, alert }: { value: number; label: string; alert: boolean }) {
  if (value === 0) return null;
  return (
    <span
      className={cn(
        "absolute -top-0.5 right-1 min-w-[1.1rem] rounded-full px-1 text-center text-[10px] leading-[1.1rem] font-semibold text-white",
        alert ? "bg-red-600" : "bg-mango-600",
      )}
    >
      <span aria-hidden="true">{value > 99 ? "99+" : value}</span>
      <span className="sr-only">{label}</span>
    </span>
  );
}

export function AgentLayout() {
  const { t } = useTranslation();
  const { orgId } = useParams({ from: "/orgs/$orgId" });
  const { org } = useCurrentOrg();
  const online = useOnline();
  const path = useRouterState({ select: (state) => state.location.pathname });
  const items = useOutbox() ?? [];
  useOutboxSync();
  const blocked = !org || org.suspended || org.access_suspended;
  const withChat = !!org && hasFeature(org, "team");
  const chat = useQuery({
    ...chatUnreadQuery(orgId),
    enabled: online && !blocked && withChat,
  });
  // Un nouvel écran s'ouvre en haut de page.
  useEffect(() => {
    window.scrollTo(0, 0);
  }, [path]);

  const counts: Record<string, { value: number; label: string; alert: boolean }> = {
    outbox: {
      value: items.length,
      label: t("agent.outbox.pending", { count: items.length }),
      alert: items.some((i) => i.error),
    },
    chat: {
      value: chat.data?.unread ?? 0,
      label: t("chat.unread", { count: chat.data?.unread ?? 0 }),
      alert: true,
    },
  };

  return (
    <div className="min-h-screen">
      <header className="agent-top sticky top-0 z-30 border-b border-slate-200/80 bg-white/95 backdrop-blur">
        <div className="mx-auto flex h-12 max-w-2xl items-center gap-2 px-4">
          <Logo className="text-base" />
          {!online && (
            <span
              role="status"
              className="inline-flex items-center gap-1 rounded-full bg-mango-50 px-2 py-0.5 text-xs font-medium text-mango-700 ring-1 ring-mango-100"
            >
              <Icon name="wifiOff" className="size-3.5" />
              {t("offline.badge")}
            </span>
          )}
          {!blocked && <NotificationBell orgId={orgId} className="ml-auto" />}
        </div>
      </header>
      <main className="agent-main mx-auto max-w-2xl space-y-5 px-4 pt-5">
        {blocked ? (
          <div role="alert" className="rounded-xl border border-red-200 bg-red-50 p-5 text-red-900">
            <h1 className="text-lg font-semibold">
              {t(org?.suspended ? "orgs.suspendedTitle" : "team.memberSuspendedTitle")}
            </h1>
            <p className="mt-1 text-sm">
              {t(org?.suspended ? "orgs.suspendedText" : "team.memberSuspendedText")}
            </p>
          </div>
        ) : (
          <>
            <PushInvite />
            <Outlet />
          </>
        )}
      </main>
      <nav
        aria-label={t("nav.bottom")}
        className="agent-bottom fixed inset-x-0 bottom-0 z-30 border-t border-slate-200/80 bg-white/95 backdrop-blur"
      >
        <div className="mx-auto flex max-w-2xl">
          {SCREENS.filter((s) => s.key !== "chat" || withChat).map((screen) => {
            const current = screen.match.test(path);
            const count = counts[screen.key];
            return (
              <Link
                key={screen.key}
                to={screen.to}
                params={{ orgId }}
                aria-current={current ? "page" : undefined}
                className={cn(
                  "flex min-h-14 flex-1 flex-col items-center justify-center gap-0.5 px-1 py-1.5 text-[11px] font-medium",
                  current ? "text-brand-800" : "text-slate-500",
                )}
              >
                <span
                  className={cn(
                    "relative inline-flex h-7 w-12 items-center justify-center rounded-full",
                    current && "bg-brand-50 text-brand-700",
                  )}
                >
                  <Icon name={screen.icon} className="size-5" />
                  {count && <Count {...count} />}
                </span>
                {t(`agent.nav.${screen.key}`)}
              </Link>
            );
          })}
        </div>
      </nav>
    </div>
  );
}
