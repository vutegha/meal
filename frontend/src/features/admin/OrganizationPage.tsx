import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useParams } from "@tanstack/react-router";
import { type FormEvent, useState } from "react";
import { useTranslation } from "react-i18next";

import { Badge, Button, ErrorText, Field } from "@/components/ui";
import { adminApi, formatPrice, PAYMENT_STATUS_TONE } from "@/lib/billing";
import { adminOrganizationQuery, catalogQuery } from "@/lib/queries";

import { RecordPayment } from "./AdminPayments";
import { BackOfficeTitle } from "./BackOfficeLayout";
import { JournalList } from "./JournalList";
import { STATUS_TONE } from "./status";
import { EditSubscription } from "./SubscriptionsPage";

/** Fiche d'un client : abonnement, membres, paiements, gestes de l'équipe, suspension. Aucune
 * donnée de projet n'y figure. */
export function OrganizationPage() {
  const { t, i18n } = useTranslation();
  const { orgId } = useParams({ from: "/back-office/clients/$orgId" });
  const detail = useQuery(adminOrganizationQuery(orgId));
  const { data: catalog } = useQuery(catalogQuery);
  const [editing, setEditing] = useState(false);
  const [recording, setRecording] = useState(false);
  const date = (value: string | null | undefined) =>
    value ? new Date(value).toLocaleDateString(i18n.language) : "—";
  const data = detail.data;
  if (!data) return <ErrorText error={detail.error} />;
  const row = data.subscription;
  const money = (value: string) => formatPrice(value, "USD", i18n.language);

  const facts: [string, string][] = [
    [
      t("admin.columns.plan"),
      `${t(`billing.plans.${row.plan}`)} · ${t(`site.pricing.cycles.${row.cycle}`)}`,
    ],
    [
      t("admin.columns.ends"),
      row.cycle === "usage" && row.status !== "trialing"
        ? t("billing.creditsCount", { count: row.credits })
        : date(row.status === "trialing" ? row.trial_ends_at : row.current_period_end),
    ],
    [t("backoffice.client.contact"), row.contact_email ?? "—"],
    [t("backoffice.client.created"), date(row.organization_created_at)],
    [
      t("admin.columns.usage"),
      t("admin.usageLine", {
        projects: row.projects,
        members: row.members,
        credits: row.credits_used_this_month,
      }),
    ],
    [t("admin.columns.paid"), money(row.total_paid)],
  ];

  return (
    <>
      <Link to="/back-office/abonnements" className="text-sm font-medium text-brand-700">
        ← {t("backoffice.client.back")}
      </Link>
      <BackOfficeTitle title={row.organization_name} subtitle={t("backoffice.client.intro")} />
      <div className="flex flex-wrap items-center gap-2">
        <Badge tone={STATUS_TONE[row.status]}>{t(`billing.status.${row.status}`)}</Badge>
        {row.suspended_at && (
          <Badge tone="danger">
            {t("backoffice.client.suspendedSince", { date: date(row.suspended_at) })}
          </Badge>
        )}
      </div>

      <section className="rounded-xl border border-slate-200 bg-white p-4">
        <dl className="grid gap-x-6 gap-y-3 sm:grid-cols-2 lg:grid-cols-3">
          {facts.map(([label, value]) => (
            <div key={label}>
              <dt className="text-xs text-slate-500">{label}</dt>
              <dd className="font-medium text-slate-900">{value}</dd>
            </div>
          ))}
        </dl>
        <div className="mt-4 flex flex-wrap gap-2">
          <Button onClick={() => setEditing((v) => !v)}>{t("backoffice.client.edit")}</Button>
          <Button variant="ghost" onClick={() => setRecording((v) => !v)}>
            {t("backoffice.client.record")}
          </Button>
        </div>
      </section>
      {editing && (
        <EditSubscription
          row={row}
          plans={catalog?.plans.map((p) => p.id) ?? []}
          onClose={() => setEditing(false)}
        />
      )}
      {recording && catalog && <RecordPayment row={row} catalog={catalog} />}

      <section className="overflow-hidden rounded-xl border border-slate-200 bg-white">
        <h2 className="border-b border-slate-200 px-4 py-3 font-semibold">
          {t("backoffice.client.members", { count: data.members.length })}
        </h2>
        <ul className="divide-y divide-slate-100">
          {data.members.map((m) => (
            <li
              key={m.user_id}
              className="flex flex-wrap items-center gap-x-3 gap-y-1 px-4 py-2.5 text-sm"
            >
              <span className="min-w-0 flex-1">
                <span className="font-medium text-slate-900">{m.full_name}</span>
                <span className="block text-xs break-all text-slate-500">{m.email}</span>
              </span>
              <span className="text-slate-700">{t(`roles.${m.role}`)}</span>
              <Badge tone={m.totp_enabled ? "success" : "neutral"}>
                {m.totp_enabled ? t("backoffice.accounts.mfaOn") : t("backoffice.accounts.mfaOff")}
              </Badge>
              {!m.is_active && <Badge tone="danger">{t("backoffice.accounts.inactive")}</Badge>}
              <span className="text-xs text-slate-500">
                {t("backoffice.accounts.lastLogin", { date: date(m.last_login_at) })}
              </span>
            </li>
          ))}
        </ul>
      </section>

      <section className="overflow-hidden rounded-xl border border-slate-200 bg-white">
        <h2 className="border-b border-slate-200 px-4 py-3 font-semibold">
          {t("backoffice.nav.payments")}
        </h2>
        {data.payments.length === 0 ? (
          <p className="px-4 py-4 text-sm text-slate-500">{t("admin.payments.empty")}</p>
        ) : (
          <ul className="divide-y divide-slate-100">
            {data.payments.map((p) => (
              <li
                key={p.id}
                className="flex flex-wrap items-center gap-x-3 gap-y-1 px-4 py-2.5 text-sm"
              >
                <span className="w-24 text-slate-600 tabular-nums">
                  {date(p.paid_at ?? p.created_at)}
                </span>
                <span className="min-w-0 flex-1">
                  {t(`billing.plans.${p.plan}`)} · {t(`site.pricing.cycles.${p.cycle}`)}
                  <span className="block font-mono text-xs text-slate-500">
                    {p.receipt_number ?? p.reference}
                  </span>
                </span>
                <Badge tone={PAYMENT_STATUS_TONE[p.status]}>
                  {t(`billing.paymentStatus.${p.status}`)}
                </Badge>
                <span className="tabular-nums">
                  {formatPrice(p.amount, p.currency, i18n.language)}
                </span>
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="overflow-hidden rounded-xl border border-slate-200 bg-white">
        <h2 className="border-b border-slate-200 px-4 py-3 font-semibold">
          {t("backoffice.client.journal")}
        </h2>
        <JournalList items={data.journal} showOrganization={false} />
      </section>

      <Suspension orgId={orgId} suspended={!!row.suspended_at} />
    </>
  );
}

/** Suspendre (motif obligatoire) ou rouvrir l'espace. */
function Suspension({ orgId, suspended }: { orgId: string; suspended: boolean }) {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const [reason, setReason] = useState("");
  const run = useMutation({
    mutationFn: () =>
      suspended ? adminApi.reactivate(orgId) : adminApi.suspend(orgId, reason.trim()),
    onSuccess: async () => {
      setReason("");
      await queryClient.invalidateQueries({ queryKey: ["admin"] });
    },
  });
  const submit = (event: FormEvent) => {
    event.preventDefault();
    run.mutate();
  };
  return (
    <section className="rounded-xl border border-red-200 bg-white p-4">
      <h2 className="font-semibold text-slate-900">
        {suspended ? t("backoffice.client.reactivateTitle") : t("backoffice.client.suspendTitle")}
      </h2>
      <p className="mt-1 text-sm text-slate-600">
        {suspended ? t("backoffice.client.reactivateIntro") : t("backoffice.client.suspendIntro")}
      </p>
      <form onSubmit={submit} className="mt-3 flex flex-wrap items-end gap-3">
        {!suspended && (
          <div className="min-w-64 flex-1">
            <Field
              label={t("backoffice.client.reason")}
              hint={t("admin.payments.noteHint")}
              required
              minLength={3}
              maxLength={500}
              value={reason}
              onChange={(e) => setReason(e.target.value)}
            />
          </div>
        )}
        <Button
          type="submit"
          className={suspended ? undefined : "bg-rose-700 hover:bg-rose-800"}
          disabled={run.isPending}
        >
          {suspended ? t("backoffice.client.reactivate") : t("backoffice.client.suspend")}
        </Button>
      </form>
      <ErrorText error={run.error} />
    </section>
  );
}
