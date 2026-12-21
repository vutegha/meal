import { useQuery } from "@tanstack/react-query";

import { catalogQuery } from "./queries";

/** Lancement gratuit : prix et paiements masqués partout, toutes les fonctions ouvertes.
 *
 * Tant que le catalogue n'est pas chargé (pages publiques pré-rendues), le lancement gratuit
 * est supposé en cours : c'est l'offre publiée. */
export function useFreeLaunch(): boolean {
  const { data } = useQuery(catalogQuery);
  return data ? Boolean(data.free_launch) : true;
}
