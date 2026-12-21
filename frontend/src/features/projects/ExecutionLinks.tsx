import { useMutation } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";
import { useTranslation } from "react-i18next";

import { Button, Card, ErrorText, Field } from "@/components/ui";
import { useCurrentOrg } from "@/features/orgs/useCurrentOrg";
import {
  type ExecutionLink,
  type ExecutionLinkInput,
  executionsApi,
  type LinkKind,
} from "@/lib/api";
import { webAddress } from "@/lib/links";

const ICONS: Record<LinkKind, string> = {
  google_drive: "📁",
  google_photos: "🖼",
  onedrive: "☁️",
  dropbox: "📦",
  youtube: "▶️",
  kobo: "📋",
  other: "🔗",
};

function hostOf(url: string): string {
  try {
    return new URL(url).hostname.replace(/^www\./, "");
  } catch {
    return url;
  }
}

/** Liens vers les sources de vérification gardées hors de Trasséo (Drive, Photos, vidéo…). */
export function ExecutionLinks({
  orgId,
  projectId,
  executionId,
  links,
  canCollect,
  canManage,
  onChanged,
}: {
  orgId: string;
  projectId: string;
  executionId: string;
  links: ExecutionLink[];
  canCollect: boolean;
  /** Responsable du projet : retire n'importe quel lien ; sinon seulement les siens. */
  canManage: boolean;
  onChanged: () => Promise<unknown>;
}) {
  const { t } = useTranslation();
  const { me } = useCurrentOrg();
  const [url, setUrl] = useState("");
  const [label, setLabel] = useState("");
  const [invalid, setInvalid] = useState(false);
  const add = useMutation({
    mutationFn: (body: ExecutionLinkInput) =>
      executionsApi.addLink(orgId, projectId, executionId, body),
    onSuccess: async () => {
      setUrl("");
      setLabel("");
      await onChanged();
    },
  });
  const remove = useMutation({
    mutationFn: (linkId: string) => executionsApi.removeLink(orgId, projectId, linkId),
    onSuccess: onChanged,
  });
  const submit = (event: FormEvent) => {
    event.preventDefault();
    const address = webAddress(url);
    setInvalid(!address);
    if (address) add.mutate({ url: address, label: label.trim() });
  };

  return (
    <Card title={t("execution.links.title")}>
      <p className="text-sm text-slate-600">{t("execution.links.intro")}</p>
      {links.length === 0 ? (
        <p className="mt-3 text-sm text-slate-500">{t("execution.links.empty")}</p>
      ) : (
        <ul className="mt-3 divide-y divide-slate-100">
          {links.map((link) => (
            <li key={link.id} className="flex flex-wrap items-center gap-x-3 gap-y-1 py-2">
              <span className="text-xl" aria-hidden>
                {ICONS[link.kind] ?? ICONS.other}
              </span>
              <div className="min-w-0 flex-1">
                <a
                  href={link.url}
                  target="_blank"
                  rel="noopener noreferrer nofollow"
                  className="block truncate text-sm font-medium text-brand-700 hover:underline"
                >
                  {link.label || hostOf(link.url)}
                </a>
                <p className="truncate text-xs text-slate-500">
                  {t(`execution.links.kinds.${link.kind}`)} · {hostOf(link.url)}
                </p>
              </div>
              <a
                href={link.url}
                target="_blank"
                rel="noopener noreferrer nofollow"
                className="text-xs text-brand-700 underline"
              >
                {t("execution.links.open")} ↗
              </a>
              {canCollect && (canManage || link.added_by === me.id) && (
                <button
                  className="text-xs text-red-700"
                  disabled={remove.isPending}
                  onClick={() => {
                    if (window.confirm(t("execution.links.confirmRemove"))) remove.mutate(link.id);
                  }}
                >
                  {t("execution.links.remove")}
                </button>
              )}
            </li>
          ))}
        </ul>
      )}
      <ErrorText error={remove.error} />
      {canCollect && (
        <form
          onSubmit={submit}
          className="mt-4 grid gap-2 border-t border-slate-100 pt-4 sm:grid-cols-5 sm:items-end"
        >
          <div className="sm:col-span-2">
            <Field
              label={t("execution.links.url")}
              type="text"
              inputMode="url"
              required
              placeholder={t("execution.links.urlPlaceholder")}
              value={url}
              onChange={(e) => {
                setUrl(e.target.value);
                setInvalid(false);
              }}
            />
          </div>
          <div className="sm:col-span-2">
            <Field
              label={t("execution.links.label")}
              placeholder={t("execution.links.labelPlaceholder")}
              maxLength={300}
              value={label}
              onChange={(e) => setLabel(e.target.value)}
            />
          </div>
          <Button type="submit" disabled={add.isPending || !url.trim()}>
            {t("execution.links.add")}
          </Button>
          <div className="sm:col-span-5">
            {invalid && (
              <p role="alert" className="text-sm text-red-700">
                {t("execution.links.invalidUrl")}
              </p>
            )}
            <ErrorText error={add.error} />
            <p className="text-xs text-slate-500">{t("execution.links.access")}</p>
          </div>
        </form>
      )}
    </Card>
  );
}
