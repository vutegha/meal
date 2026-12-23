import { useTranslation } from "react-i18next";

import { Button } from "@/components/ui";

/** Le coffre du téléphone n'a pas répondu : rien n'est effacé, on réessaie. */
export function BootError({ onRetry }: { onRetry: () => void }) {
  const { t } = useTranslation();
  return (
    <div className="flex min-h-screen flex-col items-center justify-center gap-4 px-8 text-center">
      <h1 className="text-lg font-semibold text-slate-900">{t("agent.boot.title")}</h1>
      <p className="text-sm text-slate-600">{t("agent.boot.text")}</p>
      <Button onClick={onRetry}>{t("agent.boot.retry")}</Button>
    </div>
  );
}
