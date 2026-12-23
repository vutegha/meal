import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useParams } from "@tanstack/react-router";
import { type FormEvent, useState } from "react";
import { useTranslation } from "react-i18next";

import { ActivitySearch } from "@/components/ActivityPicker";
import { searchActivities } from "@/lib/activitySearch";
import { Icon } from "@/components/icons";
import { Badge, Button, Card, ErrorText, Field } from "@/components/ui";
import { useCurrentOrg } from "@/features/orgs/useCurrentOrg";
import { StatusBadge } from "@/features/projects/StatusBadge";
import { type PersonProfile, profilesApi } from "@/lib/api";
import { personQuery } from "@/lib/queries";
import { initials } from "@/lib/schedule";

const TASK_TONE = { todo: "neutral", in_progress: "brand", done: "success" } as const;

/** Fiche d'un membre : fonction, lieu d'affectation, compétences, projets et activités confiées. */
export function PersonProfilePage() {
  const { t, i18n } = useTranslation();
  const { orgId, me } = useCurrentOrg();
  const { userId } = useParams({ from: "/orgs/$orgId/people/$userId" });
  const person = useQuery(personQuery(orgId, userId));
  const [editing, setEditing] = useState(false);
  const p = person.data;
  if (person.isPending) return <p className="text-sm text-slate-500">{t("common.loading")}</p>;
  if (!p) return <ErrorText error={person.error} />;
  const own = p.user_id === me.id;
  const date = (value: string | null) =>
    value
      ? new Date(`${value}T12:00:00`).toLocaleDateString(i18n.language, {
          day: "numeric",
          month: "short",
        })
      : "—";
  const today = new Date().toISOString().slice(0, 10);

  return (
    <>
      <section className="rounded-xl border border-slate-200/80 bg-white p-5 shadow-[0_1px_2px_rgba(23,36,42,0.04),0_1px_3px_rgba(23,36,42,0.06)] sm:p-6">
        <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex items-center gap-4">
            <span className="inline-flex size-16 shrink-0 items-center justify-center rounded-full bg-brand-700 font-display text-xl font-bold text-white ring-4 ring-brand-50">
              {initials(p.full_name)}
            </span>
            <div className="min-w-0">
              <p className="text-xs font-semibold tracking-wider text-brand-700 uppercase">
                {t(own ? "person.eyebrowOwn" : "person.eyebrow")}
              </p>
              <h1 className="text-2xl font-bold tracking-tight text-slate-900">{p.full_name}</h1>
              {p.job_title && <p className="mt-0.5 text-sm text-slate-600">{p.job_title}</p>}
              <p className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-slate-500">
                <Badge tone="brand">{t(`roles.${p.role}`)}</Badge>
                {p.duty_station && (
                  <span className="inline-flex items-center gap-1">
                    <Icon name="mapPin" className="size-3.5" />
                    {p.duty_station}
                  </span>
                )}
                {p.email && (
                  <a href={`mailto:${p.email}`} className="text-brand-700 hover:underline">
                    {p.email}
                  </a>
                )}
                <span>
                  {t("person.since", {
                    date: new Date(p.member_since).toLocaleDateString(i18n.language, {
                      month: "long",
                      year: "numeric",
                    }),
                  })}
                </span>
              </p>
            </div>
          </div>
          {p.can_edit && !editing && (
            <Button
              variant="ghost"
              className="border border-slate-200"
              onClick={() => setEditing(true)}
            >
              <Icon name="pen" />
              {t("person.edit")}
            </Button>
          )}
        </div>
        {p.skills.length > 0 && (
          <ul className="mt-4 flex flex-wrap gap-1.5" aria-label={t("person.skills")}>
            {p.skills.map((s) => (
              <li
                key={s}
                className="rounded-full bg-slate-50 px-2.5 py-0.5 text-xs font-medium text-slate-700 ring-1 ring-slate-200"
              >
                {s}
              </li>
            ))}
          </ul>
        )}
      </section>

      {editing && <EditForm orgId={orgId} person={p} onDone={() => setEditing(false)} />}

      <ul className="grid grid-cols-3 gap-3">
        <Stat label={t("person.stats.projects")} value={p.projects.length} />
        <Stat label={t("person.stats.open")} value={p.activities.length} />
        <Stat label={t("person.stats.done")} value={p.activities_done} />
      </ul>

      <div className="grid gap-6 lg:grid-cols-[1fr_20rem]">
        <Card title={t("person.activities")}>
          {p.activities.length === 0 ? (
            <p className="text-sm text-slate-500">{t("person.noActivities")}</p>
          ) : (
            <PersonActivities orgId={orgId} activities={p.activities} today={today} date={date} />
          )}
        </Card>
        <Card title={t("person.projects")}>
          {p.projects.length === 0 ? (
            <p className="text-sm text-slate-500">{t("person.noProjects")}</p>
          ) : (
            <ul className="space-y-2">
              {p.projects.map((proj) => (
                <li key={proj.id}>
                  <Link
                    to="/orgs/$orgId/projects/$projectId"
                    params={{ orgId, projectId: proj.id }}
                    search={{ tab: "dashboard" }}
                    className="flex items-start justify-between gap-2 rounded-lg p-2 text-sm hover:bg-slate-50"
                  >
                    <span className="min-w-0">
                      <span className="block font-mono text-xs text-slate-500">{proj.code}</span>
                      <span className="block font-medium text-slate-900">{proj.title}</span>
                    </span>
                    <StatusBadge status={proj.status} />
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </Card>
      </div>
    </>
  );
}

function Stat({ label, value }: { label: string; value: number }) {
  return (
    <li className="rounded-xl border border-slate-200/80 bg-white px-4 py-3 shadow-[0_1px_2px_rgba(23,36,42,0.04)]">
      <p className="text-xs font-medium text-slate-500">{label}</p>
      <p className="mt-1 font-display text-2xl font-bold text-slate-900">{value}</p>
    </li>
  );
}

function EditForm({
  orgId,
  person,
  onDone,
}: {
  orgId: string;
  person: PersonProfile;
  onDone: () => void;
}) {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const [jobTitle, setJobTitle] = useState(person.job_title);
  const [station, setStation] = useState(person.duty_station);
  const [skills, setSkills] = useState(person.skills.join(", "));
  const save = useMutation({
    mutationFn: () =>
      profilesApi.updatePerson(orgId, person.user_id, {
        ...(person.can_edit_position ? { job_title: jobTitle, duty_station: station } : {}),
        skills: skills
          .split(",")
          .map((s) => s.trim())
          .filter(Boolean),
      }),
    onSuccess: (data) => {
      queryClient.setQueryData(personQuery(orgId, person.user_id).queryKey, data);
      onDone();
    },
  });
  const submit = (event: FormEvent) => {
    event.preventDefault();
    save.mutate();
  };
  return (
    <Card title={t("person.edit")}>
      <form onSubmit={submit} className="space-y-3">
        <div className="grid gap-3 sm:grid-cols-2">
          <Field
            label={t("person.fields.jobTitle")}
            maxLength={120}
            value={jobTitle}
            disabled={!person.can_edit_position}
            onChange={(e) => setJobTitle(e.target.value)}
          />
          <Field
            label={t("person.fields.dutyStation")}
            maxLength={120}
            value={station}
            disabled={!person.can_edit_position}
            onChange={(e) => setStation(e.target.value)}
          />
        </div>
        {!person.can_edit_position && (
          <p className="text-xs text-slate-500">{t("person.fields.positionByAdmin")}</p>
        )}
        <Field
          label={t("person.fields.skills")}
          hint={t("person.fields.skillsHint")}
          value={skills}
          onChange={(e) => setSkills(e.target.value)}
        />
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

type PersonActivity = PersonProfile["activities"][number];

/** Activités confiées, avec recherche par titre, code ou numéro ; « Ouvrir » ouvre la fiche. */
function PersonActivities({
  orgId,
  activities,
  today,
  date,
}: {
  orgId: string;
  activities: PersonActivity[];
  today: string;
  date: (value: string | null) => string;
}) {
  const { t } = useTranslation();
  const [query, setQuery] = useState("");
  const shown = searchActivities(activities, query);
  return (
    <>
      {activities.length > 5 && (
        <ActivitySearch
          className="mb-2"
          value={query}
          onChange={setQuery}
          count={shown.length}
          total={activities.length}
        />
      )}
      <ul className="-my-1 divide-y divide-slate-100">
        {shown.map((a) => {
          const late = a.planned_end !== null && a.planned_end < today;
          return (
            <li key={a.id}>
              <Link
                to="/orgs/$orgId/projects/$projectId"
                params={{ orgId, projectId: a.project_id }}
                search={{ tab: "schedule", activity: a.id }}
                className="flex flex-wrap items-center gap-x-3 gap-y-1 rounded-lg px-2 py-2.5 text-sm hover:bg-slate-50"
              >
                <span className="min-w-0 flex-1">
                  <span className="font-mono text-xs text-slate-500">{a.code}</span>{" "}
                  <span className="font-medium text-slate-900">{a.title}</span>
                  <span className="block text-xs text-slate-500">
                    {a.project_code} · {date(a.planned_start)} – {date(a.planned_end)}
                  </span>
                </span>
                {late ? (
                  <Badge tone="danger">{t("person.late")}</Badge>
                ) : (
                  <Badge tone={TASK_TONE[a.status]}>{t(`schedule.status.${a.status}`)}</Badge>
                )}
              </Link>
            </li>
          );
        })}
      </ul>
    </>
  );
}
