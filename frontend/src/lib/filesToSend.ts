import type { EvidenceKind } from "./api";
import { mediaKind, preparePhoto } from "./media";
import { type FileToSend, newId } from "./outbox";

/** Fichiers choisis, prêts à joindre : photos réduites sur le téléphone, type deviné ou donné. */
export function filesToSend(list: FileList | null, as?: EvidenceKind): Promise<FileToSend[]> {
  return Promise.all(
    Array.from(list ?? []).map(async (file): Promise<FileToSend> => {
      const kind = mediaKind(file.type, file.name);
      // Photos réduites sur le téléphone : envoi plus rapide, moins de données mobiles.
      const photo = kind === "photo" ? await preparePhoto(file) : null;
      return {
        file: photo?.blob ?? file,
        filename: photo?.filename ?? file.name,
        meta: {
          kind: as ?? kind ?? "report",
          caption: "",
          consent_given: false,
          client_uuid: newId(),
          ...photo?.meta,
        },
      };
    }),
  );
}
