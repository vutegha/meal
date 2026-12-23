import { useTranslation } from "react-i18next";

import { discard, type PendingAction } from "@/lib/outbox";

/** Saisie gardée sur l'appareil : elle attend le réseau, ou le serveur l'a refusée. */
export function WaitingNote({ action }: { action: PendingAction | undefined }) {
  const { t } = useTranslation();
  if (!action) return null;
  if (!action.error)
    return (
      <p role="status" className="mt-1 text-xs font-medium text-mango-700">
        {t("outbox.waiting")}
      </p>
    );
  return (
    <p role="alert" className="mt-1 text-xs text-red-700">
      {action.error}{" "}
      <button
        type="button"
        className="underline"
        onClick={() => void discard("actions", action.client_uuid)}
      >
        {t("execution.discard")}
      </button>
    </p>
  );
}
