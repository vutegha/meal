import { ErrorComponent, type ErrorComponentProps } from "@tanstack/react-router";
import { useEffect } from "react";

import { translate } from "@/i18n";
import { isStaleChunkError, reloadForNewVersion } from "@/lib/staleChunks";

/** Erreur d'affichage : une page d'une ancienne version du site se recharge d'elle-même. */
export function AppError({ error }: ErrorComponentProps) {
  const stale = isStaleChunkError(error);
  useEffect(() => {
    if (stale) reloadForNewVersion();
  }, [stale]);
  if (stale)
    return (
      <p role="status" className="p-6 text-sm text-slate-600">
        {translate("common.newVersion")}
      </p>
    );
  return <ErrorComponent error={error} />;
}
