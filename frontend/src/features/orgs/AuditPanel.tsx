import { useMutation, useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { Button, Card, ErrorText } from "@/components/ui";
import { download } from "@/lib/api";
import { AUDIT_PAGE, auditQuery } from "@/lib/queries";

function detail(data: Record<string, unknown>): string | undefined {
  const value = ["email", "code", "title", "label", "name", "indicator", "filename", "format"]
    .map((key) => data[key])
    .find((v) => typeof v === "string" && v);
  return value as string | undefined;
}

/** Familles d'actions proposées au filtre (préfixe de l'action). */
const FAMILIES = [
  "auth.",
  "member.",
  "export.",
  "personal_data.",
  "feedback.",
  "project.",
  "tor.",
  "report.",
  "ai.",
] as const;

export function AuditPanel({ orgId }: { orgId: string }) {
  const { t, i18n } = useTranslation();
  const [action, setAction] = useState("");
  const [page, setPage] = useState(0);
  const audit = useQuery(auditQuery(orgId, action, page));
  const format = new Intl.DateTimeFormat(i18n.language, {
    dateStyle: "short",
    timeStyle: "short",
  });
  const exportCsv = useMutation({
    mutationFn: () =>
      download(
        `/orgs/${orgId}/audit.csv${action ? `?action=${encodeURIComponent(action)}` : ""}`,
        "journal.csv",
      ),
  });
  const entries = audit.data ?? [];

  return (
    <Card title={t("orgs.audit")}>
      <div className="mb-4 flex flex-wrap items-center gap-2">
        <select
          aria-label={t("orgs.auditFilter")}
          className="rounded-md border border-slate-300 px-2 py-1.5 text-sm"
          value={action}
          onChange={(e) => {
            setAction(e.target.value);
            setPage(0);
          }}
        >
          <option value="">{t("orgs.auditAll")}</option>
          {FAMILIES.map((family) => (
            <option key={family} value={family}>
              {t(`orgs.auditFamily.${family.slice(0, -1)}`)}
            </option>
          ))}
        </select>
        <Button
          variant="ghost"
          className="ml-auto"
          disabled={exportCsv.isPending}
          onClick={() => exportCsv.mutate()}
        >
          {t("backoffice.exportCsv")}
        </Button>
      </div>
      <ErrorText error={audit.error ?? exportCsv.error} />
      {audit.isPending ? (
        <p className="text-sm text-slate-500">{t("common.loading")}</p>
      ) : entries.length ? (
        <ul className="divide-y divide-slate-100 text-sm">
          {entries.map((entry) => (
            <li key={entry.id} className="flex flex-wrap gap-x-3 gap-y-0.5 py-2">
              <time className="w-32 shrink-0 text-slate-500" dateTime={entry.created_at}>
                {format.format(new Date(entry.created_at))}
              </time>
              <span className="font-medium">
                {t(`audit.${entry.action}`, { defaultValue: entry.action })}
              </span>
              {detail(entry.data) && <span className="text-slate-500">{detail(entry.data)}</span>}
              <span className="w-full text-xs text-slate-500 sm:ml-auto sm:w-auto">
                {entry.actor_name
                  ? t("orgs.auditBy", { name: entry.actor_name })
                  : t("orgs.auditSystem")}
              </span>
            </li>
          ))}
        </ul>
      ) : (
        !audit.error && <p className="text-sm text-slate-500">{t("orgs.noAudit")}</p>
      )}
      {(page > 0 || entries.length === AUDIT_PAGE) && (
        <div className="mt-4 flex items-center justify-between text-sm">
          <Button variant="ghost" disabled={page === 0} onClick={() => setPage(page - 1)}>
            {t("backoffice.pager.previous")}
          </Button>
          <span className="text-slate-500">{t("orgs.auditPage", { page: page + 1 })}</span>
          <Button
            variant="ghost"
            disabled={entries.length < AUDIT_PAGE}
            onClick={() => setPage(page + 1)}
          >
            {t("backoffice.pager.next")}
          </Button>
        </div>
      )}
    </Card>
  );
}
