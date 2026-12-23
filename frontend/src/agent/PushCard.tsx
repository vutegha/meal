import { useMutation } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { Icon } from "@/components/icons";
import { Button, Card, ErrorText } from "@/components/ui";

import { disablePush, enablePush, pushAvailable, pushChoice, setPushChoice } from "./push";

/** « Moi » : notifications de ce téléphone. */
export function PushCard() {
  const { t } = useTranslation();
  const [on, setOn] = useState(() => pushChoice() === "on");
  const enable = useMutation({ mutationFn: enablePush, onSuccess: (r) => setOn(r === "on") });
  const disable = useMutation({ mutationFn: disablePush, onSuccess: () => setOn(false) });
  if (!pushAvailable) return null;
  const problem = enable.error ? "failed" : enable.data === "on" ? null : enable.data;
  return (
    <Card title={t("agent.push.title")}>
      <p className="text-sm text-slate-600">{t(on ? "agent.push.on" : "agent.push.text")}</p>
      {problem && (
        <p role="alert" className="mt-2 text-sm text-red-700">
          {t(`agent.push.${problem}`)}
        </p>
      )}
      <ErrorText error={disable.error} />
      <Button
        className="mt-3"
        variant={on ? "outline" : "primary"}
        disabled={enable.isPending || disable.isPending}
        onClick={() => (on ? disable.mutate() : enable.mutate())}
      >
        {t(on ? "agent.push.off" : "agent.push.enable")}
      </Button>
    </Card>
  );
}

/** Proposé une fois, en haut du premier écran, avant la demande du téléphone. */
export function PushInvite() {
  const { t } = useTranslation();
  const [shown, setShown] = useState(() => pushAvailable && pushChoice() === null);
  const enable = useMutation({
    mutationFn: enablePush,
    onSettled: (result) => {
      // Refus ou échec : « Moi » permet d'y revenir.
      if (result !== "on") setPushChoice("off");
      setShown(false);
    },
  });
  if (!shown) return null;
  return (
    <div className="flex gap-3 rounded-xl border border-brand-100 bg-brand-50 p-4 text-sm">
      <Icon name="inbox" className="size-5 shrink-0 text-brand-700" />
      <div className="space-y-3">
        <p className="text-slate-800">{t("agent.push.text")}</p>
        <div className="flex gap-2">
          <Button size="sm" disabled={enable.isPending} onClick={() => enable.mutate()}>
            {t("agent.push.enable")}
          </Button>
          <Button
            size="sm"
            variant="ghost"
            onClick={() => {
              setPushChoice("off");
              setShown(false);
            }}
          >
            {t("agent.push.later")}
          </Button>
        </div>
      </div>
    </div>
  );
}
