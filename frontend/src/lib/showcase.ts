import { queryOptions } from "@tanstack/react-query";

import { request } from "./api";
import { client, unwrap } from "./client";
import type { components } from "./schema.gen";

/** Vitrine du site public : organisations de référence (logos) et avis d'experts, gérés dans le
 * back-office (page « Site public »). */

type S = components["schemas"];
export type Reference = S["ReferenceOut"];
export type ReferenceIn = S["ReferenceIn"];
export type Testimonial = S["TestimonialOut"];
export type TestimonialIn = S["TestimonialIn"];
export type Showcase = S["ShowcaseOut"];

const ADMIN = "/api/v1/admin/showcase";

/** Adresse d'une image publique (logo, photo) renvoyée par l'API, relative à /api/v1. */
export const publicImage = (path: string) => `/api/v1${path}`;

function upload<T>(path: string, file: File): Promise<T> {
  const body = new FormData();
  body.append("file", file);
  return request<T>(path, { method: "PUT", body });
}

export const showcaseQuery = queryOptions({
  queryKey: ["public", "showcase"],
  queryFn: () => unwrap(client.GET("/api/v1/public/showcase")),
  staleTime: 5 * 60_000,
});

export const showcaseApi = {
  list: () => unwrap(client.GET(ADMIN)),
  createReference: (body: ReferenceIn) => unwrap(client.POST(`${ADMIN}/references`, { body })),
  updateReference: (id: string, body: ReferenceIn) =>
    unwrap(
      client.PUT(`${ADMIN}/references/{reference_id}`, {
        params: { path: { reference_id: id } },
        body,
      }),
    ),
  deleteReference: (id: string) =>
    unwrap(
      client.DELETE(`${ADMIN}/references/{reference_id}`, {
        params: { path: { reference_id: id } },
      }),
    ),
  uploadLogo: (id: string, file: File) =>
    upload<Reference>(`/admin/showcase/references/${id}/logo`, file),
  deleteLogo: (id: string) =>
    unwrap(
      client.DELETE(`${ADMIN}/references/{reference_id}/logo`, {
        params: { path: { reference_id: id } },
      }),
    ),
  logoPath: (id: string) => `/admin/showcase/references/${id}/logo`,
  createTestimonial: (body: TestimonialIn) =>
    unwrap(client.POST(`${ADMIN}/testimonials`, { body })),
  updateTestimonial: (id: string, body: TestimonialIn) =>
    unwrap(
      client.PUT(`${ADMIN}/testimonials/{testimonial_id}`, {
        params: { path: { testimonial_id: id } },
        body,
      }),
    ),
  deleteTestimonial: (id: string) =>
    unwrap(
      client.DELETE(`${ADMIN}/testimonials/{testimonial_id}`, {
        params: { path: { testimonial_id: id } },
      }),
    ),
  uploadPhoto: (id: string, file: File) =>
    upload<Testimonial>(`/admin/showcase/testimonials/${id}/photo`, file),
  deletePhoto: (id: string) =>
    unwrap(
      client.DELETE(`${ADMIN}/testimonials/{testimonial_id}/photo`, {
        params: { path: { testimonial_id: id } },
      }),
    ),
  photoPath: (id: string) => `/admin/showcase/testimonials/${id}/photo`,
};
