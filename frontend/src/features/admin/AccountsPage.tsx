import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { type FormEvent, useState } from "react";
import { useTranslation } from "react-i18next";

import { Badge, Button, ErrorText, Field, Select } from "@/components/ui";
import { type AdminUser, type AdminUserFilters, adminApi, type UserAction } from "@/lib/billing";
import { adminUsersQuery, meQuery } from "@/lib/queries";

import { BackOfficeTitle } from "./BackOfficeLayout";
import { Pager } from "./JournalPage";
import { EmailCodeButton } from "@/features/account/EmailCodeButton";
import { SecurityEvents } from "@/features/account/SecurityEvents";
import { asksCode, codeHintKey } from "@/lib/mfa";

const PAGE = 50;
// Gestes qui redemandent le code de double authentification de la personne qui agit.
const SENSITIVE: UserAction[] = ["deactivate", "mfa/reset"];

/** Comptes de toute la plateforme : retrouver une personne, la déconnecter, la bloquer ou lui
 * retirer la double authentification (téléphone perdu). */
export function AccountsPage() {
  const { t } = useTranslation();
  const [search, setSearch] = useState("");
  const [filters, setFilters] = useState<AdminUserFilters>({});
  const [offset, setOffset] = useState(0);
  const [action, setAction] = useState<{ user: AdminUser; action: UserAction } | null>(null);
  const [activity, setActivity] = useState<string | null>(null);
  const { data: me } = useQuery(meQuery);
  const list = useQuery({
    ...adminUsersQuery({ ...filters, limit: PAGE, offset }),
    placeholderData: keepPreviousData,
  });
  const submit = (event: FormEvent) => {
    event.preventDefault();
    setOffset(0);
    setFilters((f) => ({ ...f, q: search.trim() || undefined }));
  };

  return (
    <>
      <BackOfficeTitle
        title={t("backoffice.nav.accounts")}
        subtitle={t("backoffice.accounts.intro")}
      />
      <div className="flex flex-wrap items-end gap-3">
        <form onSubmit={submit} className="flex items-end gap-2">
          <Field
            label={t("admin.search")}
            placeholder={t("backoffice.accounts.searchPlaceholder")}
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
          <Button type="submit" variant="ghost">
            {t("admin.searchAction")}
          </Button>
        </form>
        <Select
          label={t("backoffice.accounts.kind")}
          value={filters.kind ?? ""}
          onChange={(e) => {
            setOffset(0);
            setFilters((f) => ({
              ...f,
              kind: (e.target.value || undefined) as AdminUserFilters["kind"],
            }));
          }}
        >
          <option value="">{t("backoffice.accounts.everyone")}</option>
          <option value="platform">{t("backoffice.accounts.kinds.platform")}</option>
          <option value="inactive">{t("backoffice.accounts.kinds.inactive")}</option>
          <option value="no_mfa">{t("backoffice.accounts.kinds.no_mfa")}</option>
        </Select>
      </div>

      {action && (
        <UserActionPanel
          key={`${action.action}-${action.user.id}`}
          user={action.user}
          action={action.action}
          onClose={() => setAction(null)}
        />
      )}
      <ErrorText error={list.error} />
      <ul className="divide-y divide-slate-100 overflow-hidden rounded-xl border border-slate-200 bg-white">
        {list.data?.items.map((u) => (
          <li
            key={u.id}
            className="flex flex-col gap-2 px-4 py-3 text-sm lg:flex-row lg:flex-wrap lg:items-center"
          >
            <div className="min-w-0 flex-1">
              <p className="font-medium text-slate-900">
                {u.full_name}
                <span className="ml-2 font-normal break-all text-slate-500">{u.email}</span>
              </p>
              <p className="mt-0.5 text-xs text-slate-500">
                {u.organizations.length > 0
                  ? u.organizations.map((o, i) => (
                      <span key={o.id}>
                        {i > 0 && ", "}
                        <Link
                          to="/back-office/clients/$orgId"
                          params={{ orgId: o.id }}
                          className="text-brand-700 hover:underline"
                        >
                          {o.name}
                        </Link>{" "}
                        ({t(`roles.${o.role}`)})
                      </span>
                    ))
                  : t("backoffice.accounts.noOrganization")}
                {" · "}
                {t("backoffice.accounts.lastLogin", {
                  date: u.last_login_at ? new Date(u.last_login_at).toLocaleDateString() : "—",
                })}
                {" · "}
                {t("backoffice.accounts.sessions", { count: u.open_sessions })}
              </p>
              <div className="mt-1 flex flex-wrap gap-1.5">
                {u.is_platform_admin && <Badge tone="warning">{t("backoffice.role")}</Badge>}
                <Badge tone={u.totp_enabled ? "success" : "neutral"}>
                  {u.totp_enabled
                    ? t("backoffice.accounts.mfaOn")
                    : t("backoffice.accounts.mfaOff")}
                </Badge>
                {!u.is_active && <Badge tone="danger">{t("backoffice.accounts.inactive")}</Badge>}
              </div>
            </div>
            <div className="flex flex-wrap gap-1">
              <Button
                variant="ghost"
                aria-expanded={activity === u.id}
                onClick={() => setActivity(activity === u.id ? null : u.id)}
              >
                {t("security.show")}
              </Button>
              {u.open_sessions > 0 && (
                <Button
                  variant="ghost"
                  onClick={() => setAction({ user: u, action: "sessions/revoke" })}
                >
                  {t("backoffice.accounts.actions.sessions/revoke")}
                </Button>
              )}
              {u.totp_enabled && u.id !== me?.id && (
                <Button variant="ghost" onClick={() => setAction({ user: u, action: "mfa/reset" })}>
                  {t("backoffice.accounts.actions.mfa/reset")}
                </Button>
              )}
              {u.id === me?.id ? null : u.is_active ? (
                <Button
                  variant="danger"
                  onClick={() => setAction({ user: u, action: "deactivate" })}
                >
                  {t("backoffice.accounts.actions.deactivate")}
                </Button>
              ) : (
                <Button
                  variant="ghost"
                  onClick={() => setAction({ user: u, action: "reactivate" })}
                >
                  {t("backoffice.accounts.actions.reactivate")}
                </Button>
              )}
            </div>
            {activity === u.id && (
              <div className="basis-full rounded-lg bg-slate-50 p-3">
                <UserSecurity userId={u.id} />
              </div>
            )}
          </li>
        ))}
        {list.data && list.data.items.length === 0 && (
          <li className="p-6 text-center text-slate-500">{t("backoffice.accounts.empty")}</li>
        )}
      </ul>
      <Pager offset={offset} total={list.data?.total ?? 0} page={PAGE} onChange={setOffset} />
    </>
  );
}

