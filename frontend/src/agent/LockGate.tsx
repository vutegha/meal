import { type ReactNode, useCallback, useEffect, useState } from "react";
import { useTranslation } from "react-i18next";

import { Icon } from "@/components/icons";
import { Logo } from "@/components/Logo";
import { Button } from "@/components/ui";

import { onLongAbsence, unlock } from "./lock";

/**
 * Verrouille l'application avec le téléphone, au démarrage et après une absence. L'écran en
 * cours reste ouvert dessous : une saisie commencée se retrouve après le déverrouillage.
 */
export function LockGate({ locked: start, children }: { locked: boolean; children: ReactNode }) {
  const { t } = useTranslation();
  const [locked, setLocked] = useState(start);
  // Rien ne s'affiche avant le premier déverrouillage.
  const [opened, setOpened] = useState(!start);
  const [failed, setFailed] = useState(false);

  const ask = useCallback(async () => {
    setFailed(false);
    if (await unlock({ title: "Trasséo Agent", reason: t("agent.lock.reason") })) {
      setOpened(true);
      setLocked(false);
    } else setFailed(true);
  }, [t]);

  useEffect(() => onLongAbsence(() => setLocked(true)), []);
  useEffect(() => {
    // Le téléphone affiche sa propre demande par-dessus l'écran verrouillé.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    if (locked) void ask();
  }, [locked, ask]);

  return (
    <>
      {opened && <div inert={locked}>{children}</div>}
      {locked && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label={t("agent.lock.title")}
          className="fixed inset-0 z-[100] flex flex-col items-center justify-center gap-5 bg-white px-8 text-center"
        >
          <Logo className="text-2xl" />
          <p className="flex items-center gap-2 text-sm text-slate-600">
            <Icon name="shield" className="size-5" />
            {t("agent.lock.title")}
          </p>
          {failed && (
            <p role="alert" className="text-sm text-red-700">
              {t("agent.lock.failed")}
            </p>
          )}
          <Button onClick={() => void ask()}>{t("agent.lock.unlock")}</Button>
        </div>
      )}
    </>
  );
}
