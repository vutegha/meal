import { useMutation, useQuery } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";

import { Icon } from "@/components/icons";
import { Button, ErrorText } from "@/components/ui";
import { chatApi, REPORT_REASONS, type ReportReason } from "@/lib/api";
import { chatBlocksQuery, chatReportsQuery } from "@/lib/queries";

/** « ⋯ » d'un message d'une autre personne : le signaler, ou bloquer son auteur. */
export function MessageMenu({
  reported,
  name,
  onReport,
  onBlock,
}: {
  reported: boolean;
  name: string;
  onReport: (reason: ReportReason) => void;
  /** Absent : l'auteur a quitté la plateforme. */
  onBlock?: () => void;
}) {
  const { t } = useTranslation();
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    box.current?.scrollIntoView?.({ block: "nearest" });
    const close = (event: Event) => {
      if (event instanceof KeyboardEvent ? event.key === "Escape" : !inside(event)) setOpen(false);
    };
    const inside = (event: Event) => box.current?.parentElement?.contains(event.target as Node);
    document.addEventListener("pointerdown", close);
    document.addEventListener("keydown", close);
    return () => {
      document.removeEventListener("pointerdown", close);
      document.removeEventListener("keydown", close);
    };
  }, [open]);
  const item = "block w-full rounded px-3 py-2 text-left text-sm text-slate-800 hover:bg-slate-100";
  return (
    <div className="relative shrink-0">
      <button
        type="button"
        aria-label={t("chat.more", { name })}
        aria-expanded={open}
        onClick={() => setOpen(!open)}
        className="rounded px-1.5 py-1 text-base leading-none text-slate-400 hover:text-slate-700 focus-visible:opacity-100 pointer-fine:opacity-0 pointer-fine:group-hover:opacity-100 pointer-fine:focus-visible:opacity-100 pointer-fine:aria-expanded:opacity-100"
      >
        <span aria-hidden="true">⋯</span>
      </button>
      {open && (
        <div
          ref={box}
          className="absolute top-full right-0 z-20 w-60 rounded-lg border border-slate-200 bg-white p-1 shadow-lg"
        >
          {reported ? (
            <p className="px-3 py-2 text-sm text-slate-600">{t("chat.reported")}</p>
          ) : (
            <>
              <p className="px-3 pt-2 pb-1 text-xs font-semibold text-slate-500">
                {t("chat.reportTitle")}
              </p>
              {REPORT_REASONS.map((reason) => (
                <button
                  key={reason}
                  type="button"
                  className={item}
                  onClick={() => {
                    setOpen(false);
                    onReport(reason);
                  }}
                >
                  {t(`chat.reasons.${reason}`)}
                </button>
              ))}
            </>
          )}
          {onBlock && (
            <button
              type="button"
              className={`${item} border-t border-slate-100 text-red-700`}
              onClick={() => {
                setOpen(false);
                onBlock();
              }}
            >
              {t("chat.block", { name })}
            </button>
          )}
        </div>
      )}
    </div>
  );
}

/** Personnes bloquées par la personne connectée, à débloquer. */
export function BlockedPeople({ orgId, onChange }: { orgId: string; onChange: () => unknown }) {
  const { t } = useTranslation();
  const people = useQuery(chatBlocksQuery(orgId)).data ?? [];
  const unblock = useMutation({
    mutationFn: (userId: string) => chatApi.unblock(orgId, userId),
    onSuccess: onChange,
  });
  if (people.length === 0) return null;
  return (
    <details className="mt-1 text-xs text-slate-600">
      <summary className="cursor-pointer">{t("chat.blocked", { count: people.length })}</summary>
      <ul>
        {people.map((p) => (
          <li key={p.user_id} className="flex items-center justify-between gap-2">
            {p.full_name}
            <Button
              size="sm"
              variant="ghost"
              disabled={unblock.isPending}
              onClick={() => unblock.mutate(p.user_id)}
            >
              {t("chat.unblock")}
            </Button>
          </li>
        ))}
      </ul>
    </details>
  );
}

/** Messages signalés par des membres : l'administrateur les garde ou les supprime. */
export function ReportedMessages({ orgId, onChange }: { orgId: string; onChange: () => unknown }) {
  const { t } = useTranslation();
  const reports = useQuery(chatReportsQuery(orgId)).data ?? [];
  const decide = useMutation({
    mutationFn: ({ id, keep }: { id: string; keep: boolean }) =>
      keep ? chatApi.dismissReports(orgId, id) : chatApi.remove(orgId, id),
    onSuccess: onChange,
  });
  if (reports.length === 0) return null;
  return (
    <details open className="mt-2 rounded-lg border border-red-200 bg-red-50 p-3 text-sm">
      <summary className="cursor-pointer font-medium text-red-900">
        <Icon name="shield" className="mr-1 inline size-4" />
        {t("chat.toReview", { count: reports.length })}
      </summary>
      <ul className="max-h-60 divide-y divide-red-100 overflow-y-auto">
        {reports.map(({ message, reasons }) => (
          <li key={message.id} className="space-y-1 py-2">
            <p className="text-xs text-slate-600">
              {message.author_name ?? t("comments.formerMember")} ·{" "}
              {[...new Set(reasons)].map((r) => t(`chat.reasons.${r}`)).join(", ")}
            </p>
            <p className="break-words whitespace-pre-wrap text-slate-900">{message.body}</p>
            <div className="flex gap-2">
              <Button
                size="sm"
                variant="outline"
                disabled={decide.isPending}
                onClick={() => decide.mutate({ id: message.id, keep: true })}
              >
                {t("chat.keep")}
              </Button>
              <Button
                size="sm"
                variant="danger"
                disabled={decide.isPending}
                onClick={() => {
                  if (window.confirm(t("chat.deleteConfirm")))
                    decide.mutate({ id: message.id, keep: false });
                }}
              >
                {t("chat.delete")}
              </Button>
            </div>
          </li>
        ))}
      </ul>
      <ErrorText error={decide.error} />
    </details>
  );
}
