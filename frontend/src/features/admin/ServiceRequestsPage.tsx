import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { Button, ErrorText } from "@/components/ui";
import { NativeSelect, Textarea } from "@/components/ui/input";
import {
  REQUEST_STATUSES,
  type RequestStatus,
  type ServiceRequest,
  servicesApi,
} from "@/lib/services";
import { cn } from "@/lib/utils";

import { BackOfficeTitle } from "./BackOfficeLayout";

const KEY = ["admin", "service-requests"];

/** Demandes de devis reçues par la page Services du site public. */
export function ServiceRequestsPage() {
  const { t } = useTranslation();
  const [filter, setFilter] = useState<RequestStatus | undefined>();
  const list = useQuery({ queryKey: [...KEY, filter], queryFn: () => servicesApi.list(filter) });
  const counts = list.data?.counts ?? {};
  const total = Object.values(counts).reduce((a, b) => a + b, 0);

  return (
    <>
      <BackOfficeTitle
        title={t("backoffice.nav.requests")}
        subtitle={t("backoffice.requests.intro")}
      />
      <div role="tablist" className="flex flex-wrap gap-2">
        {([undefined, ...REQUEST_STATUSES] as const).map((status) => (
          <button
            key={status ?? "all"}
            type="button"
            role="tab"
            aria-selected={filter === status}
            onClick={() => setFilter(status)}
            className={cn(
              "rounded-full border px-3 py-1 text-sm",
              filter === status
                ? "border-ink bg-ink text-white"
                : "border-slate-300 bg-white text-slate-700 hover:bg-slate-50",
            )}
          >
            {t(`backoffice.requests.status.${status ?? "all"}`)} (
            {status ? (counts[status] ?? 0) : total})
          </button>
        ))}
      </div>
      <ErrorText error={list.error} />
      {list.data && list.data.items.length === 0 && (
        <p className="rounded-lg border border-dashed border-slate-300 bg-white p-6 text-center text-sm text-slate-500">
          {t("backoffice.requests.empty")}
        </p>
      )}
      <div className="space-y-4">
        {list.data?.items.map((item) => (
          <RequestCard key={item.id} item={item} />
        ))}
      </div>
    </>
  );
}

function RequestCard({ item }: { item: ServiceRequest }) {
  const { t, i18n } = useTranslation();
  const queryClient = useQueryClient();
  const [note, setNote] = useState(item.note);
  const [confirming, setConfirming] = useState(false);
  const refresh = () => queryClient.invalidateQueries({ queryKey: KEY });
  const update = useMutation({
    mutationFn: (body: { status?: RequestStatus; note?: string }) =>
      servicesApi.update(item.id, body),
    onSuccess: refresh,
  });
  const remove = useMutation({ mutationFn: () => servicesApi.remove(item.id), onSuccess: refresh });
  const date = new Date(item.created_at).toLocaleString(i18n.language, {
    dateStyle: "medium",
    timeStyle: "short",
  });
  const subject = encodeURIComponent(`Trasséo : ${t(`site.services.items.${item.service}.title`)}`);

  return (
    <article className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <p className="text-xs font-semibold tracking-wide text-brand-700 uppercase">
            {t(`site.services.items.${item.service}.title`)}
          </p>
          <h2 className="mt-1 text-lg font-semibold text-slate-900">
            {item.full_name}
            {item.organization && (
              <span className="font-normal text-slate-500"> · {item.organization}</span>
            )}
          </h2>
          <p className="mt-1 text-sm text-slate-600">
            <a href={`mailto:${item.email}`} className="text-brand-700 hover:underline">
              {item.email}
            </a>
            {item.phone && <> · {item.phone}</>}
            {item.country && <> · {item.country}</>}
            {" · "}
            {item.language.toUpperCase()}
          </p>
        </div>
        <div className="flex items-center gap-2">
          <NativeSelect
            aria-label={t("backoffice.requests.statusLabel")}
            value={item.status}
            onChange={(e) => update.mutate({ status: e.target.value as RequestStatus })}
            className="w-auto"
          >
            {REQUEST_STATUSES.map((s) => (
              <option key={s} value={s}>
                {t(`backoffice.requests.status.${s}`)}
              </option>
            ))}
          </NativeSelect>
        </div>
      </div>
      <p className="mt-3 text-xs text-slate-500">{t("backoffice.requests.received", { date })}</p>
      <p className="mt-2 text-sm whitespace-pre-line text-slate-800">{item.message}</p>
      <div className="mt-4 space-y-2">
        <label className="text-xs font-semibold text-slate-600" htmlFor={`note-${item.id}`}>
          {t("backoffice.requests.note")}
        </label>
        <Textarea
          id={`note-${item.id}`}
          rows={2}
          placeholder={t("backoffice.requests.notePlaceholder")}
          value={note}
          onChange={(e) => setNote(e.target.value)}
        />
      </div>
      <ErrorText error={update.error ?? remove.error} />
      <div className="mt-3 flex flex-wrap gap-2">
        <Button
          type="button"
          disabled={note === item.note || update.isPending}
          onClick={() => update.mutate({ note })}
        >
          {t("backoffice.requests.save")}
        </Button>
        <a
          href={`mailto:${item.email}?subject=${subject}`}
          className="inline-flex items-center rounded-md border border-slate-300 px-3 py-2 text-sm text-slate-700 hover:bg-slate-50"
        >
          {t("backoffice.requests.reply")}
        </a>
        {confirming ? (
          <span className="flex flex-wrap items-center gap-2 text-sm text-red-800">
            {t("backoffice.requests.deleteConfirm")}
            <Button type="button" variant="danger" onClick={() => remove.mutate()}>
              {t("backoffice.requests.delete")}
            </Button>
            <Button type="button" variant="ghost" onClick={() => setConfirming(false)}>
              {t("common.cancel")}
            </Button>
          </span>
        ) : (
          <Button type="button" variant="ghost" onClick={() => setConfirming(true)}>
            {t("backoffice.requests.delete")}
          </Button>
        )}
      </div>
    </article>
  );
}
