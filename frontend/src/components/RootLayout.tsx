import { Outlet } from "@tanstack/react-router";

import { DemoBanner } from "./DemoBanner";

/** Racine de toutes les pages : la page demandée, et la pastille de la version de démonstration. */
export function RootLayout() {
  return (
    <>
      <Outlet />
      <DemoBanner />
    </>
  );
}
