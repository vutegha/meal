import { Link } from "@tanstack/react-router";
import { useTranslation } from "react-i18next";

import { Icon } from "@/components/icons";
import type { PendingDocuments } from "@/lib/api";
import { documentNames } from "@/lib/documentNames";
import { formatDate } from "@/lib/format";

/** Activités réalisées dont un document manque : la tâche reste jusqu'à la remise et la
 * validation, elle ne se coche pas à la main. */
export function DocumentTasks({
  orgId,
  projectId,
  items,
}: {
  orgId: string;
  projectId: string;
  items: PendingDocuments[];
}) {
  const { t, i18n } = useTranslation();
  if (!items.length) return null;
  return (
    <ul className="divide-y divide-slate-100 border-b border-slate-100">
      {items.map((item) => (
        <li
          key={item.execution_id ?? item.activity_id}
          className="flex flex-wrap items-start gap-3 py-3"
        >
          <span className="mt-0.5 text-amber-600">
            <Icon name="clipboard" className="size-4" />
          </span>
          <div className="min-w-0 flex-1 basis-56">
            <p className="text-sm text-slate-900">
              {item.missing.length
                ? t("expectedDocs.taskMissing", {
                    label: item.label,
                    documents: documentNames(t, item.missing, i18n.language),
                  })
                : t("expectedDocs.taskValidate", { label: item.label })}
            </p>
            <p className="mt-1 flex flex-wrap gap-x-3 text-xs text-slate-500">
              <span>
                {item.responsible_name
                  ? t("tasks.assignedTo", { name: item.responsible_name })
                  : t("tasks.unassigned")}
              </span>
              {item.done_on && (
                <span>
                  {t("expectedDocs.doneOn", { date: formatDate(item.done_on, i18n.language) })}
                </span>
              )}
            </p>
          </div>
          <Link
            to="/orgs/$orgId/projects/$projectId"
            params={{ orgId, projectId }}
            search={
              item.execution_id
                ? { tab: "execution", execution: item.execution_id }
                : { tab: "execution", activity: item.activity_id }
            }
            className="inline-flex h-8 items-center gap-1 rounded-lg border border-slate-200 bg-white px-2.5 text-xs font-medium text-slate-700 shadow-sm hover:border-slate-300 hover:bg-slate-50"
          >
            {t("myDay.open")}
            <Icon name="chevronRight" className="size-3.5" />
          </Link>
        </li>
      ))}
    </ul>
  );
}
