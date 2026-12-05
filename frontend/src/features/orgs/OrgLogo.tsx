import { useEffect, useState } from "react";

import { fetchBlob, orgSettingsApi } from "@/lib/api";
import { initials } from "@/lib/schedule";
import { cn } from "@/lib/utils";

/** Logo de l'organisation (image authentifiée), ou son sigle / ses initiales à défaut. */
export function OrgLogo({
  orgId,
  name,
  acronym,
  version,
  className,
  textClassName,
}: {
  orgId: string;
  name: string;
  acronym?: string;
  version: string | null | undefined;
  className?: string;
  textClassName?: string;
}) {
  const [src, setSrc] = useState<string | null>(null);
  useEffect(() => {
    if (!version) return;
    let url: string | null = null;
    let live = true;
    fetchBlob(orgSettingsApi.logoPath(orgId, version))
      .then((blob) => {
        url = URL.createObjectURL(blob);
        if (live) setSrc(url);
      })
      .catch(() => live && setSrc(null));
    return () => {
      live = false;
      setSrc(null);
      if (url) URL.revokeObjectURL(url);
    };
  }, [orgId, version]);

  return (
    <span
      aria-hidden="true"
      className={cn("inline-flex items-center justify-center overflow-hidden", className)}
    >
      {version && src ? (
        <img src={src} alt="" className="size-full object-contain p-0.5" />
      ) : (
        <span className={textClassName}>{acronym ? acronym.slice(0, 4) : initials(name)}</span>
      )}
    </span>
  );
}
