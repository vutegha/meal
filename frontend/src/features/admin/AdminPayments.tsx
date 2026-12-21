import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";
import { useTranslation } from "react-i18next";

import { Badge, Button, Card, ErrorText, Field, Select } from "@/components/ui";
import { download } from "@/lib/api";
import {
  type AdminPayment,
  type AdminPaymentRecord,
  type AdminRow,
  adminApi,
  adminExportPath,
  type Catalog,
  CYCLES,
  type Cycle,
  formatPrice,
  PAYMENT_STATUS_TONE,
} from "@/lib/billing";
import { adminPaymentsQuery, meQuery } from "@/lib/queries";
import { cn } from "@/lib/utils";

import { Pager } from "./JournalPage";
import { EmailCodeButton } from "@/features/account/EmailCodeButton";
import { asksCode, codeHintKey } from "@/lib/mfa";

const PAGE = 50;
const STATUSES = ["pending", "paid", "refunded", "canceled", "failed"] as const;
const OFFLINE_METHODS = ["mobile_money", "bank_transfer", "cash", "other"] as const;

const invalidate = (queryClient: ReturnType<typeof useQueryClient>) =>
  queryClient.invalidateQueries({ queryKey: ["admin"] });

/** Tous les paiements : confirmer un virement reçu, rembourser, télécharger un reçu. */
export function PaymentsView() {
  const { t, i18n } = useTranslation();
  const [status, setStatus] = useState("");
  const [search, setSearch] = useState("");
  const [q, setQ] = useState("");
  const [offset, setOffset] = useState(0);
  const filters = { ...(status ? { status } : {}), ...(q ? { q } : {}) };
  const list = useQuery({
    ...adminPaymentsQuery({ ...filters, limit: PAGE, offset }),
    placeholderData: keepPreviousData,
  });
  const exportCsv = useMutation({
    mutationFn: () =>
      download(
        adminExportPath("payments", filters),
        `paiements-${new Date().toISOString().slice(0, 10)}.csv`,
      ),
  });
  const data = list.data;
  const money = (value: string) =>
    formatPrice(value, data?.summary.currency ?? "USD", i18n.language);
  const date = (value: string | null | undefined) =>
    value ? new Date(value).toLocaleDateString(i18n.language) : "—";

  // Confirmation ou remboursement en cours : un panneau récapitule le paiement avant l'action.
  const [action, setAction] = useState<{
    kind: "confirm" | "refund";
    payment: AdminPayment;
  } | null>(null);
  const receipt = useMutation({
    mutationFn: (p: AdminPayment) =>
      download(
        adminApi.receiptPath(p.id),
        p.receipt_number
          ? `facture-${p.receipt_number}.pdf`
          : `facture-pro-forma-${p.reference}.pdf`,
      ),
  });

  const tiles = data
    ? [
        [t("admin.payments.pending"), String(data.summary.pending)],
        [t("admin.payments.pendingAmount"), money(data.summary.pending_amount)],
        [t("admin.summary.revenue"), money(data.summary.paid_last_30_days)],
        [t("admin.payments.refunded"), money(data.summary.refunded_last_30_days)],
      ]
    : [];

  return (
    <>
      <ul className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        {tiles.map(([label, value]) => (
          <li key={label} className="rounded-xl border border-slate-200 bg-white p-3">
            <p className="text-xs text-slate-500">{label}</p>
            <p className="mt-1 text-xl font-semibold text-slate-900">{value}</p>
          </li>
        ))}
      </ul>

      <div className="flex flex-wrap items-end gap-3">
        <form
          className="flex items-end gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            setQ(search.trim());
            setOffset(0);
          }}
        >
          <Field
            label={t("admin.search")}
            placeholder={t("admin.payments.searchPlaceholder")}
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
          <Button type="submit" variant="ghost">
            {t("admin.searchAction")}
          </Button>
        </form>
        <Select
          label={t("admin.status")}
          value={status}
          onChange={(e) => {
            setStatus(e.target.value);
            setOffset(0);
          }}
        >
          <option value="">{t("admin.all")}</option>
          {STATUSES.map((s) => (
            <option key={s} value={s}>
              {t(`billing.paymentStatus.${s}`)}
            </option>
          ))}
        </Select>
        <Button
          variant="ghost"
          className="ml-auto border border-slate-300 bg-white"
          disabled={exportCsv.isPending}
          onClick={() => exportCsv.mutate()}
        >
          {t("backoffice.exportCsv")}
        </Button>
      </div>

      {action && (
        <PaymentAction
          key={`${action.kind}-${action.payment.id}`}
          kind={action.kind}
          payment={action.payment}
          onClose={() => setAction(null)}
        />
      )}
      <ErrorText error={list.error ?? receipt.error ?? exportCsv.error} />
      {/* Téléphone : une carte par paiement, sans défilement horizontal. */}
      <ul className="divide-y divide-slate-100 overflow-hidden rounded-xl border border-slate-200 bg-white md:hidden">
        {data?.items.map((p) => (
          <li key={p.id} className="space-y-1.5 p-3 text-sm">
            <div className="flex items-start justify-between gap-3">
              <div className="min-w-0">
                <p className="font-medium text-slate-900">{p.organization_name}</p>
                <p className="text-xs text-slate-500">
                  {date(p.paid_at ?? p.created_at)} · {t(`billing.plans.${p.plan}`)} ·{" "}
                  {t(`site.pricing.cycles.${p.cycle}`)} · {t(`billing.methods.${p.method}`)}
                </p>
              </div>
              <p className="shrink-0 font-semibold tabular-nums">
                {formatPrice(p.amount, p.currency, i18n.language)}
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <Badge tone={PAYMENT_STATUS_TONE[p.status]}>
                {t(`billing.paymentStatus.${p.status}`)}
              </Badge>
              <span className="font-mono text-xs text-slate-500">
                {p.receipt_number ?? p.reference}
              </span>
            </div>
            <div className="flex flex-wrap gap-1">
              {p.status === "pending" && (
                <Button onClick={() => setAction({ kind: "confirm", payment: p })}>
                  {t("admin.payments.confirm")}
                </Button>
              )}
              {(p.receipt_number || p.status === "pending") && (
                <Button variant="ghost" onClick={() => receipt.mutate(p)}>
                  {t(p.receipt_number ? "billing.receipt" : "invoicing.proForma")}
                </Button>
              )}
              {p.status === "paid" && (
                <Button variant="ghost" onClick={() => setAction({ kind: "refund", payment: p })}>
                  {t("admin.payments.refund")}
                </Button>
              )}
            </div>
          </li>
        ))}
        {data && data.items.length === 0 && (
          <li className="p-6 text-center text-slate-500">{t("admin.payments.empty")}</li>
        )}
      </ul>
      <div className="hidden overflow-x-auto rounded-xl border border-slate-200 bg-white md:block">
        <table className="w-full min-w-[60rem] text-sm">
          <thead>
            <tr className="border-b border-slate-200 text-left text-slate-500">
              <th className="p-3 font-medium">{t("billing.date")}</th>
              <th className="p-3 font-medium">{t("admin.columns.organization")}</th>
              <th className="p-3 font-medium">{t("billing.description")}</th>
              <th className="p-3 font-medium">{t("admin.status")}</th>
              <th className="p-3 text-right font-medium">{t("billing.amount")}</th>
              <th className="p-3 font-medium">{t("billing.reference")}</th>
              <th className="p-3" />
            </tr>
          </thead>
          <tbody>
            {data?.items.map((p) => (
              <tr key={p.id} className="border-b border-slate-100 align-top last:border-0">
                <td className="p-3 whitespace-nowrap">{date(p.paid_at ?? p.created_at)}</td>
                <td className="p-3">
                  <p className="font-medium text-slate-900">{p.organization_name}</p>
                  <p className="text-xs text-slate-500">{p.paid_by_email ?? "—"}</p>
                </td>
                <td className="p-3">
                  {t(`billing.plans.${p.plan}`)} · {t(`site.pricing.cycles.${p.cycle}`)}
                  {p.credits > 0 && ` · ${t("billing.creditsCount", { count: p.credits })}`}
                  <span className="block text-xs text-slate-500">
                    {t(`billing.methods.${p.method}`)}
                    {p.note && ` · ${p.note}`}
                  </span>
                </td>
                <td className="p-3">
                  <Badge tone={PAYMENT_STATUS_TONE[p.status]}>
                    {t(`billing.paymentStatus.${p.status}`)}
                  </Badge>
                </td>
                <td className="p-3 text-right whitespace-nowrap">
                  {formatPrice(p.amount, p.currency, i18n.language)}
                </td>
                <td className="p-3 font-mono text-xs text-slate-600">
                  {p.reference}
                  {p.receipt_number && <span className="block">{p.receipt_number}</span>}
                </td>
                <td className="p-3 text-right whitespace-nowrap">
                  {p.status === "pending" && (
                    <Button
                      aria-label={t("admin.payments.confirmOf", { reference: p.reference })}
                      onClick={() => setAction({ kind: "confirm", payment: p })}
                    >
                      {t("admin.payments.confirm")}
                    </Button>
                  )}
                  {(p.receipt_number || p.status === "pending") && (
                    <Button
                      variant="ghost"
                      disabled={receipt.isPending}
                      onClick={() => receipt.mutate(p)}
                    >
                      {t(p.receipt_number ? "billing.receipt" : "invoicing.proForma")}
                    </Button>
                  )}
                  {p.status === "paid" && (
                    <Button
                      variant="ghost"
                      onClick={() => setAction({ kind: "refund", payment: p })}
                    >
                      {t("admin.payments.refund")}
                    </Button>
                  )}
                </td>
              </tr>
            ))}
            {data && data.items.length === 0 && (
              <tr>
                <td colSpan={7} className="p-6 text-center text-slate-500">
                  {t("admin.payments.empty")}
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
      <Pager offset={offset} total={data?.total ?? 0} page={PAGE} onChange={setOffset} />
    </>
  );
}

