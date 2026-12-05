import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { ErrorText, Pager as BasePager, Select } from "@/components/ui";
import { adminAuditQuery } from "@/lib/queries";

import { BackOfficeTitle } from "./BackOfficeLayout";
import { JournalList } from "./JournalList";

const PAGE = 50;
const FAMILIES = [
  "subscription.",
  "payment.",
  "organization.",
  "user.",
  "invoicing.",
  "messaging.",
  "service_request.",
  "showcase.",
  "platform_admin.",
] as const;

/** Journal de la plateforme : chaque geste de l'équipe, qui l'a fait et quand. */
export function JournalPage() {
  const { t } = useTranslation();
  const [action, setAction] = useState("");
  const [offset, setOffset] = useState(0);
  const list = useQuery({
    ...adminAuditQuery({ ...(action ? { action } : {}), limit: PAGE, offset }),
    placeholderData: keepPreviousData,
  });
  const total = list.data?.total ?? 0;

  return (
    <>
      <BackOfficeTitle
        title={t("backoffice.nav.journal")}
        subtitle={t("backoffice.journal.intro")}
      />
      <div className="flex flex-wrap items-end gap-3">
        <Select
          label={t("backoffice.journal.family")}
          value={action}
          onChange={(e) => {
            setAction(e.target.value);
            setOffset(0);
          }}
        >
          <option value="">{t("admin.all")}</option>
          {FAMILIES.map((f) => (
            <option key={f} value={f}>
              {t(`backoffice.journal.families.${f.slice(0, -1)}`)}
            </option>
          ))}
        </Select>
      </div>
      <ErrorText error={list.error} />
      <section className="overflow-hidden rounded-xl border border-slate-200 bg-white">
        {list.data && <JournalList items={list.data.items} />}
      </section>
      <Pager offset={offset} total={total} page={PAGE} onChange={setOffset} />
    </>
  );
}

/** Pagination du back-office, sur le composant commun. */
export function Pager({
  offset,
  total,
  page,
  onChange,
}: {
  offset: number;
  total: number;
  page: number;
  onChange: (offset: number) => void;
}) {
  const { t } = useTranslation();
  return (
    <BasePager
      total={total}
      offset={offset}
      limit={page}
      onChange={onChange}
      labels={{
        range: t("backoffice.pager.range", {
          from: Math.min(offset + 1, total),
          to: Math.min(offset + page, total),
          total,
        }),
        previous: t("backoffice.pager.previous"),
        next: t("backoffice.pager.next"),
      }}
    />
  );
}
