import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { type FormEvent, type ReactNode, useState } from "react";
import { useTranslation } from "react-i18next";

import { Icon, type IconName } from "@/components/icons";
import { Button, Card, ErrorText, Field } from "@/components/ui";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/input";
import { OrgLogo } from "@/features/orgs/OrgLogo";
import { CloseCard } from "@/features/orgs/PrivacyPage";
import { useCurrentOrg } from "@/features/orgs/useCurrentOrg";
import { type OrgProfile, type OrgProfileInput, orgSettingsApi, profilesApi } from "@/lib/api";
import { orgProfileQuery } from "@/lib/queries";

const FIELDS = ["acronym", "country", "city", "address", "phone", "email", "website"] as const;

/** Profil de l'organisation : identité, implantation, contacts et chiffres clés. */
export function OrgProfilePage() {
  const { t } = useTranslation();
  const { orgId, org, role } = useCurrentOrg();
  const profile = useQuery(orgProfileQuery(orgId));
  const [editing, setEditing] = useState(false);
  const p = profile.data;
  if (profile.isPending) return <p className="text-sm text-slate-500">{t("common.loading")}</p>;
  if (!p) return <ErrorText error={profile.error} />;
  const place = [p.city, p.country].filter(Boolean).join(", ");
  const since = new Date(p.created_at).getFullYear();

  return (
    <>
      <section className="overflow-hidden rounded-xl border border-slate-200/80 bg-white shadow-[0_1px_2px_rgba(23,36,42,0.04),0_1px_3px_rgba(23,36,42,0.06)]">
        <div className="h-24 bg-gradient-to-r from-brand-800 via-brand-700 to-brand-500" />
        <div className="flex flex-col gap-4 px-5 pb-5 sm:flex-row sm:items-end sm:justify-between sm:px-6">
          <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:gap-4">
            <OrgLogo
              orgId={orgId}
              name={p.name}
              acronym={p.acronym}
              version={p.logo_version}
              className="-mt-10 size-20 shrink-0 rounded-2xl bg-white font-display text-2xl font-bold text-brand-800 shadow-md ring-4 ring-white"
            />
            <div className="min-w-0 sm:pt-3">
              <p className="text-xs font-semibold tracking-wider text-brand-700 uppercase">
                {t("orgProfile.eyebrow")}
              </p>
              <h1 className="text-2xl font-bold tracking-tight text-slate-900">
                {p.name}
                {p.acronym && (
                  <span className="ml-2 text-base font-medium text-slate-500">({p.acronym})</span>
                )}
              </h1>
              <p className="mt-0.5 flex flex-wrap items-center gap-x-3 text-sm text-slate-500">
                {place && (
                  <span className="inline-flex items-center gap-1">
                    <Icon name="mapPin" className="size-3.5" />
                    {place}
                  </span>
                )}
                <span>{t("orgProfile.since", { year: since })}</span>
              </p>
            </div>
          </div>
          {role === "admin" && !editing && (
            <Button
              variant="ghost"
              className="border border-slate-200"
              onClick={() => setEditing(true)}
            >
              <Icon name="pen" />
              {t("orgProfile.edit")}
            </Button>
          )}
        </div>
      </section>

      <ul className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Stat icon="users" label={t("orgProfile.members")} value={p.members} />
        <Stat icon="folder" label={t("orgProfile.projectsActive")} value={p.projects_active} />
        <Stat icon="layers" label={t("orgProfile.projectsTotal")} value={p.projects_total} />
        <Stat icon="mapPin" label={t("orgProfile.zones")} value={p.zones.length} />
      </ul>

      {editing ? (
        <>
          <LogoCard orgId={orgId} profile={p} />
          <EditForm orgId={orgId} profile={p} onDone={() => setEditing(false)} />
          <FixedInfo orgId={orgId} createdAt={p.created_at} plan={org?.plan} />
        </>
      ) : (
        <div className="grid gap-6 lg:grid-cols-[1fr_20rem]">
          <Card title={t("orgProfile.about")}>
            {p.description ? (
              <p className="text-sm leading-relaxed whitespace-pre-line text-slate-700">
                {p.description}
              </p>
            ) : (
              <p className="text-sm text-slate-500">{t("orgProfile.noDescription")}</p>
            )}
            {p.zones.length > 0 && (
              <>
                <h3 className="mt-5 mb-2 text-sm font-semibold text-slate-900">
                  {t("orgProfile.zonesTitle")}
                </h3>
                <ul className="flex flex-wrap gap-1.5">
                  {p.zones.map((z) => (
                    <li
                      key={z}
                      className="rounded-full bg-slate-50 px-2.5 py-0.5 text-xs font-medium text-slate-700 ring-1 ring-slate-200"
                    >
                      {z}
                    </li>
                  ))}
                </ul>
              </>
            )}
          </Card>
          <Card title={t("orgProfile.contact")}>
            <dl className="space-y-3 text-sm">
              <Contact icon="mapPin" label={t("orgProfile.fields.address")}>
                {[p.address, place].filter(Boolean).join(" · ")}
              </Contact>
              <Contact icon="inbox" label={t("orgProfile.fields.email")}>
                {p.email && (
                  <a className="text-brand-700 hover:underline" href={`mailto:${p.email}`}>
                    {p.email}
                  </a>
                )}
              </Contact>
              <Contact icon="clock" label={t("orgProfile.fields.phone")}>
                {p.phone}
              </Contact>
              <Contact icon="globe" label={t("orgProfile.fields.website")}>
                {p.website && (
                  <a
                    className="break-all text-brand-700 hover:underline"
                    href={/^https?:\/\//.test(p.website) ? p.website : `https://${p.website}`}
                    target="_blank"
                    rel="noreferrer"
                  >
                    {p.website}
                  </a>
                )}
              </Contact>
            </dl>
            <Link
              to="/orgs/$orgId/members"
              params={{ orgId }}
              className="mt-5 inline-flex items-center gap-1 text-sm font-medium text-brand-700 hover:underline"
            >
              {t("orgProfile.seeTeam")}
              <Icon name="arrowRight" className="size-3.5" />
            </Link>
          </Card>
        </div>
      )}
      {/* Compte individuel : pas de page « Données personnelles », la fermeture vient ici. */}
      {role === "admin" && org?.account_type === "individual" && <CloseCard orgId={orgId} />}
    </>
  );
}

function Stat({ icon, label, value }: { icon: IconName; label: string; value: number }) {
  return (
    <li className="flex items-center gap-3 rounded-xl border border-slate-200/80 bg-white p-4 shadow-[0_1px_2px_rgba(23,36,42,0.04)]">
      <span className="inline-flex size-10 items-center justify-center rounded-lg bg-brand-50 text-brand-700 ring-1 ring-brand-100">
        <Icon name={icon} className="size-5" />
      </span>
      <span>
        <span className="block font-display text-xl font-bold text-slate-900">{value}</span>
        <span className="block text-xs text-slate-500">{label}</span>
      </span>
    </li>
  );
}

function Contact({
  icon,
  label,
  children,
}: {
  icon: IconName;
  label: string;
  children: ReactNode;
}) {
  const { t } = useTranslation();
  return (
    <div className="flex gap-3">
      <Icon name={icon} className="mt-0.5 text-slate-400" />
      <div className="min-w-0">
        <dt className="text-xs text-slate-500">{label}</dt>
        <dd className="text-slate-800">
          {children || <span className="text-slate-400">{t("orgProfile.notSet")}</span>}
        </dd>
      </div>
    </div>
  );
}

function LogoCard({ orgId, profile }: { orgId: string; profile: OrgProfile }) {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const refresh = async () => {
    await queryClient.invalidateQueries({ queryKey: orgProfileQuery(orgId).queryKey });
    await queryClient.invalidateQueries({ queryKey: ["me"] });
  };
  const upload = useMutation({
    mutationFn: (file: File) => orgSettingsApi.uploadLogo(orgId, file),
    onSuccess: refresh,
  });
  const remove = useMutation({
    mutationFn: () => orgSettingsApi.deleteLogo(orgId),
    onSuccess: refresh,
  });
  return (
    <Card title={t("orgProfile.logo.title")}>
      <div className="flex flex-wrap items-center gap-5">
        <OrgLogo
          orgId={orgId}
          name={profile.name}
          acronym={profile.acronym}
          version={profile.logo_version}
          className="size-20 rounded-2xl bg-white font-display text-2xl font-bold text-brand-800 ring-1 ring-slate-200"
        />
        <div className="space-y-2 text-sm">
          <p className="text-slate-600">{t("orgProfile.logo.hint")}</p>
          <div className="flex flex-wrap gap-2">
            <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3.5 py-2 text-sm font-medium text-slate-800 hover:bg-slate-50 focus-within:ring-2 focus-within:ring-brand-600">
              <Icon name="download" className="size-4 rotate-180" />
              {t(profile.logo_version ? "orgProfile.logo.replace" : "orgProfile.logo.upload")}
              <input
                type="file"
                accept="image/png,image/jpeg"
                className="sr-only"
                disabled={upload.isPending}
                onChange={(e) => {
                  const file = e.target.files?.[0];
                  if (file) upload.mutate(file);
                  e.target.value = "";
                }}
              />
            </label>
            {profile.logo_version && (
              <Button variant="ghost" disabled={remove.isPending} onClick={() => remove.mutate()}>
                {t("orgProfile.logo.remove")}
              </Button>
            )}
          </div>
          <ErrorText error={upload.error ?? remove.error} />
        </div>
      </div>
    </Card>
  );
}

function EditForm({
  orgId,
  profile,
  onDone,
}: {
  orgId: string;
  profile: OrgProfile;
  onDone: () => void;
}) {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const [form, setForm] = useState<Required<OrgProfileInput>>({
    name: profile.name,
    acronym: profile.acronym,
    description: profile.description,
    country: profile.country,
    city: profile.city,
    address: profile.address,
    phone: profile.phone,
    email: profile.email,
    website: profile.website,
  });
  const save = useMutation({
    mutationFn: () => profilesApi.updateOrganization(orgId, form),
    onSuccess: async (data) => {
      queryClient.setQueryData(orgProfileQuery(orgId).queryKey, data);
      await queryClient.invalidateQueries({ queryKey: ["me"] });
      onDone();
    },
  });
  const submit = (event: FormEvent) => {
    event.preventDefault();
    save.mutate();
  };
  return (
    <Card title={t("orgProfile.edit")}>
      <form onSubmit={submit} className="space-y-4">
        <div className="grid gap-3 sm:grid-cols-[1fr_12rem]">
          <Field
            label={t("orgProfile.fields.name")}
            required
            minLength={2}
            value={form.name}
            onChange={(e) => setForm({ ...form, name: e.target.value })}
          />
          <Field
            label={t("orgProfile.fields.acronym")}
            maxLength={40}
            value={form.acronym}
            onChange={(e) => setForm({ ...form, acronym: e.target.value })}
          />
        </div>
        <div className="space-y-1">
          <Label htmlFor="org-description">{t("orgProfile.fields.description")}</Label>
          <Textarea
            id="org-description"
            rows={4}
            maxLength={4000}
            value={form.description}
            onChange={(e) => setForm({ ...form, description: e.target.value })}
          />
        </div>
        <div className="grid gap-3 sm:grid-cols-2">
          {FIELDS.filter((f) => f !== "acronym").map((field) => (
            <Field
              key={field}
              label={t(`orgProfile.fields.${field}`)}
              type={field === "email" ? "email" : "text"}
              value={form[field]}
              onChange={(e) => setForm({ ...form, [field]: e.target.value })}
            />
          ))}
        </div>
        <ErrorText error={save.error} />
        <div className="flex gap-2">
          <Button type="submit" disabled={save.isPending}>
            {t("common.save")}
          </Button>
          <Button type="button" variant="ghost" onClick={onDone}>
            {t("common.cancel")}
          </Button>
        </div>
      </form>
    </Card>
  );
}

/** Ce que l'administrateur ne change pas ici : identifiant, date d'ouverture, formule (onglet
 * Abonnement). Affiché pendant la modification pour que la différence soit claire. */
function FixedInfo({
  orgId,
  createdAt,
  plan,
}: {
  orgId: string;
  createdAt: string;
  plan: string | null | undefined;
}) {
  const { t } = useTranslation();
  return (
    <Card title={t("orgProfile.fixed.title")}>
      <p className="mb-3 text-sm text-slate-500">{t("orgProfile.fixed.intro")}</p>
      <dl className="grid gap-3 text-sm sm:grid-cols-3">
        <div>
          <dt className="text-xs font-medium text-slate-500">{t("orgProfile.fixed.id")}</dt>
          <dd className="font-mono text-xs break-all text-slate-800">{orgId}</dd>
        </div>
        <div>
          <dt className="text-xs font-medium text-slate-500">{t("orgProfile.fixed.created")}</dt>
          <dd className="text-slate-800">{new Date(createdAt).toLocaleDateString()}</dd>
        </div>
        <div>
          <dt className="text-xs font-medium text-slate-500">{t("orgProfile.fixed.plan")}</dt>
          <dd className="text-slate-800">
            {plan ? t(`billing.plans.${plan}`, { defaultValue: plan }) : "—"}
            <Link
              to="/orgs/$orgId/billing"
              params={{ orgId }}
              className="ml-2 text-brand-700 hover:underline"
            >
              {t("orgProfile.fixed.planLink")}
            </Link>
          </dd>
        </div>
      </dl>
    </Card>
  );
}
