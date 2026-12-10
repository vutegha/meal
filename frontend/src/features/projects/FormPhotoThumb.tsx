import { useEffect, useState } from "react";

import { fetchBlob } from "@/lib/api";

/** Vignette d'une photo de réponse (visages floutés par le serveur), chargée avec la session. */
export function FormPhotoThumb({ path, label }: { path: string; label: string }) {
  const [src, setSrc] = useState<string | null>(null);
  useEffect(() => {
    let url: string | null = null;
    let alive = true;
    fetchBlob(path)
      .then((blob) => {
        url = URL.createObjectURL(blob);
        if (alive) setSrc(url);
      })
      .catch(() => undefined);
    return () => {
      alive = false;
      if (url) URL.revokeObjectURL(url);
    };
  }, [path]);
  return src ? (
    <img src={src} alt={label} className="h-12 w-12 rounded object-cover" />
  ) : (
    <span className="inline-block h-12 w-12 rounded bg-slate-100" aria-label={label} />
  );
}
