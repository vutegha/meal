import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { useTranslation } from "react-i18next";

import { notificationCountQuery } from "@/lib/queries";
import { useOnline } from "@/lib/useOnline";
import { cn } from "@/lib/utils";

/** Cloche : lien vers la page « À faire », avec le nombre de rappels non lus. */
export function NotificationBell({ orgId, className }: { orgId: string; className?: string }) {
  const { t } = useTranslation();
  const online = useOnline();
  const { data } = useQuery({ ...notificationCountQuery(orgId), enabled: online });
  const unread = data?.unread ?? 0;
  const label =
    unread > 0 ? t("notifications.bellUnread", { count: unread }) : t("notifications.bell");
  return (
    <Link
      to="/orgs/$orgId/notifications"
      params={{ orgId }}
      aria-label={label}
      title={label}
      className={cn(
        "relative inline-flex h-9 w-9 items-center justify-center rounded-md text-slate-700 hover:bg-slate-100",
        className,
      )}
    >
      <svg
        aria-hidden="true"
        viewBox="0 0 24 24"
        className="h-5 w-5"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.8"
        strokeLinecap="round"
        strokeLinejoin="round"
      >
        <path d="M6 8a6 6 0 1 1 12 0c0 7 3 9 3 9H3s3-2 3-9" />
        <path d="M10.3 21a1.94 1.94 0 0 0 3.4 0" />
      </svg>
      {unread > 0 && (
        <span className="absolute -top-0.5 -right-0.5 min-w-[1.1rem] rounded-full bg-red-600 px-1 text-center text-[10px] leading-[1.1rem] font-semibold text-white">
          {unread > 99 ? "99+" : unread}
        </span>
      )}
    </Link>
  );
}
