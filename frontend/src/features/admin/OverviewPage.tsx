import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { Badge, ErrorText } from "@/components/ui";
import { formatPrice } from "@/lib/billing";
import { adminPaymentsQuery, adminSubscriptionsQuery } from "@/lib/queries";
import { servicesApi } from "@/lib/services";

import { BackOfficeTitle } from "./BackOfficeLayout";
import { STATUS_TONE } from "./status";

const WEEK = 7 * 86_400_000;

/** Vue d'ensemble : compteurs de la plateforme et ce qui demande une action. Aucune donnée de
 * projet n'y figure. */
export function OverviewPage() {
  const { t, i18n } = useTranslation();
  const subs = useQuery(adminSubscriptionsQuery({}));
  const payments = useQuery(adminPaymentsQuery({ status: "pending" }));
  const [now] = useState(() => Date.now());
  const currency = subs.data?.summary.currency ?? "USD";
  const money = (value: string) => formatPrice(value, currency, i18n.language);
  const date = (value: string | null | undefined) =>
    value ? new Date(value).toLocaleDateString(i18n.language) : "—";

  const s = subs.data?.summary;
  const p = payments.data?.summary;
  const requests = useQuery({
    queryKey: ["admin", "service-requests", "new"],
    queryFn: () => servicesApi.list("new"),
  });
  const tiles: [string, string, string?][] = [
    [t("admin.summary.organizations"), s ? String(s.organizations) : "…"],
    [t("billing.status.trialing"), s ? String(s.by_status.trialing ?? 0) : "…"],
    [t("admin.payments.pending"), p ? String(p.pending) : "…", "/back-office/paiements"],
    [
      t("backoffice.newRequests"),
      requests.data ? String(requests.data.counts.new ?? 0) : "…",
      "/back-office/demandes",
    ],
    [t("admin.summary.recurring"), s ? money(s.monthly_recurring) : "…"],
    [t("admin.summary.complimentary"), s ? String(s.complimentary) : "…"],
    [t("admin.summary.revenue"), s ? money(s.revenue_last_30_days) : "…"],
  ];
  // Essais qui finissent dans la semaine et espaces expirés : à relancer.
  const watch = (subs.data?.items ?? []).filter(
    (r) =>
      r.status === "expired" ||
      (r.status === "trialing" && r.trial_ends_at && Date.parse(r.trial_ends_at) - now < WEEK),
  );

  return (
    <>
      <BackOfficeTitle
        title={t("backoffice.nav.overview")}
        subtitle={t("backoffice.overviewIntro")}
      />
      <ErrorText error={subs.error ?? payments.error} />
      {s && (s.environment !== "production" || s.demo_mode) && (
        <p
          role="status"
          className="rounded-md bg-amber-50 px-3 py-2 text-sm text-amber-900 ring-1 ring-amber-200"
        >
          {s.demo_mode
            ? t("backoffice.environmentDemo")
            : t("backoffice.environmentWarning", { environment: s.environment })}
        </p>
      )}
      <ul className="grid grid-cols-2 gap-3 sm:grid-cols-4 lg:grid-cols-7">
        {tiles.map(([label, value, to]) => {
          const body = (
            <>
              <p className="text-xs text-slate-500">{label}</p>
              <p className="mt-1 font-display text-xl font-semibold text-slate-900 tabular-nums">
                {value}
              </p>
            </>
          );
          return (
            <li key={label} className="rounded-xl border border-slate-200 bg-white p-3">
              {to ? (
                <Link to={to} className="block hover:text-brand-700">
                  {body}
                </Link>
              ) : (
                body
              )}
            </li>
          );
        })}
      </ul>

      <section className="overflow-hidden rounded-xl border border-slate-200 bg-white">
        <header className="flex items-center justify-between gap-3 border-b border-slate-200 px-4 py-3">
          <h2 className="font-semibold">{t("backoffice.pendingTitle")}</h2>
          <Link to="/back-office/paiements" className="text-sm font-medium text-brand-700">
            {t("backoffice.seeAll")}
          </Link>
        </header>
        {payments.data && payments.data.items.length === 0 ? (
          <p className="px-4 py-4 text-sm text-slate-500">{t("backoffice.nothingPending")}</p>
        ) : (
          <ul className="divide-y divide-slate-100">
            {payments.data?.items.slice(0, 5).map((pay) => (
              <li key={pay.id} className="flex flex-wrap items-center gap-3 px-4 py-2.5 text-sm">
                <span className="min-w-0 flex-1 font-medium text-slate-900">
                  {pay.organization_name}
                </span>
                <span className="font-mono text-xs text-slate-500">{pay.reference}</span>
                <span className="tabular-nums">
                  {formatPrice(pay.amount, pay.currency, i18n.language)}
                </span>
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="overflow-hidden rounded-xl border border-slate-200 bg-white">
        <header className="flex items-center justify-between gap-3 border-b border-slate-200 px-4 py-3">
          <h2 className="font-semibold">{t("backoffice.watchTitle")}</h2>
          <Link to="/back-office/abonnements" className="text-sm font-medium text-brand-700">
            {t("backoffice.seeAll")}
          </Link>
        </header>
        {subs.data && watch.length === 0 ? (
          <p className="px-4 py-4 text-sm text-slate-500">{t("backoffice.nothingToWatch")}</p>
        ) : (
          <ul className="divide-y divide-slate-100">
            {watch.slice(0, 8).map((r) => (
              <li
                key={r.organization_id}
                className="flex flex-wrap items-center gap-3 px-4 py-2.5 text-sm"
              >
                <Link
                  to="/back-office/clients/$orgId"
                  params={{ orgId: r.organization_id }}
                  className="min-w-0 flex-1 font-medium text-slate-900 hover:underline"
                >
                  {r.organization_name}
                </Link>
                <Badge tone={STATUS_TONE[r.status]}>{t(`billing.status.${r.status}`)}</Badge>
                <span className="text-slate-600">
                  {date(r.status === "trialing" ? r.trial_ends_at : r.current_period_end)}
                </span>
                <span className="text-xs text-slate-500">
                  {t("admin.usageLine", {
                    projects: r.projects,
                    members: r.members,
                    credits: r.credits_used_this_month,
                  })}
                </span>
              </li>
            ))}
          </ul>
        )}
      </section>
    </>
  );
}
