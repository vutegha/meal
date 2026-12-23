import { download, type Itt, type IttStep, projectsApi } from "@/lib/api";
import { ittQuery } from "@/lib/queries";

/** Où lire l'ITT : le projet (membre connecté) ou un lien de consultation (bailleur). */
export interface IttSource {
  queryKey: readonly unknown[];
  load: (step: IttStep) => Promise<Itt>;
  exportFile: (step: IttStep) => Promise<void>;
}

export function projectIttSource(orgId: string, projectId: string): IttSource {
  return {
    queryKey: ittQuery(orgId, projectId, "quarter").queryKey.slice(0, -1),
    load: (step) => projectsApi.itt(orgId, projectId, step),
    exportFile: (step) =>
      download(projectsApi.ittExportPath(orgId, projectId, step), `itt-${step}.xlsx`),
  };
}
