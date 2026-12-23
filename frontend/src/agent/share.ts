import { Capacitor } from "@capacitor/core";
import { Directory, Filesystem } from "@capacitor/filesystem";
import { Share } from "@capacitor/share";

import { setFileSaver } from "@/lib/api";

const FOLDER = "partage";

const toBase64 = (blob: Blob) =>
  new Promise<string>((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve((reader.result as string).split(",", 2)[1] ?? "");
    reader.onerror = () => reject(reader.error);
    reader.readAsDataURL(blob);
  });

/** Nom sans séparateur de dossier ni caractère refusé par un téléphone. */
export const safeName = (name: string) =>
  name.replace(/[^\p{L}\p{N}._ -]/gu, "_").replace(/^\.+/, "") || "fichier";

/** Copies laissées par le partage précédent : effacées, le téléphone peut être perdu. */
const clean = () =>
  Filesystem.rmdir({ path: FOLDER, directory: Directory.Cache, recursive: true }).catch(
    () => undefined,
  );

/** Ouvre le menu de partage du téléphone (enregistrer, ouvrir dans, envoyer). */
export async function setUpSharing() {
  if (!Capacitor.isNativePlatform()) return;
  setFileSaver(async (content, filename) => {
    await clean();
    const { uri } = await Filesystem.writeFile({
      path: `${FOLDER}/${safeName(filename)}`,
      directory: Directory.Cache,
      data: await toBase64(content),
      recursive: true,
    });
    // Menu refermé sans choisir : ce n'est pas une erreur.
    await Share.share({ files: [uri] }).catch(() => undefined);
  });
  await clean();
}
