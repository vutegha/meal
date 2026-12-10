import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { Button, ErrorText, Field, Select } from "@/components/ui";
import { indicatorLibraryApi, type LibraryIndicator } from "@/lib/api";

/**
 * Bibliothèque d'indicateurs : standards (Sphère, ODD, CHS, clusters) et indicateurs de
 * l'organisation. « Utiliser » remplit le formulaire d'ajout ; le code commun est gardé pour
 * que le portefeuille additionne les projets qui suivent le même indicateur.
 */
export function IndicatorLibrary({
  orgId,
  onPick,
  onClose,
}: {
  orgId: string;
  onPick: (item: LibraryIndicator) => void;
  onClose: () => void;
}) {
  const { t, i18n } = useTranslation();
  const [q, setQ] = useState("");
  const [sector, setSector] = useState("");
  const library = useQuery({
    queryKey: ["orgs", orgId, "indicator-library", q, sector, i18n.language],
    queryFn: () => indicatorLibraryApi.list(orgId, { q, sector, lang: i18n.language }),
    placeholderData: (previous) => previous,
  });
  const sectors = library.data?.sectors ?? [];
  const sectorName = new Map(sectors.map((s) => [s.key, s.label]));
  const items = library.data?.items ?? [];

  return (
    <section
      aria-label={t("library.title")}
      className="rounded-xl border border-brand-200 bg-brand-50/40 p-4"
    >
      <div className="flex items-start justify-between gap-3">
        <div>
          <h3 className="text-sm font-semibold text-slate-900">{t("library.title")}</h3>
          <p className="mt-0.5 max-w-2xl text-xs text-slate-500">{t("library.help")}</p>
        </div>
        <Button size="sm" variant="ghost" onClick={onClose}>
          {t("library.close")}
        </Button>
      </div>
      <div className="mt-3 grid gap-3 sm:grid-cols-[1fr_16rem]">
        <Field
          label={t("library.search")}
          type="search"
          placeholder={t("library.searchPlaceholder")}
          value={q}
          onChange={(e) => setQ(e.target.value)}
        />
        <Select
          label={t("library.sector")}
          value={sector}
          onChange={(e) => setSector(e.target.value)}
        >
          <option value="">{t("library.allSectors")}</option>
          {sectors.map((s) => (
            <option key={s.key} value={s.key}>
              {s.label}
            </option>
          ))}
        </Select>
      </div>
      <ul className="mt-3 max-h-[28rem] divide-y divide-slate-100 overflow-y-auto rounded-lg border border-slate-200 bg-white">
        {items.map((item) => (
          <li key={item.id} className="flex items-start gap-3 p-3">
            <div className="min-w-0 flex-1">
              <p className="text-sm font-medium text-slate-900">{item.name}</p>
              <p className="mt-0.5 text-xs text-slate-500">
                <code className="text-slate-700">{item.code}</code> ·{" "}
                {sectorName.get(item.sector) ?? item.sector} ·{" "}
                {item.origin === "organization" ? t("library.ours") : item.source} · {item.unit}
              </p>
              {item.reference && <p className="mt-1 text-xs text-slate-600">{item.reference}</p>}
              {item.used_in > 0 && (
                <p className="mt-1 text-xs text-brand-700">
                  {t("library.usedIn", { count: item.used_in })}
                </p>
              )}
            </div>
            <Button size="sm" variant="outline" onClick={() => onPick(item)}>
              {t("library.use")}
            </Button>
          </li>
        ))}
        {!items.length && !library.isLoading && (
          <li className="p-3 text-sm text-slate-500">{t("library.none")}</li>
        )}
      </ul>
      <ErrorText error={library.error} />
    </section>
  );
}
