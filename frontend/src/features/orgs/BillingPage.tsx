import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useEffect, useState } from "react";
import { useTranslation } from "react-i18next";

import { Badge, Button, Card, ErrorText, Field, Select } from "@/components/ui";
import { download } from "@/lib/api";
import {
  type Addon,
  ADDON_CYCLES,
  type AddonCycle,
  billingApi,
  type Catalog,
  CHECKOUT_METHODS,
  type CheckoutInput,
  type CheckoutMethod,
  type Cycle,
  formatPrice,
  type MobileOperator,
  PAYMENT_STATUS_TONE,
  type Payment,
  type Subscription,
} from "@/lib/billing";
import {
  fromValues,
  type InvoiceCustomer,
  invoicingApi,
  toValues,
  type Values,
} from "@/lib/invoicing";
import { permissions } from "@/lib/permissions";
import { catalogQuery, paymentsQuery, subscriptionQuery } from "@/lib/queries";

import { CustomerFields } from "../admin/InvoicingPage";
import { CycleToggle, PlanCard } from "../site/plans";
import { AiUsagePanel } from "./AiUsagePanel";
import { UsageReportCard } from "./UsageReportCard";
import { useCurrentOrg } from "./useCurrentOrg";

const STATUS_TONE = {
  trialing: "info",
  active: "success",
  canceled: "warning",
  expired: "danger",
} as const;

function Meter({ label, used, limit }: { label: string; used: number; limit: number | null }) {
  const share = limit ? Math.min(1, used / limit) : 0;
  return (
    <div>
      <div className="flex justify-between text-sm">
        <span className="text-slate-600">{label}</span>
        <span className="font-medium text-slate-900">
          {used}
          {limit !== null && ` / ${limit}`}
        </span>
      </div>
      {limit !== null && (
        <div className="mt-1 h-2 rounded-full bg-slate-100">
          <div
            className={`h-2 rounded-full ${limit !== null && used > limit ? "bg-amber-500" : "bg-brand-600"}`}
            style={{ width: `${share * 100}%` }}
          />
        </div>
      )}
    </div>
  );
}

function CurrentPlan({ sub }: { sub: Subscription }) {
  const { t, i18n } = useTranslation();
  const date = (value: string | null) =>
    value
      ? new Intl.DateTimeFormat(i18n.language, { dateStyle: "long" }).format(new Date(value))
      : "";
  const period = {
    trialing: t("billing.trialEnds", { date: date(sub.trial_ends_at) }),
    active:
      sub.cycle === "usage" ? "" : t("billing.renews", { date: date(sub.current_period_end) }),
    canceled: t("billing.endsOn", {
      date: date(sub.current_period_end ?? sub.trial_ends_at),
    }),
    expired: t("billing.expiredOn"),
  }[sub.status];
  // Lancement gratuit : ni cycle de paiement, ni échéance.
  const free = sub.free_launch;
  const usage = sub.cycle === "usage" && !free;

  return (
    <Card>
      <p className="text-sm text-slate-500">{t("billing.current")}</p>
      <div className="mt-1 flex flex-wrap items-center gap-2">
        <h1 className="text-2xl font-bold tracking-tight text-slate-900">
          {t(`billing.plans.${sub.plan}`)}
        </h1>
        {free ? (
          <Badge tone="success">{t("billing.free.badge")}</Badge>
        ) : (
          <Badge tone={STATUS_TONE[sub.status]}>{t(`billing.status.${sub.status}`)}</Badge>
        )}
        <Badge tone={sub.account_type === "individual" ? "info" : "brand"}>
          {t(`billing.accountType.${sub.account_type}`)}
        </Badge>
      </div>
      <p className="mt-1 text-sm text-slate-600">
        {free ? (
          t("billing.free.text")
        ) : (
          <>
            {t("billing.cycle")} : {t(`site.pricing.cycles.${sub.cycle}`)}
            {period && ` · ${period}`}
          </>
        )}
      </p>
      <div className="mt-5 grid gap-4 sm:grid-cols-3">
        <Meter
          label={t("billing.usageProjects")}
          used={sub.usage.projects}
          limit={sub.limits.projects}
        />
        <Meter
          label={t("billing.usageMembers")}
          used={sub.usage.members}
          limit={sub.limits.members}
        />
        {!usage && (
          <Meter
            label={t("billing.usageAi")}
            used={sub.usage.credits_used_this_month}
            limit={sub.limits.monthly_credits}
          />
        )}
      </div>
      {usage && (
        <p className="mt-4 text-sm">
          <span className="text-slate-600">{t("billing.credits")} : </span>
          <span className="text-lg font-semibold text-slate-900">{sub.credits}</span>
        </p>
      )}
    </Card>
  );
}

