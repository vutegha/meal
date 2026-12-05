import { useMutation } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";

import { Button, ErrorText } from "@/components/ui";
import { api } from "@/lib/api";

/** Envoie un code à 6 chiffres à l'adresse du compte, pour confirmer un geste sensible. */
export function EmailCodeButton({ label }: { label?: string }) {
  const { t } = useTranslation();
  const send = useMutation({ mutationFn: api.emailCode });
  return (
    <div className="space-y-1">
      <Button
        type="button"
        variant="outline"
        disabled={send.isPending}
        onClick={() => send.mutate()}
      >
        {label ?? t("account.emailCodeSend")}
      </Button>
      {send.data && (
        <p role="status" className="text-xs text-sky-800">
          {t("auth.emailCodeSent", { email: send.data.email_hint })}
        </p>
      )}
      <ErrorText error={send.error} />
    </div>
  );
}
