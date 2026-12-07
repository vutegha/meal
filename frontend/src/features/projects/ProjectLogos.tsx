import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";

import { Button, ErrorText, FileButton } from "@/components/ui";
import { fetchBlob, type ProjectLogo, projectLogosApi } from "@/lib/api";

/** Logos du bailleur et des partenaires techniques et financiers du projet, repris en tête du
 * timesheet PDF à côté de celui de l'organisation. */
export function ProjectLogos({
  orgId,
  projectId,
  canEdit,
}: {
  orgId: string;
  projectId: string;
  canEdit: boolean;
}) {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const key = ["orgs", orgId, "projects", projectId, "logos"];
  const logos = useQuery({
    queryKey: key,
    queryFn: () => projectLogosApi.list(orgId, projectId),
  });
  const [name, setName] = useState("");
  const [kind, setKind] = useState<"donor" | "partner">("donor");
  const refresh = () => queryClient.invalidateQueries({ queryKey: key });
  const add = useMutation({
    mutationFn: (file: File) => projectLogosApi.add(orgId, projectId, name.trim(), kind, file),
    onSuccess: () => {
      setName("");
      void refresh();
    },
  });
  const remove = useMutation({
    mutationFn: (id: string) => projectLogosApi.remove(orgId, projectId, id),
    onSuccess: refresh,
  });
  const list = logos.data ?? [];
  if (!canEdit && list.length === 0) return null;
  return (
    <section className="rounded-xl border border-slate-200/80 bg-white p-5">
      <h2 className="text-sm font-semibold text-slate-900">{t("timesheet.logos.title")}</h2>
      <p className="mt-1 text-xs text-slate-500">{t("timesheet.logos.help")}</p>
      {list.length > 0 && (
        <ul className="mt-3 flex flex-wrap gap-3">
          {list.map((logo) => (
            <LogoItem
              key={logo.id}
              orgId={orgId}
              projectId={projectId}
              logo={logo}
              onRemove={canEdit ? () => remove.mutate(logo.id) : undefined}
            />
          ))}
        </ul>
      )}
      {canEdit && list.length < 8 && (
        <div className="mt-4 flex flex-wrap items-end gap-2">
          <label className="text-sm">
            <span className="mb-1 block text-xs font-medium text-slate-600">
              {t("timesheet.logos.name")}
            </span>
            <input
              className="h-9 w-56 rounded-md border border-slate-300 bg-white px-2.5 text-sm"
              value={name}
              maxLength={200}
              onChange={(e) => setName(e.target.value)}
              placeholder={t("timesheet.logos.namePlaceholder")}
            />
          </label>
          <label className="text-sm">
            <span className="mb-1 block text-xs font-medium text-slate-600">
              {t("timesheet.logos.kind")}
            </span>
            <select
              className="h-9 rounded-md border border-slate-300 bg-white px-2 text-sm"
              value={kind}
              onChange={(e) => setKind(e.target.value as "donor" | "partner")}
            >
              <option value="donor">{t("timesheet.logos.donor")}</option>
              <option value="partner">{t("timesheet.logos.partner")}</option>
            </select>
          </label>
          {name.trim() ? (
            <FileButton
              label={add.isPending ? t("timesheet.logos.sending") : t("timesheet.logos.add")}
              accept="image/png,image/jpeg"
              onFile={(file) => add.mutate(file)}
            />
          ) : (
            <Button size="sm" variant="outline" disabled>
              {t("timesheet.logos.add")}
            </Button>
          )}
        </div>
      )}
      <ErrorText error={logos.error ?? add.error ?? remove.error} />
    </section>
  );
}

function LogoItem({
  orgId,
  projectId,
  logo,
  onRemove,
}: {
  orgId: string;
  projectId: string;
  logo: ProjectLogo;
  onRemove?: () => void;
}) {
  const { t } = useTranslation();
  const [src, setSrc] = useState<string | null>(null);
  useEffect(() => {
    let url: string | null = null;
    let alive = true;
    fetchBlob(projectLogosApi.imagePath(orgId, projectId, logo.id))
      .then((blob) => {
        url = URL.createObjectURL(blob);
        if (alive) setSrc(url);
      })
      .catch(() => undefined);
    return () => {
      alive = false;
      if (url) URL.revokeObjectURL(url);
    };
  }, [orgId, projectId, logo.id]);
  return (
    <li className="flex items-center gap-3 rounded-lg border border-slate-200 px-3 py-2">
      {src ? (
        <img src={src} alt={logo.name} className="h-10 max-w-28 object-contain" />
      ) : (
        <span className="h-10 w-16 rounded bg-slate-100" />
      )}
      <div className="text-xs">
        <p className="font-medium text-slate-900">{logo.name}</p>
        <p className="text-slate-500">
          {t(logo.kind === "donor" ? "timesheet.logos.donor" : "timesheet.logos.partner")}
        </p>
      </div>
      {onRemove && (
        <button
          type="button"
          className="text-xs text-slate-500 hover:text-red-700"
          aria-label={t("timesheet.logos.remove", { name: logo.name })}
          onClick={onRemove}
        >
          ×
        </button>
      )}
    </li>
  );
}