const ADDON_STATUS_TONE = {
  active: "success",
  canceled: "warning",
  suspended: "warning",
  expired: "danger",
} as const;

/** Une option vendue à part de la formule : son état pour l'espace, et son achat. */
export function AddonCard({
  orgId,
  addon,
  catalog,
  sub,
  isAdmin,
  onDone,
}: {
  orgId: string;
  addon: Addon;
  catalog: Catalog;
  sub: Subscription;
  isAdmin: boolean;
  onDone: (message: string) => Promise<void>;
}) {
  const { t, i18n } = useTranslation();
  const [cycle, setCycle] = useState<AddonCycle>("monthly");
  const [method, setMethod] = useState<CheckoutMethod>("online");
  const current = sub.addons.find((a) => a.id === addon.id);
  const name = t(`billing.addons.names.${addon.id}`);
  const price = (value: string | null) =>
    value === null ? "" : formatPrice(value, catalog.currency, i18n.language);
  const checkout = useMutation({
    mutationFn: () => billingApi.addonCheckout(orgId, addon.id, { cycle, method }),
    onSuccess: (out) =>
      onDone(
        out.payment.status === "paid"
          ? t("billing.addons.paid", {
              reference: out.payment.receipt_number ?? out.payment.reference,
              name,
            })
          : t("billing.pending.announced", { reference: out.payment.reference }),
      ),
  });
  const cancel = useMutation({
    mutationFn: () => billingApi.addonCancel(orgId, addon.id),
    onSuccess: () => onDone(""),
  });
  const running = current?.status === "active" || current?.status === "canceled";

  return (
    <div className="rounded-lg border border-slate-200 p-4">
      <div className="flex flex-wrap items-center gap-2">
        <h3 className="font-semibold text-slate-900">{name}</h3>
        {current && (
          <Badge tone={ADDON_STATUS_TONE[current.status]}>
            {t(`billing.addons.status.${current.status}`)}
          </Badge>
        )}
      </div>
      <p className="mt-1 text-sm text-slate-600">{t(`billing.addons.descriptions.${addon.id}`)}</p>
      {current && (
        <p className="mt-2 text-sm text-slate-600">
          {t(running ? "billing.addons.until" : "billing.addons.ended", {
            date: new Intl.DateTimeFormat(i18n.language, { dateStyle: "long" }).format(
              new Date(current.current_period_end),
            ),
          })}
        </p>
      )}
      {current && running && (
        <div className="mt-3 max-w-xs">
          <Meter
            label={t("billing.addons.credits")}
            used={current.credits_used_this_month}
            limit={current.monthly_credits}
          />
        </div>
      )}
      {!addon.available ? (
        <p className="mt-3 text-sm text-slate-500">{t("billing.addons.soon")}</p>
      ) : (
        <p className="mt-3 text-sm text-slate-700">
          {t("billing.addons.price", {
            monthly: price(addon.prices.monthly),
            annual: price(addon.prices.annual),
            count: addon.monthly_credits ?? 0,
          })}
        </p>
      )}
      {isAdmin && addon.available && (
        <div className="mt-3 flex flex-wrap items-end gap-3">
          <div className="w-40">
            <Select
              label={t("billing.cycle")}
              value={cycle}
              onChange={(e) => setCycle(e.target.value as AddonCycle)}
            >
              {ADDON_CYCLES.map((value) => (
                <option key={value} value={value}>
                  {t(`site.pricing.cycles.${value}`)}
                </option>
              ))}
            </Select>
          </div>
          <div className="w-56">
            <Select
              label={t("billing.method")}
              value={method}
              onChange={(e) => setMethod(e.target.value as CheckoutMethod)}
            >
              {CHECKOUT_METHODS.map((value) => (
                <option key={value} value={value}>
                  {t(`billing.methods.${value}`)}
                </option>
              ))}
            </Select>
          </div>
          <Button disabled={checkout.isPending} onClick={() => checkout.mutate()}>
            {t(running ? "billing.addons.renew" : "billing.addons.add", {
              amount: price(addon.prices[cycle]),
            })}
          </Button>
          {current?.status === "active" && (
            <Button
              variant="danger"
              disabled={cancel.isPending}
              onClick={() => window.confirm(t("billing.addons.confirmCancel")) && cancel.mutate()}
            >
              {t("billing.addons.cancel")}
            </Button>
          )}
        </div>
      )}
      <div className="mt-2">
        <ErrorText error={checkout.error ?? cancel.error} />
      </div>
    </div>
  );
}

