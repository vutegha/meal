import { BASE } from "./api";

/** Va à l'annuaire de l'organisation (connexion unique). Le site quitte la page ; l'application
 * mobile ouvre le navigateur du téléphone et en revient (src/agent/directory.ts). */
type Opener = (path: string) => Promise<void> | void;

let open: Opener = (path) => window.location.assign(BASE + path);

export function setDirectoryOpener(opener: Opener) {
  open = opener;
}

export async function openDirectory(email: string): Promise<void> {
  await open(`/auth/sso/start?email=${encodeURIComponent(email)}`);
}
