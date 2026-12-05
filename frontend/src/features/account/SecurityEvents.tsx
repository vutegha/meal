import { useTranslation } from "react-i18next";

import type { AccountEvent } from "@/lib/api";

const WARNING = new Set(["login_failed", "mfa_failed", "password_reset", "mfa_disabled"]);

/** Journal de sécurité d'un compte : connexions, essais refusés, mot de passe, 2FA. */
export function SecurityEvents({ events }: { events: AccountEvent[] }) {
  const { t, i18n } = useTranslation();
  if (!events.length) return <p className="text-sm text-slate-500">{t("security.empty")}</p>;
  const date = (value: string) =>
    new Date(value).toLocaleString(i18n.language, { dateStyle: "medium", timeStyle: "short" });
  return (
    <ul className="divide-y divide-slate-100">
      {events.map((e) => (
        <li key={e.id} className="py-2 text-sm">
          <p className={WARNING.has(e.action) ? "font-medium text-red-700" : "font-medium"}>
            {t(`security.actions.${e.action}`, { defaultValue: e.action })}
            {typeof e.data.method === "string" && (
              <span className="ml-2 text-xs font-normal text-slate-500">{e.data.method}</span>
            )}
          </p>
          <p className="truncate text-xs text-slate-500">
            {[date(e.created_at), e.ip, e.user_agent].filter(Boolean).join(" · ")}
          </p>
        </li>
      ))}
    </ul>
  );
}