/** Virements et envois mobile money annoncés, en attente de réception. */
function PendingPayments({
  orgId,
  payments,
  instructions,
}: {
  orgId: string;
  payments: Payment[];
  instructions: string;
}) {
  const { t, i18n } = useTranslation();
  const queryClient = useQueryClient();
  const cancel = useMutation({
    mutationFn: (id: string) => billingApi.cancelPayment(orgId, id),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["orgs", orgId, "billing"] }),
  });
  const proForma = useMutation({
    mutationFn: (p: Payment) =>
      download(billingApi.receiptPath(orgId, p.id), `facture-pro-forma-${p.reference}.pdf`),
  });
  if (!payments.length) return null;
  return (
    <Card title={t("billing.pending.title")}>
      <ul className="space-y-3">
        {payments.map((p) => (
          <li key={p.id} className="rounded-lg border border-amber-200 bg-amber-50 p-4 text-sm">
            <p className="font-medium text-amber-900">
              {t("billing.pending.line", {
                amount: formatPrice(p.amount, p.currency, i18n.language),
                method: t(`billing.methods.${p.method}`),
                plan: t(`billing.plans.${p.plan}`),
              })}
            </p>
            <p className="mt-1 text-amber-900">
              {t("billing.pending.reference")}{" "}
              <span className="font-mono font-semibold">{p.reference}</span>
            </p>
            <p className="mt-2 text-slate-700">{instructions}</p>
            <p className="mt-1 text-xs text-slate-500">{t("billing.pending.next")}</p>
            <Button
              variant="ghost"
              className="mt-2"
              disabled={proForma.isPending}
              onClick={() => proForma.mutate(p)}
            >
              {t("invoicing.proForma")}
            </Button>
            <Button
              variant="ghost"
              className="mt-2"
              disabled={cancel.isPending}
              onClick={() =>
                window.confirm(t("billing.pending.confirmCancel")) && cancel.mutate(p.id)
              }
            >
              {t("billing.pending.cancel")}
            </Button>
          </li>
        ))}
      </ul>
      <ErrorText error={cancel.error ?? proForma.error} />
    </Card>
  );
}