/** Récapitulatif avant un geste sur un compte : motif, et code pour les gestes sensibles. */
function UserActionPanel({
  user,
  action,
  onClose,
}: {
  user: AdminUser;
  action: UserAction;
  onClose: () => void;
}) {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const { data: me } = useQuery(meQuery);
  const [reason, setReason] = useState("");
  const [code, setCode] = useState("");
  const askCode = SENSITIVE.includes(action) && asksCode(me);
  const run = useMutation({
    mutationFn: () =>
      adminApi.userAction(user.id, action, {
        reason: reason.trim(),
        ...(askCode ? { code: code.trim() } : {}),
      }),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["admin"] });
      onClose();
    },
  });
  const submit = (event: FormEvent) => {
    event.preventDefault();
    run.mutate();
  };
  return (
    <section
      aria-labelledby="user-action-title"
      className="rounded-xl border border-rose-300 bg-white p-4"
    >
      <h2 id="user-action-title" className="font-semibold text-slate-900">
        {t(`backoffice.accounts.actions.${action}`)} · {user.full_name}
      </h2>
      <p className="mt-1 text-sm text-slate-600">{t(`backoffice.accounts.explain.${action}`)}</p>
      <form onSubmit={submit} className="mt-3 grid gap-3 sm:grid-cols-2">
        <Field
          label={t("backoffice.client.reason")}
          hint={t("admin.payments.noteHint")}
          maxLength={500}
          value={reason}
          onChange={(e) => setReason(e.target.value)}
        />
        {askCode && (
          <div className="space-y-2">
            <Field
              label={t("auth.otpCode")}
              hint={t(codeHintKey(me))}
              autoComplete="one-time-code"
              required
              value={code}
              onChange={(e) => setCode(e.target.value)}
            />
            {me?.email_otp_enabled && <EmailCodeButton />}
          </div>
        )}
        <div className="flex flex-wrap gap-2 sm:col-span-2">
          <Button type="submit" disabled={run.isPending}>
            {t("backoffice.accounts.confirm")}
          </Button>
          <Button type="button" variant="ghost" onClick={onClose}>
            {t("common.cancel")}
          </Button>
        </div>
      </form>
      <ErrorText error={run.error} />
    </section>
  );
}

/** Journal de sécurité d'un compte (sa consultation est journalisée côté serveur). */
function UserSecurity({ userId }: { userId: string }) {
  const events = useQuery({
    queryKey: ["admin", "users", userId, "security"],
    queryFn: () => adminApi.securityEvents(userId),
  });
  return (
    <>
      <ErrorText error={events.error} />
      {events.data && <SecurityEvents events={events.data} />}
    </>
  );
}
