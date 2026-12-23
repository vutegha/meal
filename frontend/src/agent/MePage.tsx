import { Capacitor } from "@capacitor/core";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate } from "@tanstack/react-router";
import { useTranslation } from "react-i18next";

import { Icon, type IconName } from "@/components/icons";
import { LanguageSwitcher } from "@/components/LanguageSwitcher";
import { Button, Card } from "@/components/ui";
import { useCurrentOrg } from "@/features/orgs/useCurrentOrg";
import { countPending } from "@/lib/outbox";
import { initials } from "@/lib/schedule";
import { endSession } from "@/lib/session";

import { deviceIsSecure } from "./lock";
import { PushCard } from "./PushCard";

/** « Moi » : la personne, son organisation, sa langue et sa session. */
export function MePage() {
  const { t } = useTranslation();
  const { orgId, org, me } = useCurrentOrg();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const others = me.organizations.filter((o) => o.id !== orgId);

  const secure = useQuery({ queryKey: ["device-lock"], queryFn: deviceIsSecure }).data;

  const logout = async () => {
    // La file d'envoi est effacée avec la session : prévenir s'il reste des saisies.
    const pending = await countPending();
    if (pending > 0 && !window.confirm(t("auth.logoutPending", { count: pending }))) return;
    await endSession(queryClient);
    await navigate({ to: "/login" });
  };

  const line = (to: string, icon: IconName, label: string) => (
    <li>
      <Link to={to} params={{ orgId }} className="flex min-h-12 items-center gap-3 text-sm">
        <Icon name={icon} className="size-5 text-slate-400" />
        <span className="flex-1 font-medium text-slate-800">{label}</span>
        <Icon name="chevronRight" className="size-4 text-slate-400" />
      </Link>
    </li>
  );

  return (
    <>
      <div className="flex items-center gap-4">
        <span
          aria-hidden="true"
          className="inline-flex size-14 shrink-0 items-center justify-center rounded-full bg-brand-700 text-lg font-semibold text-white"
        >
          {initials(me.full_name)}
        </span>
        <div className="min-w-0">
          <h1 className="truncate text-xl font-bold text-slate-900">{me.full_name}</h1>
          <p className="truncate text-sm text-slate-600">
            {org?.role ? t(`roles.${org.role}`) : ""} · {org?.name}
          </p>
        </div>
      </div>
      <Card>
        <ul className="-my-2 divide-y divide-slate-100">
          {line("/orgs/$orgId/notifications", "inbox", t("notifications.bell"))}
          {line("/orgs/$orgId/account", "shield", t("agent.me.account"))}
        </ul>
      </Card>
      {others.length > 0 && (
        <Card title={t("orgs.switch")}>
          <ul className="-my-2 divide-y divide-slate-100">
            {others.map((o) => (
              <li key={o.id}>
                <Link
                  to="/orgs/$orgId"
                  params={{ orgId: o.id }}
                  className="flex min-h-12 items-center gap-3 text-sm"
                >
                  <Icon name="building" className="size-5 text-slate-400" />
                  <span className="flex-1 font-medium text-slate-800">{o.name}</span>
                </Link>
              </li>
            ))}
          </ul>
        </Card>
      )}
      <PushCard />
      {Capacitor.isNativePlatform() && secure !== undefined && (
        <Card title={t("agent.lock.card")}>
          <p className={secure ? "text-sm text-slate-600" : "text-sm text-mango-700"}>
            {t(secure ? "agent.lock.on" : "agent.lock.advice")}
          </p>
        </Card>
      )}
      <Card title={t("language.title")}>
        <LanguageSwitcher />
      </Card>
      <Button variant="outline" className="w-full" onClick={() => void logout()}>
        <Icon name="logout" />
        {t("common.logout")}
      </Button>
      <p className="text-center text-xs text-slate-500">
        {t("agent.me.version", { version: __APP_VERSION__ })}
      </p>
    </>
  );
}
