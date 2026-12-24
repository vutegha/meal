import { useTranslation } from "react-i18next";

import type { ExpectedDocument } from "@/lib/api";

/** Dans la liste des exécutions : ce qui manque encore, même quand l'activité est réalisée. */
export function DocumentsBadge({ documents }: { documents: ExpectedDocument[] }) {
  const { t } = useTranslation();
  const expected = documents.filter((d) => d.expected);
  const missing = expected.filter((d) => d.state === "missing");
  const toValidate = expected.some((d) => d.state === "to_validate");
  if (!missing.length && !toValidate) return null;
  return (
    <span
      className={`rounded px-1.5 py-0.5 text-xs font-medium ${
        missing.length ? "bg-amber-100 text-amber-900" : "bg-sky-100 text-sky-900"
      }`}
      title={missing.map((d) => t(`expectedDocs.keys.${d.key}`)).join(", ")}
    >
      {missing.length
        ? t("expectedDocs.missingCount", { count: missing.length })
        : t("expectedDocs.reportToValidate")}
    </span>
  );
}
