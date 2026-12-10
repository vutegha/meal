import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";
import { useTranslation } from "react-i18next";

import { Button, ErrorText, Field, Select } from "@/components/ui";
import { type ShareLink, shareLinksApi } from "@/lib/api";
import { formatDate } from "@/lib/format";

/** Adresse publique de la page de consultation d'un lien. */
const shareUrl = (token: string) => `${window.location.origin}/partage/${token}`;

/**
 * Liens de consultation du projet pour un bailleur ou un partenaire : lecture seule de l'ITT,
 * des rapports approuvés et, si coché, du budget, sans compte. Le lien n'est montré qu'une
 * fois, expire et se retire ; chaque consultation est inscrite au journal.
 */
export function ShareLinksCard({ orgId, projectId }: { orgId: string; projectId: string }) {
  const { t, i18n } = useTranslation();
  const queryClient = useQueryClient();
  const key = ["orgs", orgId, "projects", projectId, "share-links"];
  const links = useQuery({ queryKey: key, queryFn: () => shareLinksApi.list(orgId, projectId) });
  const [label, setLabel] = useState("");
  const [days, setDays] = useState(90);
  const [showBudget, setShowBudget] = useState(false);
  const [showReports, setShowReports] = useState(true);
  const [fresh, setFresh] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);
  const refresh = () => queryClient.invalidateQueries({ queryKey: key });
  const create = useMutation({
    mutationFn: () =>
      shareLinksApi.create(orgId, projectId, {
        label: label.trim(),
        days,
        show_budget: showBudget,
        show_reports: showReports,
      }),
    onSuccess: (created) => {
      setFresh(shareUrl(created.token));
      setCopied(false);
      setLabel("");
      void refresh();
    },
  });
  const revoke = useMutation({
    mutationFn: (id: string) => shareLinksApi.revoke(orgId, projectId, id),
    onSuccess: refresh,
  });
  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (label.trim()) create.mutate();
  };
  const copy = async () => {
    if (!fresh) return;
    await navigator.clipboard?.writeText(fresh).catch(() => undefined);
    setCopied(true);
  };
  const state = (link: ShareLink) =>
    link.revoked_at
      ? t("share.revoked")
      : new Date(link.expires_at) <= new Date()
        ? t("share.expired")
        : t("share.activeUntil", { date: formatDate(link.expires_at, i18n.language) });

  return (
    <section className="rounded-xl border border-slate-200/80 bg-white p-5">
      <h2 className="text-sm font-semibold text-slate-900">{t("share.title")}</h2>
      <p className="mt-1 max-w-2xl text-xs text-slate-500">{t("share.help")}</p>
      <form onSubmit={submit} className="mt-3 flex flex-wrap items-end gap-3">
        <div className="w-64">
          <Field
            label={t("share.label")}
            value={label}
            maxLength={200}
            placeholder={t("share.labelPlaceholder")}
            onChange={(e) => setLabel(e.target.value)}
          />
        </div>
        <Select
          label={t("share.duration")}
          value={String(days)}
          onChange={(e) => setDays(Number(e.target.value))}
        >
          {[30, 90, 180, 365].map((d) => (
            <option key={d} value={d}>
              {t("share.days", { count: d })}
            </option>
          ))}
        </Select>
        <label className="flex h-9 items-center gap-2 text-sm text-slate-700">
          <input
            type="checkbox"
            checked={showReports}
            onChange={(e) => setShowReports(e.target.checked)}
          />
          {t("share.showReports")}
        </label>
        <label className="flex h-9 items-center gap-2 text-sm text-slate-700">
          <input
            type="checkbox"
            checked={showBudget}
            onChange={(e) => setShowBudget(e.target.checked)}
          />
          {t("share.showBudget")}
        </label>
        <Button type="submit" disabled={!label.trim() || create.isPending}>
          {t("share.create")}
        </Button>
      </form>
      {fresh && (
        <div
          role="status"
          className="mt-3 rounded-lg border border-brand-200 bg-brand-50 p-3 text-sm"
        >
          <p className="font-medium text-slate-900">{t("share.created")}</p>
          <div className="mt-2 flex flex-wrap items-center gap-2">
            <code className="break-all rounded bg-white px-2 py-1 text-xs">{fresh}</code>
            <Button size="sm" variant="outline" onClick={() => void copy()}>
              {copied ? t("share.copied") : t("share.copy")}
            </Button>
          </div>
          <p className="mt-2 text-xs text-slate-600">{t("share.onlyOnce")}</p>
        </div>
      )}
      {(links.data ?? []).length > 0 && (
        <table className="mt-4 w-full text-left text-sm">
          <thead className="text-xs text-slate-500">
            <tr>
              <th className="py-1 pr-3 font-medium">{t("share.label")}</th>
              <th className="py-1 pr-3 font-medium">{t("share.content")}</th>
              <th className="py-1 pr-3 font-medium">{t("share.state")}</th>
              <th className="py-1 pr-3 font-medium">{t("share.views")}</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {(links.data ?? []).map((link) => (
              <tr key={link.id} className="border-t border-slate-100 align-top">
                <td className="py-1.5 pr-3 font-medium text-slate-900">{link.label}</td>
                <td className="py-1.5 pr-3 text-xs text-slate-600">
                  {[
                    t("share.itt"),
                    link.show_reports ? t("share.reports") : null,
                    link.show_budget ? t("share.budget") : null,
                  ]
                    .filter(Boolean)
                    .join(", ")}
                </td>
                <td className="py-1.5 pr-3 text-xs text-slate-600">{state(link)}</td>
                <td className="py-1.5 pr-3 text-xs text-slate-600">
                  {link.view_count}
                  {link.last_viewed_at &&
                    ` · ${t("share.lastView", { date: formatDate(link.last_viewed_at, i18n.language) })}`}
                </td>
                <td className="py-1.5 text-right">
                  {!link.revoked_at && (
                    <Button
                      size="sm"
                      variant="ghost"
                      onClick={() => revoke.mutate(link.id)}
                      disabled={revoke.isPending}
                    >
                      {t("share.revoke")}
                    </Button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      <ErrorText error={links.error ?? create.error ?? revoke.error} />
    </section>
  );
}