/** Récapitulatif avant de confirmer la réception d'un paiement ou de le rembourser. Le
 * remboursement, irréversible, exige un motif et redemande le code de double authentification. */
function PaymentAction({
  kind,
  payment,
  onClose,
}: {
  kind: "confirm" | "refund";
  payment: AdminPayment;
  onClose: () => void;
}) {
  const { t, i18n } = useTranslation();
  const queryClient = useQueryClient();
  const { data: me } = useQuery(meQuery);
  const [note, setNote] = useState("");
  const [code, setCode] = useState("");
  const refund = kind === "refund";
  const askCode = refund && asksCode(me);
  const run = useMutation({
    mutationFn: () =>
      refund
        ? adminApi.refund(payment.id, note.trim(), askCode ? code.trim() : undefined)
        : adminApi.confirm(payment.id, note.trim()),
    onSuccess: async () => {
      await invalidate(queryClient);
      onClose();
    },
  });
  const submit = (event: FormEvent) => {
    event.preventDefault();
    run.mutate();
  };

  return (
    <section
      aria-labelledby="payment-action-title"
      className={cn(
        "rounded-xl border bg-white p-4",
        refund ? "border-rose-300" : "border-brand-300",
      )}
    >
      <h2 id="payment-action-title" className="font-semibold text-slate-900">
        {refund
          ? t("admin.payments.refundOf", { number: payment.receipt_number ?? payment.reference })
          : t("admin.payments.confirmOf", { reference: payment.reference })}
      </h2>
      <dl className="mt-3 grid grid-cols-2 gap-x-4 gap-y-1 text-sm sm:grid-cols-4">
        <dt className="text-slate-500">{t("admin.columns.organization")}</dt>
        <dd className="font-medium text-slate-900">{payment.organization_name}</dd>
        <dt className="text-slate-500">{t("billing.amount")}</dt>
        <dd className="font-medium text-slate-900 tabular-nums">
          {formatPrice(payment.amount, payment.currency, i18n.language)}
        </dd>
        <dt className="text-slate-500">{t("billing.description")}</dt>
        <dd>
          {t(`billing.plans.${payment.plan}`)} · {t(`site.pricing.cycles.${payment.cycle}`)}
        </dd>
        <dt className="text-slate-500">{t("billing.method")}</dt>
        <dd>{t(`billing.methods.${payment.method}`)}</dd>
      </dl>
      <p className="mt-3 text-sm text-slate-600">
        {refund ? t("admin.payments.refundIntro") : t("admin.payments.confirmIntro")}
      </p>
      <form onSubmit={submit} className="mt-3 grid gap-3 sm:grid-cols-2">
        <Field
          label={refund ? t("admin.payments.refundReason") : t("admin.payments.internalNote")}
          hint={t("admin.payments.noteHint")}
          required={refund}
          minLength={refund ? 3 : undefined}
          maxLength={500}
          value={note}
          onChange={(e) => setNote(e.target.value)}
        />
        {askCode && (
          <div className="space-y-2">
            <Field
              label={t("auth.otpCode")}
              hint={t(codeHintKey(me))}
              autoComplete="one-time-code"
              required
              value={code}
              onChange={(e) => setCode(e.target.value)}
            />
            {me?.email_otp_enabled && <EmailCodeButton />}
          </div>
        )}
        <div className="flex flex-wrap gap-2 sm:col-span-2">
          <Button
            type="submit"
            className={refund ? "bg-rose-700 hover:bg-rose-800" : undefined}
            disabled={run.isPending}
          >
            {refund ? t("admin.payments.refundSubmit") : t("admin.payments.confirm")}
          </Button>
          <Button type="button" variant="ghost" onClick={onClose}>
            {t("common.cancel")}
          </Button>
        </div>
        <div className="sm:col-span-2">
          <ErrorText error={run.error} />
        </div>
      </form>
    </section>
  );
}

