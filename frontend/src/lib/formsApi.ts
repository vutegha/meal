import type {
  CollectionForm,
  FormInput,
  FormStatus,
  FormSummary,
  ReviewStatus,
  Submission,
  SubmissionFilters,
  SubmissionInput,
} from "./api";
import { formExportPath, request } from "./api";
import { client, unwrap } from "./client";

/** Formulaires de collecte, par le client généré depuis l'OpenAPI. */

const at = (orgId: string, projectId: string) => ({ org_id: orgId, project_id: projectId });
const atForm = (orgId: string, projectId: string, formId: string) => ({
  ...at(orgId, projectId),
  form_id: formId,
});

const FORMS = "/api/v1/orgs/{org_id}/projects/{project_id}/forms";
const FORM = `${FORMS}/{form_id}` as const;

export const formsApi = {
  list: (orgId: string, projectId: string) =>
    unwrap(client.GET(FORMS, { params: { path: at(orgId, projectId) } })) as Promise<
      CollectionForm[]
    >,
  get: (orgId: string, projectId: string, formId: string) =>
    unwrap(
      client.GET(FORM, { params: { path: atForm(orgId, projectId, formId) } }),
    ) as Promise<CollectionForm>,
  /** Proposition de formulaire par l'IA, à relire dans l'éditeur (rien n'est enregistré). */
  generate: (
    orgId: string,
    projectId: string,
    body: { request: string; activity_id: string | null },
  ) =>
    unwrap(
      client.POST(`${FORMS}/generate`, { params: { path: at(orgId, projectId) }, body }),
    ) as Promise<FormInput>,
  create: (orgId: string, projectId: string, body: FormInput) =>
    unwrap(
      client.POST(FORMS, {
        params: { path: at(orgId, projectId) },
        body: { ...body, kobo_asset_uid: body.kobo_asset_uid ?? "" },
      }),
    ) as Promise<CollectionForm>,
  update: (
    orgId: string,
    projectId: string,
    formId: string,
    body: Partial<FormInput> & { status?: FormStatus },
  ) =>
    unwrap(
      client.PATCH(FORM, { params: { path: atForm(orgId, projectId, formId) }, body }),
    ) as Promise<CollectionForm>,
  remove: (orgId: string, projectId: string, formId: string) =>
    unwrap(client.DELETE(FORM, { params: { path: atForm(orgId, projectId, formId) } })).then(
      () => undefined,
    ),
  submit: (orgId: string, projectId: string, formId: string, body: SubmissionInput) =>
    unwrap(
      client.POST(`${FORM}/submissions`, {
        params: { path: atForm(orgId, projectId, formId) },
        body,
      }),
    ) as Promise<Submission>,
  /** Réponses filtrées, les plus récentes d'abord, avec leur nombre total. */
  submissions: async (
    orgId: string,
    projectId: string,
    formId: string,
    filters: SubmissionFilters = {},
  ): Promise<{ items: Submission[]; total: number; personalFields: boolean }> => {
    const call = client.GET(`${FORM}/submissions`, {
      params: {
        path: atForm(orgId, projectId, formId),
        query: {
          review: filters.review || undefined,
          duplicates: filters.duplicates || undefined,
          limit: filters.limit ?? 100,
          personal: filters.personal || undefined,
        },
      },
    });
    const { response } = await call;
    const items = (await unwrap(call)) as Submission[];
    return {
      items,
      total: Number(response.headers.get("X-Total-Count") ?? items.length),
      personalFields: response.headers.get("X-Personal-Fields") === "1",
    };
  },
  review: (
    orgId: string,
    projectId: string,
    formId: string,
    id: string,
    body: { status: ReviewStatus; comment: string },
  ) =>
    unwrap(
      client.POST(`${FORM}/submissions/{submission_id}/review`, {
        params: { path: { ...atForm(orgId, projectId, formId), submission_id: id } },
        body,
      }),
    ) as Promise<Submission>,
  removeSubmission: (orgId: string, projectId: string, formId: string, id: string) =>
    unwrap(
      client.DELETE(`${FORM}/submissions/{submission_id}`, {
        params: { path: { ...atForm(orgId, projectId, formId), submission_id: id } },
      }),
    ).then(() => undefined),
  summary: (orgId: string, projectId: string, formId: string) =>
    unwrap(
      client.GET(`${FORM}/summary`, { params: { path: atForm(orgId, projectId, formId) } }),
    ) as Promise<FormSummary>,
  exportPath: formExportPath,
  /** Photo d'une question « photo » ; renvoyée sans doublon grâce à son client_uuid. */
  uploadPhoto: (
    orgId: string,
    projectId: string,
    formId: string,
    photo: {
      client_uuid: string;
      data: ArrayBuffer;
      type: string;
      filename: string;
      consent: boolean;
    },
  ) => {
    const body = new FormData();
    body.append("file", new Blob([photo.data], { type: photo.type }), photo.filename);
    body.append("client_uuid", photo.client_uuid);
    body.append("consent_given", String(photo.consent));
    return request<{ id: string; faces: number }>(
      `/orgs/${orgId}/projects/${projectId}/forms/${formId}/photos`,
      { method: "POST", body },
    );
  },
  photoPath: (
    orgId: string,
    projectId: string,
    formId: string,
    photoId: string,
    variant: "thumbnail" | "file" = "thumbnail",
  ) => `/orgs/${orgId}/projects/${projectId}/forms/${formId}/photos/${photoId}/${variant}`,
};
