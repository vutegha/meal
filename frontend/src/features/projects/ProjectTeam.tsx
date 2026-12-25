import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { Button, Card, ErrorText } from "@/components/ui";
import { useCurrentOrg } from "@/features/orgs/useCurrentOrg";
import { projectsApi } from "@/lib/api";

import { permissions } from "@/lib/permissions";
import { teamQuery } from "@/lib/queries";
import { initials } from "@/lib/schedule";

/** Équipe du projet : les membres qui y travaillent reçoivent ses rappels. */
export function ProjectTeam({ orgId, projectId }: { orgId: string; projectId: string }) {
  const { t } = useTranslation();
  const { role } = useCurrentOrg();
  const queryClient = useQueryClient();
  const { data: team } = useQuery(teamQuery(orgId, projectId));
  const canEdit = permissions.manageProjects(role);
  const [editing, setEditing] = useState<string[] | null>(null);
  const save = useMutation({
    mutationFn: ({ ids, auto }: { ids: string[]; auto?: boolean }) =>
      projectsApi.setTeam(orgId, projectId, ids, auto),
    onSuccess: (data) => {
      queryClient.setQueryData(teamQuery(orgId, projectId).queryKey, data);
      setEditing(null);
    },
  });
  if (!team) return null;
  const inTeam = team.members.filter((m) => !team.defined || m.in_team);
  const teamIds = team.defined ? inTeam.map((m) => m.user_id) : [];
  return (
    <Card title={t("schedule.team.title")}>
      <p className="mb-3 text-sm text-slate-600">
        {team.defined ? t("schedule.team.intro") : t("schedule.team.everyone")}
      </p>
      {editing ? (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            save.mutate({ ids: editing });
          }}
          className="space-y-3"
        >
          <ul className="grid gap-1.5 sm:grid-cols-2">
            {team.members.map((m) => (
              <li key={m.user_id}>
                <label className="flex items-center gap-2 text-sm">
                  <input
                    type="checkbox"
                    checked={editing.includes(m.user_id)}
                    onChange={(e) =>
                      setEditing((ids) =>
                        e.target.checked
                          ? [...(ids ?? []), m.user_id]
                          : (ids ?? []).filter((id) => id !== m.user_id),
                      )
                    }
                  />
                  {m.full_name}
                  <span className="text-xs text-slate-500">{t(`roles.${m.role}`)}</span>
                </label>
              </li>
            ))}
          </ul>
          <div className="flex flex-wrap gap-2">
            <Button type="submit" disabled={save.isPending}>
              {t("common.save")}
            </Button>
            <Button type="button" variant="ghost" onClick={() => setEditing(null)}>
              {t("common.cancel")}
            </Button>
          </div>
          <ErrorText error={save.error} />
        </form>
      ) : (
        <>
          <ul className="flex flex-wrap gap-2">
            {inTeam.map((m) => (
              <li
                key={m.user_id}
                className="inline-flex items-center gap-2 rounded-full bg-slate-100 py-1 pr-3 pl-1 text-sm"
              >
                <span className="inline-flex h-6 w-6 items-center justify-center rounded-full bg-white text-[10px] font-semibold text-slate-700">
                  {initials(m.full_name)}
                </span>
                {m.full_name}
              </li>
            ))}
          </ul>
          {canEdit && (
            <Button variant="ghost" className="mt-3" onClick={() => setEditing(teamIds)}>
              {t("schedule.team.edit")}
            </Button>
          )}
          <label className="mt-4 flex items-start gap-3 rounded-lg border border-slate-200/80 bg-slate-50/60 p-3 text-sm">
            <input
              type="checkbox"
              className="mt-0.5"
              checked={team.auto_assign}
              disabled={!canEdit || save.isPending}
              onChange={(e) => save.mutate({ ids: teamIds, auto: e.target.checked })}
            />
            <span>
              <span className="block font-medium text-slate-900">
                {t("schedule.team.autoAssign")}
              </span>
              <span className="mt-0.5 block text-xs text-slate-600">
                {t("schedule.team.autoAssignHint")}
              </span>
            </span>
          </label>
          <ErrorText error={save.error} />
        </>
      )}
    </Card>
  );
}
