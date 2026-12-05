import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";
import { useTranslation } from "react-i18next";

import { Button, Card, ErrorText, Field } from "@/components/ui";
import { type AdminAddon, adminApi } from "@/lib/billing";

/** Prix et crédits des options (Rédaction de projets) : ils s'appliquent aux prochains achats. */
export function AddonPricesCard() {
  const { t } = useTranslation();
  const addons = useQuery({ queryKey: ["admin", "addons"], queryFn: adminApi.addons });
  if (!addons.data) return <ErrorText error={addons.error} />;
  return (
    <Card title={t("admin.addons.title")}>
      <p className="-mt-1 mb-4 text-sm text-slate-600">{t("admin.addons.intro")}</p>
      <div className="space-y-4">
        {addons.data.map((addon) => (
          <AddonPricesForm key={addon.id} addon={addon} />
        ))}
      </div>
    </Card>
  );
}

const text = (value: string | number | null | undefined) =>
  value === null || value === undefined ? "" : String(value);

function AddonPricesForm({ addon }: { addon: AdminAddon }) {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const [monthly, setMonthly] = useState(text(addon.monthly));
  const [annual, setAnnual] = useState(text(addon.annual));
  const [credits, setCredits] = useState(text(addon.monthly_credits));
  const [saved, setSaved] = useState(false);
  const save = useMutation({
    mutationFn: () =>
      adminApi.updateAddon(addon.id, {
        monthly: monthly.trim() || null,
        annual: annual.trim() || null,
        monthly_credits: credits.trim() ? Number(credits) : null,
      }),
    onSuccess: async () => {
      setSaved(true);
      await queryClient.invalidateQueries({ queryKey: ["admin", "addons"] });
      await queryClient.invalidateQueries({ queryKey: ["billing"] });
    },
  });
  const submit = (event: FormEvent) => {
    event.preventDefault();
    setSaved(false);
    save.mutate();
  };
  const d = addon.defaults;
  const defaults =
    d.monthly === null && d.annual === null && d.monthly_credits === null
      ? t("admin.addons.noDefaults")
      : t("admin.addons.defaults", {
          monthly: text(d.monthly) || "—",
          annual: text(d.annual) || "—",
          credits: text(d.monthly_credits) || "—",
        });
  return (
    <form onSubmit={submit} className="rounded-lg border border-slate-200 p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-sm font-semibold text-slate-900">
          {t(`billing.addons.names.${addon.id}`)}
        </h3>
        <span
          className={
            addon.available
              ? "rounded-full bg-brand-50 px-2 py-0.5 text-xs font-medium text-brand-800"
              : "rounded-full bg-mango-50 px-2 py-0.5 text-xs font-medium text-mango-700"
          }
        >
          {t(addon.available ? "admin.addons.onSale" : "admin.addons.notOnSale")}
        </span>
      </div>
      <div className="mt-3 grid gap-3 sm:grid-cols-3">
        <Field
          label={t("admin.addons.monthly")}
          type="number"
          min={0}
          step="0.01"
          value={monthly}
          onChange={(e) => setMonthly(e.target.value)}
        />
        <Field
          label={t("admin.addons.annual")}
          type="number"
          min={0}
          step="0.01"
          value={annual}
          onChange={(e) => setAnnual(e.target.value)}
        />
        <Field
          label={t("admin.addons.credits")}
          type="number"
          min={0}
          step="1"
          value={credits}
          onChange={(e) => setCredits(e.target.value)}
        />
      </div>
      <p className="mt-2 text-xs text-slate-500">
        {t("admin.addons.hint")} {defaults}
      </p>
      <ErrorText error={save.error} />
      <div className="mt-3 flex items-center gap-3">
        <Button type="submit" disabled={save.isPending}>
          {t("common.save")}
        </Button>
        {saved && (
          <span role="status" className="text-sm text-brand-800">
            {t("admin.addons.saved")}
          </span>
        )}
      </div>
    </form>
  );
}