function Payments({ orgId, payments }: { orgId: string; payments: Payment[] | undefined }) {
  const { t, i18n } = useTranslation();
  const date = new Intl.DateTimeFormat(i18n.language, { dateStyle: "medium" });
  const receipt = useMutation({
    mutationFn: (p: Payment) =>
      download(billingApi.receiptPath(orgId, p.id), `facture-${p.receipt_number}.pdf`),
  });
  return (
    <Card title={t("billing.payments")}>
      {payments?.length === 0 && (
        <p className="text-sm text-slate-500">{t("billing.noPayments")}</p>
      )}
      {!!payments?.length && (
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-slate-200 text-left text-slate-500">
                <th className="py-2 pr-3 font-medium">{t("billing.date")}</th>
                <th className="py-2 pr-3 font-medium">{t("billing.description")}</th>
                <th className="py-2 pr-3 font-medium">{t("billing.status.label")}</th>
                <th className="py-2 pr-3 text-right font-medium">{t("billing.amount")}</th>
                <th className="py-2 pr-3 font-medium">{t("billing.reference")}</th>
                <th className="py-2" />
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {payments.map((p) => (
                <tr key={p.id}>
                  <td className="py-2 pr-3 whitespace-nowrap">
                    {date.format(new Date(p.paid_at ?? p.created_at))}
                  </td>
                  <td className="py-2 pr-3">
                    {t(`billing.plans.${p.plan}`)} · {t(`site.pricing.cycles.${p.cycle}`)}
                    {p.credits > 0 && ` · ${t("billing.creditsCount", { count: p.credits })}`}
                    <span className="block text-xs text-slate-500">
                      {t(`billing.methods.${p.method}`)}
                    </span>
                  </td>
                  <td className="py-2 pr-3">
                    <Badge tone={PAYMENT_STATUS_TONE[p.status]}>
                      {t(`billing.paymentStatus.${p.status}`)}
                    </Badge>
                  </td>
                  <td className="py-2 pr-3 text-right whitespace-nowrap">
                    {formatPrice(p.amount, p.currency, i18n.language)}
                  </td>
                  <td className="py-2 pr-3 font-mono text-xs text-slate-500">
                    {p.receipt_number ?? p.reference}
                  </td>
                  <td className="py-2 text-right">
                    {p.receipt_number && (
                      <Button
                        variant="ghost"
                        disabled={receipt.isPending}
                        aria-label={t("billing.receiptOf", { number: p.receipt_number })}
                        onClick={() => receipt.mutate(p)}
                      >
                        {t("billing.receipt")}
                      </Button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <ErrorText error={receipt.error} />
    </Card>
  );
}

export function BillingPage() {
  const { t, i18n } = useTranslation();
  const queryClient = useQueryClient();
  const { orgId, role } = useCurrentOrg();
  const isAdmin = permissions.manageOrg(role);
  const { data: catalog } = useQuery(catalogQuery);
  const { data: sub, error } = useQuery(subscriptionQuery(orgId));
  const [cycle, setCycle] = useState<Cycle | null>(null);
  const [plan, setPlan] = useState<string | null>(null);
  const [pack, setPack] = useState<number | null>(null);
  const [method, setMethod] = useState<CheckoutMethod>("online");
  const [message, setMessage] = useState("");
  // Mobile money en ligne : opérateur, numéro, puis paiement en attente de confirmation.
  const [operator, setOperator] = useState<MobileOperator>("mpesa");
  const [phone, setPhone] = useState("");
  const [waiting, setWaiting] = useState<string | null>(null);
  const { data: payments, error: paymentsError } = useQuery({
    ...paymentsQuery(orgId),
    enabled: isAdmin,
  });

  const refresh = async () => {
    await queryClient.invalidateQueries({ queryKey: ["orgs", orgId, "billing"] });
    await queryClient.invalidateQueries({ queryKey: ["me"] });
  };
  const checkout = useMutation({
    mutationFn: (body: CheckoutInput) => billingApi.checkout(orgId, body),
    onSuccess: async (out) => {
      if (
        ["flexpay", "pawapay"].includes(out.payment.provider ?? "") &&
        out.payment.status === "pending"
      ) {
        setWaiting(out.payment.id);
        setMessage(t("billing.momo.confirm"));
        return;
      }
      setMessage(
        out.payment.status === "paid"
          ? t("billing.paid", {
              reference: out.payment.receipt_number ?? out.payment.reference,
              plan: t(`billing.plans.${out.subscription.plan}`),
            })
          : t("billing.pending.announced", { reference: out.payment.reference }),
      );
      await refresh();
    },
  });
  const cancel = useMutation({ mutationFn: () => billingApi.cancel(orgId), onSuccess: refresh });
  // Toutes les 5 secondes pendant 3 minutes : la personne valide sur son téléphone.
  useEffect(() => {
    if (!waiting) return;
    let tries = 0;
    const timer = window.setInterval(async () => {
      tries += 1;
      const out = await billingApi.refreshPayment(orgId, waiting).catch(() => null);
      const state = out?.payment.status;
      if (state === "paid" && out) {
        setMessage(
          t("billing.paid", {
            reference: out.payment.receipt_number ?? out.payment.reference,
            plan: t(`billing.plans.${out.subscription.plan}`),
          }),
        );
      } else if (state === "failed") setMessage(t("billing.momo.failed"));
      else if (tries < 36) return;
      else setMessage(t("billing.momo.later"));
      window.clearInterval(timer);
      setWaiting(null);
      await refresh();
    }, 5000);
    return () => window.clearInterval(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [waiting, orgId]);

  if (!sub || !catalog) return error ? <ErrorText error={error} /> : <p>{t("common.loading")}</p>;

  // Lancement gratuit : aucun prix, aucun paiement ; seuls la formule et l'usage restent.
  if (sub.free_launch) {
    return (
      <>
        <CurrentPlan sub={sub} />
        {isAdmin && <UsageReportCard orgId={orgId} />}
        {isAdmin && <AiUsagePanel orgId={orgId} />}
      </>
    );
  }

  const chosenCycle = cycle ?? sub.cycle;
  const chosenPlan = catalog.plans.find((p) => p.id === (plan ?? sub.plan)) ?? catalog.plans[0];
  const chosenPack = pack ?? catalog.credit_packs[0];
  const amount =
    chosenCycle === "usage"
      ? Number(chosenPlan.prices?.credit ?? 0) * chosenPack
      : (chosenPlan.prices?.[chosenCycle] ?? 0);
  const canCancel = sub.cycle !== "usage" && (sub.status === "active" || sub.status === "trialing");
  // Formule déjà active sur ce cycle : on ne la « choisit » pas une seconde fois, on la prolonge.
  const isCurrent = (planId: string) =>
    planId === sub.plan && chosenCycle === sub.cycle && sub.status === "active";
  const renewing = chosenCycle !== "usage" && isCurrent(chosenPlan.id);
  const momoOnline = method === "mobile_money" && catalog.mobile_money_online;

  const pay = (event: FormEvent) => {
    event.preventDefault();
    setMessage("");
    checkout.mutate({
      plan: chosenPlan.id,
      cycle: chosenCycle,
      method,
      ...(chosenCycle === "usage" ? { pack: chosenPack } : {}),
      ...(momoOnline ? { operator, phone } : {}),
    });
  };

  return (
    <>
      <CurrentPlan sub={sub} />
      {isAdmin && <UsageReportCard orgId={orgId} />}
      {message && (
        <p role="status" className="rounded-md bg-emerald-50 p-3 text-sm text-emerald-800">
          {message}
        </p>
      )}

      {isAdmin && (
        <PendingPayments
          orgId={orgId}
          payments={payments?.filter((p) => p.status === "pending") ?? []}
          instructions={catalog.payment_instructions}
        />
      )}

      {isAdmin ? (
        <Card>
          <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
            <h2 className="text-base font-semibold">{t("billing.change")}</h2>
            <CycleToggle value={chosenCycle} onChange={setCycle} />
          </div>
          <form onSubmit={pay}>
            <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
              {catalog.plans.map((p, index) => (
                <PlanCard
                  key={p.id}
                  plan={p}
                  previous={index > 0 ? catalog.plans[index - 1] : undefined}
                  cycle={chosenCycle}
                  catalog={catalog}
                  selected={p.id === chosenPlan.id}
                  inApp
                  action={
                    <Button
                      type="button"
                      variant={p.id === chosenPlan.id ? "primary" : "ghost"}
                      className="w-full border border-slate-200"
                      aria-pressed={p.id === chosenPlan.id}
                      onClick={() => setPlan(p.id)}
                    >
                      {isCurrent(p.id)
                        ? t("billing.currentPlanButton")
                        : t("site.pricing.choose", { plan: t(`billing.plans.${p.id}`) })}
                    </Button>
                  }
                />
              ))}
            </div>
            <div className="mt-6 flex flex-wrap items-end gap-4 rounded-lg bg-slate-50 p-4">
              {chosenCycle === "usage" && (
                <div className="w-56">
                  <Select
                    label={t("billing.pack")}
                    value={chosenPack}
                    onChange={(e) => setPack(Number(e.target.value))}
                  >
                    {catalog.credit_packs.map((count) => (
                      <option key={count} value={count}>
                        {t("billing.packOption", {
                          count,
                          price: formatPrice(
                            Number(chosenPlan.prices?.credit ?? 0) * count,
                            catalog.currency,
                            i18n.language,
                          ),
                        })}
                      </option>
                    ))}
                  </Select>
                </div>
              )}
              <fieldset className="w-full">
                <legend className="mb-2 text-sm font-medium text-slate-700">
                  {t("billing.method")}
                </legend>
                <div className="flex flex-wrap gap-2">
                  {CHECKOUT_METHODS.map((value) => (
                    <label
                      key={value}
                      className={`flex cursor-pointer items-center gap-2 rounded-md border px-3 py-2 text-sm ${
                        method === value
                          ? "border-brand-600 bg-white text-brand-800"
                          : "border-slate-200 text-slate-700"
                      }`}
                    >
                      <input
                        type="radio"
                        name="method"
                        value={value}
                        checked={method === value}
                        onChange={() => setMethod(value)}
                      />
                      {t(`billing.methods.${value}`)}
                    </label>
                  ))}
                </div>
                {momoOnline && (
                  <div className="mt-3 flex flex-wrap items-end gap-3">
                    <div className="w-52">
                      <Select
                        label={t("billing.momo.operator")}
                        value={operator}
                        onChange={(e) => setOperator(e.target.value as MobileOperator)}
                      >
                        <option value="mpesa">M-Pesa (Vodacom)</option>
                        <option value="airtel">Airtel Money</option>
                        <option value="orange">Orange Money</option>
                      </Select>
                    </div>
                    <div className="w-56">
                      <Field
                        label={t("billing.momo.phone")}
                        type="tel"
                        inputMode="tel"
                        placeholder="+243 81 234 5678"
                        value={phone}
                        required
                        onChange={(e) => setPhone(e.target.value)}
                      />
                    </div>
                  </div>
                )}
              </fieldset>
              <Button type="submit" disabled={checkout.isPending || !!waiting}>
                {t(
                  renewing
                    ? "billing.renewEarly"
                    : method === "online" || momoOnline
                      ? "billing.pay"
                      : "billing.announce",
                  { amount: formatPrice(amount, catalog.currency, i18n.language) },
                )}
              </Button>
              <p className="flex-1 text-xs text-slate-500">
                {renewing && `${t("billing.renewEarlyHint")} `}
                {method === "online"
                  ? t("billing.simulated")
                  : momoOnline
                    ? t("billing.momo.hint")
                    : t("billing.offlineHint")}
              </p>
            </div>
            <div className="mt-3">
              <ErrorText error={checkout.error} />
            </div>
          </form>
          {canCancel && !sub.cancel_at_period_end && (
            <div className="mt-4 border-t border-slate-100 pt-4">
              <Button
                variant="danger"
                disabled={cancel.isPending}
                onClick={() => window.confirm(t("billing.confirmCancel")) && cancel.mutate()}
              >
                {t("billing.cancel")}
              </Button>
              <ErrorText error={cancel.error} />
            </div>
          )}
        </Card>
      ) : (
        <Card>
          <p className="text-sm text-slate-600">{t("billing.adminOnly")}</p>
        </Card>
      )}

      {catalog.addons.length > 0 && (
        <div id="options" className="scroll-mt-24">
          <Card>
            <h2 className="text-base font-semibold">{t("billing.addons.title")}</h2>
            <p className="mt-1 mb-4 text-sm text-slate-600">{t("billing.addons.intro")}</p>
            <div className="grid gap-4">
              {catalog.addons.map((addon) => (
                <AddonCard
                  key={addon.id}
                  orgId={orgId}
                  addon={addon}
                  catalog={catalog}
                  sub={sub}
                  isAdmin={isAdmin}
                  onDone={async (text) => {
                    setMessage(text);
                    await refresh();
                  }}
                />
              ))}
            </div>
          </Card>
        </div>
      )}

      {isAdmin && (
        <>
          <ErrorText error={paymentsError} />
          <Payments orgId={orgId} payments={payments} />
          <InvoiceDetails orgId={orgId} />
        </>
      )}
      {isAdmin && <AiUsagePanel orgId={orgId} />}
    </>
  );
}

/** Coordonnées de l'organisation imprimées dans le bloc « Client » de ses factures. */
function InvoiceDetails({ orgId }: { orgId: string }) {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const key = ["orgs", orgId, "billing", "invoice-details"];
  const { org } = useCurrentOrg();
  const query = useQuery({ queryKey: key, queryFn: () => invoicingApi.details(orgId) });
  const [values, setValues] = useState<Values | null>(null);
  const [saved, setSaved] = useState(false);
  const save = useMutation({
    mutationFn: (body: Values) =>
      invoicingApi.updateDetails(orgId, fromValues<InvoiceCustomer>(body)),
    onSuccess: (data) => {
      queryClient.setQueryData(key, data);
      setSaved(true);
    },
  });
  if (!query.data) return <ErrorText error={query.error} />;
  const current = values ?? toValues(query.data);
  const submit = (event: FormEvent) => {
    event.preventDefault();
    setSaved(false);
    save.mutate(current);
  };
  return (
    <Card title={t("invoicing.details.title")}>
      <p className="mb-4 text-sm text-slate-600">{t("invoicing.details.intro")}</p>
      <form onSubmit={submit} className="space-y-4">
        <CustomerFields values={current} namePlaceholder={org?.name} onChange={setValues} />
        <div className="flex flex-wrap items-center gap-3">
          <Button type="submit" disabled={save.isPending}>
            {t("common.save")}
          </Button>
          {saved && (
            <p role="status" className="text-sm text-emerald-700">
              {t("invoicing.saved")}
            </p>
          )}
          <ErrorText error={save.error} />
        </div>
      </form>
    </Card>
  );
}
