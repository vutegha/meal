import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { type FormEvent, useState } from "react";
import { useTranslation } from "react-i18next";

import { Icon } from "@/components/icons";
import { Button, Card, ErrorText, Field, Select } from "@/components/ui";
import { api, type Member, ROLES, type Role } from "@/lib/api";
import { membersQuery } from "@/lib/queries";
import { suggestRole } from "@/lib/roleSuggestion";
import { initials } from "@/lib/schedule";
import { cn } from "@/lib/utils";

import { ImportMembers } from "./ImportMembers";

const emptyForm = { email: "", role: "field_agent" as Role, full_name: "" };

export function MembersPanel({
  orgId,
  isAdmin,
  currentUserId,
}: {
  orgId: string;
  isAdmin: boolean;
  currentUserId: string;
}) {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const members = useQuery(membersQuery(orgId));
  const [form, setForm] = useState(emptyForm);
  const [invite, setInvite] = useState<{ name: string; url: string; emailed: boolean } | null>(
    null,
  );

  const refresh = () => queryClient.invalidateQueries({ queryKey: ["orgs", orgId] });

  // Compte existant ou mot de passe provisoire : la personne est prévenue de son ajout.
  const [notice, setNotice] = useState<{ name: string; emailed: boolean } | null>(null);
  const add = useMutation({
    mutationFn: () =>
      api.addMember(orgId, {
        email: form.email,
        role: form.role,
        full_name: form.full_name || undefined,
      }),
    onSuccess: async (added) => {
      setForm(emptyForm);
      setNotice(
        added.invite_path ? null : { name: added.user.full_name, emailed: added.invite_emailed },
      );
      setInvite(
        added.invite_path
          ? {
              name: added.user.full_name,
              url: window.location.origin + added.invite_path,
              emailed: added.invite_emailed,
            }
          : null,
      );
      await refresh();
    },
  });
  const changeRole = useMutation({
    mutationFn: ({ id, role }: { id: string; role: Role }) => api.updateMember(orgId, id, role),
    onSettled: refresh,
  });
  const suspend = useMutation({
    mutationFn: ({ id, on }: { id: string; on: boolean }) =>
      on ? api.suspendMember(orgId, id) : api.reactivateMember(orgId, id),
    onSettled: refresh,
  });
  const remove = useMutation({
    mutationFn: (id: string) => api.removeMember(orgId, id),
    onSettled: refresh,
  });
  // Téléphone perdu : l'administrateur ferme l'application mobile du membre à distance.
  const appSessions = useQuery({
    queryKey: ["orgs", orgId, "app-sessions"],
    queryFn: () => api.appSessions(orgId),
    enabled: isAdmin,
  });
  const closeApp = useMutation({
    mutationFn: (id: string) => api.revokeAppSessions(orgId, id),
    onSettled: refresh,
  });
  const [resetFor, setResetFor] = useState<{ name: string; url: string } | null>(null);
  const resetLink = useMutation({
    mutationFn: ({ id }: { id: string; name: string }) => api.memberResetLink(orgId, id),
    onSuccess: (link, { name }) => setResetFor({ name, url: window.location.origin + link.path }),
  });

  const submit = (event: FormEvent) => {
    event.preventDefault();
    add.mutate();
  };
  const list = members.data ?? [];
  const active = list.filter((m) => !m.suspended_at).length;
  const proposals = isAdmin
    ? list.filter((m) => {
        const role = suggestRole(m.job_title);
        return role && role !== m.role && m.role !== "admin" && !m.suspended_at;
      }).length
    : 0;

  return (
    <Card>
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="text-base font-semibold tracking-tight text-slate-900">
          {t("orgs.members")}
        </h2>
        <p className="text-xs text-slate-500">
          {t("team.counts", { active, suspended: list.length - active })}
          {proposals > 0 && ` · ${t("team.proposals", { count: proposals })}`}
        </p>
      </div>
      {members.isPending ? (
        <p className="mt-3 text-sm text-slate-500">{t("common.loading")}</p>
      ) : (
        <ul className="mt-3 divide-y divide-slate-100">
          {list.map((member) => (
            <MemberRow
              key={member.id}
              orgId={orgId}
              member={member}
              isAdmin={isAdmin}
              isSelf={member.user.id === currentUserId}
              busy={
                changeRole.isPending || suspend.isPending || remove.isPending || closeApp.isPending
              }
              onRole={(role) => changeRole.mutate({ id: member.id, role })}
              onSuspend={(on) => {
                const key = on ? "team.suspendConfirm" : "team.reactivateConfirm";
                if (window.confirm(t(key, { name: member.user.full_name })))
                  suspend.mutate({ id: member.id, on });
              }}
              appSeenAt={appSessions.data?.find((s) => s.member_id === member.id)?.last_seen_at}
              onCloseApp={() => {
                if (window.confirm(t("team.closeAppConfirm", { name: member.user.full_name })))
                  closeApp.mutate(member.id);
              }}
              onReset={() => resetLink.mutate({ id: member.id, name: member.user.full_name })}
              onRemove={() => {
                if (window.confirm(t("team.removeConfirm", { name: member.user.full_name })))
                  remove.mutate(member.id);
              }}
            />
          ))}
        </ul>
      )}
      <ErrorText
        error={
          changeRole.error ?? suspend.error ?? remove.error ?? resetLink.error ?? closeApp.error
        }
      />
      {resetFor && (
        <div role="status" className="mt-3 rounded-md bg-brand-50 p-3 text-sm text-brand-900">
          <p>{t("orgs.resetLinkReady", { name: resetFor.name })}</p>
          <input
            readOnly
            aria-label={t("orgs.resetLink")}
            className="mt-2 w-full rounded border border-brand-200 bg-white px-2 py-1 font-mono text-xs"
            value={resetFor.url}
            onFocus={(e) => e.target.select()}
          />
        </div>
      )}

      {isAdmin && (
        <form onSubmit={submit} className="mt-5 space-y-3 border-t border-slate-100 pt-5">
          <h3 className="flex items-center gap-2 text-sm font-semibold">
            <Icon name="plus" className="size-4 text-brand-700" />
            {t("orgs.addMember")}
          </h3>
          <div className="grid gap-3 sm:grid-cols-3">
            <Field
              label={t("common.email")}
              type="email"
              required
              value={form.email}
              onChange={(e) => setForm({ ...form, email: e.target.value })}
            />
            <Field
              label={t("common.fullName")}
              value={form.full_name}
              onChange={(e) => setForm({ ...form, full_name: e.target.value })}
            />
            <Select
              label={t("orgs.role")}
              value={form.role}
              onChange={(e) => setForm({ ...form, role: e.target.value as Role })}
            >
              {ROLES.map((role) => (
                <option key={role} value={role}>
                  {t(`roles.${role}`)}
                </option>
              ))}
            </Select>
          </div>
          <p className="text-xs text-slate-500">{t("orgs.newUserHint")}</p>
          <ErrorText error={add.error} />
          {notice && (
            <p role="status" className="rounded-md bg-brand-50 p-3 text-sm text-brand-900">
              {t(notice.emailed ? "orgs.addedEmailed" : "orgs.addedNotEmailed", {
                name: notice.name,
              })}
            </p>
          )}
          {invite && (
            <div role="status" className="rounded-md bg-brand-50 p-3 text-sm text-brand-900">
              <p>
                {t(invite.emailed ? "orgs.inviteEmailed" : "orgs.inviteReady", {
                  name: invite.name,
                })}
              </p>
              <input
                readOnly
                aria-label={t("orgs.inviteLink")}
                className="mt-2 w-full rounded border border-brand-200 bg-white px-2 py-1 font-mono text-xs"
                value={invite.url}
                onFocus={(e) => e.target.select()}
              />
            </div>
          )}
          <Button type="submit" disabled={add.isPending}>
            {t("orgs.add")}
          </Button>
        </form>
      )}
      {isAdmin && <ImportMembers orgId={orgId} />}
    </Card>
  );
}

