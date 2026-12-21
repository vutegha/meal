import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { Badge, Button, Card, ErrorText } from "@/components/ui";
import { adminApi } from "@/lib/billing";

/** Lancement gratuit : un seul réglage masque prix et paiements partout et ouvre toutes les
 * fonctions. Le couper rétablit les prix du catalogue et la formule de chaque espace. */
export function LaunchCard() {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const launch = useQuery({ queryKey: ["admin", "launch"], queryFn: adminApi.launch });
  const [saved, setSaved] = useState(false);
  const save = useMutation({
    mutationFn: adminApi.updateLaunch,
    onSuccess: async (data) => {
      queryClient.setQueryData(["admin", "launch"], data);
      setSaved(true);
      await queryClient.invalidateQueries({ queryKey: ["billing"] });
    },
  });
  if (!launch.data) return <ErrorText error={launch.error} />;
  const free = launch.data.free;
  const toggle = () => {
    setSaved(false);
    if (free && !window.confirm(t("admin.launch.confirmOff"))) return;
    save.mutate(!free);
  };
  return (
    <Card title={t("admin.launch.title")}>
      <p className="-mt-1 mb-4 text-sm text-slate-600">{t("admin.launch.intro")}</p>
      <div className="flex flex-wrap items-center gap-3">
        <Badge tone={free ? "success" : "neutral"}>
          {t(free ? "admin.launch.on" : "admin.launch.off")}
        </Badge>
        <Button variant={free ? "outline" : "primary"} disabled={save.isPending} onClick={toggle}>
          {t(free ? "admin.launch.deactivate" : "admin.launch.activate")}
        </Button>
        {saved && (
          <p role="status" className="text-sm text-emerald-700">
            {t("admin.launch.saved")}
          </p>
        )}
        <ErrorText error={save.error} />
      </div>
    </Card>
  );
}
