import { useTranslation } from "react-i18next";

import type { AdminAuditEntry } from "@/lib/billing";

/** Libellé lisible d'un geste du journal ; à défaut, son code. */
function useActionLabel() {
  const { t } = useTranslation();
  return (action: string) =>
    t(`backoffice.actions.${action.replace(/\./g, "_")}`, { defaultValue: action });
}

/** Détail court d'une entrée : motif, note, adresse ou montant, sans tout le JSON. */
function detail(entry: AdminAuditEntry): string {
  const data = entry.data as Record<string, unknown>;
  const parts = ["reason", "note", "email", "name", "to", "amount", "receipt_number"]
    .map((key) => data[key])
    .filter(
      (value): value is string | number => typeof value === "string" || typeof value === "number",
    )
    .map(String);
  return parts.join(" · ");
}

/** Entrées du journal de la plateforme, les plus récentes d'abord. */
export function JournalList({
  items,
  showOrganization = true,
}: {
  items: AdminAuditEntry[];
  showOrganization?: boolean;
}) {
  const { t, i18n } = useTranslation();
  const label = useActionLabel();
  if (items.length === 0) {
    return <p className="px-4 py-4 text-sm text-slate-500">{t("backoffice.journal.empty")}</p>;
  }
  return (
    <ul className="divide-y divide-slate-100">
      {items.map((entry) => (
        <li
          key={entry.id}
          className="flex flex-wrap items-baseline gap-x-3 gap-y-0.5 px-4 py-2.5 text-sm"
        >
          <time
            dateTime={entry.created_at}
            className="w-36 shrink-0 text-xs text-slate-500 tabular-nums"
          >
            {new Date(entry.created_at).toLocaleString(i18n.language, {
              dateStyle: "short",
              timeStyle: "short",
            })}
          </time>
          <span className="min-w-0 flex-1">
            <span className="font-medium text-slate-900">{label(entry.action)}</span>
            {showOrganization && entry.organization_name && (
              <span className="text-slate-600"> · {entry.organization_name}</span>
            )}
            {detail(entry) && (
              <span className="block text-xs break-words text-slate-500">{detail(entry)}</span>
            )}
          </span>
          <span className="text-xs text-slate-500">
            {entry.actor_email ?? t("backoffice.journal.script")}
          </span>
        </li>
      ))}
    </ul>
  );
}