function MemberRow({
  orgId,
  member,
  isAdmin,
  isSelf,
  busy,
  onRole,
  onSuspend,
  appSeenAt,
  onCloseApp,
  onReset,
  onRemove,
}: {
  orgId: string;
  member: Member;
  isAdmin: boolean;
  isSelf: boolean;
  busy: boolean;
  onRole: (role: Role) => void;
  onSuspend: (on: boolean) => void;
  /** Dernier passage dans l'application mobile ; absent : pas de session ouverte. */
  appSeenAt?: string;
  onCloseApp: () => void;
  onReset: () => void;
  onRemove: () => void;
}) {
  const { t, i18n } = useTranslation();
  const suspended = !!member.suspended_at;
  const proposed = suggestRole(member.job_title);
  // Le rôle d'administrateur est un choix délibéré : Trasséo ne propose pas de le retirer.
  const showProposal =
    isAdmin && !suspended && member.role !== "admin" && proposed && proposed !== member.role;

  return (
    <li
      className={cn(
        "flex flex-col gap-2 py-3 sm:flex-row sm:items-center",
        suspended && "opacity-70",
      )}
    >
      <Link
        to="/orgs/$orgId/people/$userId"
        params={{ orgId, userId: member.user.id }}
        className="group flex min-w-0 flex-1 items-center gap-3"
      >
        <span
          aria-hidden="true"
          className={cn(
            "inline-flex size-9 shrink-0 items-center justify-center rounded-full text-xs font-semibold",
            suspended ? "bg-slate-100 text-slate-500" : "bg-brand-50 text-brand-800",
          )}
        >
          {initials(member.user.full_name)}
        </span>
        <span className="min-w-0">
          <span className="flex items-center gap-2">
            <span className="truncate text-sm font-medium text-slate-900 group-hover:text-brand-700 group-hover:underline">
              {member.user.full_name}
            </span>
            {suspended && (
              <span className="rounded-full bg-red-50 px-2 py-0.5 text-[10px] font-semibold tracking-wide text-red-700 uppercase ring-1 ring-red-100">
                {t("team.suspended")}
              </span>
            )}
          </span>
          <span className="block truncate text-xs text-slate-500">
            {[member.job_title, member.duty_station, member.user.email].filter(Boolean).join(" · ")}
          </span>
        </span>
      </Link>
      {isAdmin ? (
        <div className="flex flex-wrap items-center gap-2 sm:justify-end">
          {showProposal && (
            <button
              type="button"
              disabled={busy}
              onClick={() => onRole(proposed)}
              title={t("team.proposalWhy", { title: member.job_title })}
              className="inline-flex items-center gap-1 rounded-full bg-mango-50 px-2.5 py-1 text-xs font-medium text-mango-700 ring-1 ring-mango-100 hover:bg-mango-100"
            >
              <Icon name="sparkles" className="size-3.5" />
              {t("team.proposal", { role: t(`roles.${proposed}`) })}
            </button>
          )}
          <select
            aria-label={t("team.roleOf", { name: member.user.full_name })}
            className="rounded-md border border-slate-300 bg-white px-2 py-1 text-sm"
            value={member.role}
            disabled={busy}
            onChange={(e) => onRole(e.target.value as Role)}
          >
            {ROLES.map((role) => (
              <option key={role} value={role}>
                {t(`roles.${role}`)}
              </option>
            ))}
          </select>
          {appSeenAt && (
            <Button
              variant="ghost"
              disabled={busy}
              onClick={onCloseApp}
              title={t("team.appSeen", {
                date: new Date(appSeenAt).toLocaleDateString(i18n.language),
              })}
            >
              {t("team.closeApp")}
            </Button>
          )}
          {!isSelf && (
            <>
              <Button variant="ghost" disabled={busy} onClick={() => onSuspend(!suspended)}>
                {t(suspended ? "team.reactivate" : "team.suspend")}
              </Button>
              <Button variant="ghost" onClick={onReset}>
                {t("orgs.resetLink")}
              </Button>
              <Button variant="danger" disabled={busy} onClick={onRemove}>
                {t("common.remove")}
              </Button>
            </>
          )}
        </div>
      ) : (
        <span className="text-sm text-slate-600">{t(`roles.${member.role}`)}</span>
      )}
    </li>
  );
}