/** Saisie d'un paiement reçu hors de l'application pour l'espace choisi. */
export function RecordPayment({ row, catalog }: { row: AdminRow; catalog: Catalog }) {
  const { t, i18n } = useTranslation();
  const queryClient = useQueryClient();
  const [plan, setPlan] = useState(row.plan);
  const [cycle, setCycle] = useState<Cycle>(row.cycle);
  const [pack, setPack] = useState(catalog.credit_packs[0]);
  const [method, setMethod] = useState<AdminPaymentRecord["method"]>("mobile_money");
  const [amount, setAmount] = useState("");
  const [reference, setReference] = useState("");
  const [note, setNote] = useState("");
  const [saved, setSaved] = useState<string | null>(null);
  const chosen = catalog.plans.find((p) => p.id === plan) ?? catalog.plans[0];
  const listPrice =
    // Sans prix publiés (lancement gratuit), le montant se saisit à la main.
    cycle === "usage"
      ? Number(chosen.prices?.credit ?? 0) * pack
      : Number(chosen.prices?.[cycle] ?? 0);

  const record = useMutation({
    mutationFn: () =>
      adminApi.record(row.organization_id, {
        plan,
        cycle,
        method,
        reference,
        note,
        ...(cycle === "usage" ? { pack } : {}),
        ...(amount ? { amount } : {}),
      }),
    onSuccess: async (payment) => {
      setSaved(payment.receipt_number);
      setAmount("");
      setReference("");
      setNote("");
      await invalidate(queryClient);
    },
  });
  const submit = (event: FormEvent) => {
    event.preventDefault();
    setSaved(null);
    record.mutate();
  };

  return (
    <Card title={t("admin.record.title", { name: row.organization_name })}>
      <form onSubmit={submit} className="space-y-4">
        <p className="text-sm text-slate-600">{t("admin.record.intro")}</p>
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <Select label={t("admin.plan")} value={plan} onChange={(e) => setPlan(e.target.value)}>
            {catalog.plans.map((p) => (
              <option key={p.id} value={p.id}>
                {t(`billing.plans.${p.id}`)}
              </option>
            ))}
          </Select>
          <Select
            label={t("billing.cycle")}
            value={cycle}
            onChange={(e) => setCycle(e.target.value as Cycle)}
          >
            {CYCLES.map((c) => (
              <option key={c} value={c}>
                {t(`site.pricing.cycles.${c}`)}
              </option>
            ))}
          </Select>
          {cycle === "usage" && (
            <Select
              label={t("billing.pack")}
              value={pack}
              onChange={(e) => setPack(Number(e.target.value))}
            >
              {catalog.credit_packs.map((count) => (
                <option key={count} value={count}>
                  {t("billing.creditsCount", { count })}
                </option>
              ))}
            </Select>
          )}
          <Select
            label={t("billing.method")}
            value={method}
            onChange={(e) => setMethod(e.target.value as AdminPaymentRecord["method"])}
          >
            {OFFLINE_METHODS.map((m) => (
              <option key={m} value={m}>
                {t(`billing.methods.${m}`)}
              </option>
            ))}
          </Select>
          <Field
            label={t("admin.record.amount")}
            type="number"
            min={0}
            step="0.01"
            placeholder={formatPrice(listPrice, catalog.currency, i18n.language)}
            hint={t("admin.record.amountHint")}
            value={amount}
            onChange={(e) => setAmount(e.target.value)}
          />
          <Field
            label={t("admin.record.reference")}
            maxLength={80}
            value={reference}
            onChange={(e) => setReference(e.target.value)}
          />
          <Field
            label={t("admin.edit.note")}
            maxLength={500}
            value={note}
            onChange={(e) => setNote(e.target.value)}
          />
        </div>
        <ErrorText error={record.error} />
        {saved && (
          <p role="status" className="text-sm text-emerald-700">
            {t("admin.record.saved", { number: saved })}
          </p>
        )}
        <Button type="submit" disabled={record.isPending}>
          {t("admin.record.submit")}
        </Button>
      </form>
    </Card>
  );
}
