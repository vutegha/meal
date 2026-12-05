import { useQuery } from "@tanstack/react-query";
import { useRouterState } from "@tanstack/react-router";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { demoQuery } from "@/lib/demo";
import { tokenStore } from "@/lib/tokens";

/** Pastille « Démo » affichée sur toute l'instance de démonstration, une fois connecté : les
 * données sont fictives et remises à zéro chaque nuit. Repliable, sans toucher aux gabarits. */
export function DemoBanner() {
  const { t } = useTranslation();
  const info = useQuery(demoQuery).data;
  const [open, setOpen] = useState(true);
  // Relu à chaque changement de page : la pastille apparaît dès la connexion.
  const path = useRouterState({ select: (state) => state.location.pathname });
  if (!info?.enabled || !tokenStore.get() || path === "/login") return null;
  const hour = info.reset_hour_utc ?? 3;
  const local = new Date();
  local.setUTCHours(hour, 0, 0, 0);
  const time = local.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  return (
    <div
      role="status"
      className="fixed bottom-20 left-3 z-50 max-w-[calc(100vw-1.5rem)] md:bottom-4 md:left-auto md:right-4"
    >
      {open ? (
        <div className="flex items-start gap-3 rounded-xl border border-mango-300 bg-mango-50 px-4 py-3 text-sm text-ink shadow-lg sm:max-w-sm">
          <span className="mt-0.5 rounded-md bg-mango-500 px-1.5 py-0.5 text-xs font-bold tracking-wide uppercase">
            {t("demo.badge")}
          </span>
          <div className="space-y-1">
            <p className="font-medium">{t("demo.bannerTitle")}</p>
            <p className="text-slate-700">{t("demo.bannerText", { time })}</p>
          </div>
          <button
            type="button"
            onClick={() => setOpen(false)}
            className="-mt-1 -mr-1 rounded-md px-1.5 text-lg leading-none text-slate-500 hover:bg-mango-100 hover:text-ink"
            aria-label={t("demo.hide")}
          >
            ×
          </button>
        </div>
      ) : (
        <button
          type="button"
          onClick={() => setOpen(true)}
          className="rounded-full bg-mango-500 px-3 py-1 text-xs font-bold tracking-wide text-ink uppercase shadow-lg hover:bg-mango-300"
        >
          {t("demo.badge")}
        </button>
      )}
    </div>
  );
}
