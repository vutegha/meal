import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";
import { useTranslation } from "react-i18next";

import { Badge, Button, Card, ErrorText, Field, PageHeader, Select } from "@/components/ui";
import { type OrgSso, orgSsoApi, type Role } from "@/lib/api";
import { formatDateTime } from "@/lib/format";

import { useCurrentOrg } from "./useCurrentOrg";

const ROLES: Role[] = ["viewer", "field_agent", "meal_officer", "project_manager", "finance"];

/**
 * Connexion unique par l'annuaire de l'organisation (Microsoft Entra ID, Google Workspace, Okta,
 * Keycloak…) : les membres entrent avec leur compte professionnel, et le départ d'une personne
 * de l'annuaire lui ferme aussi Trasséo.
 */
export function OrgSsoPage() {
  const { orgId } = useCurrentOrg();
  const config = useQuery({
    queryKey: ["orgs", orgId, "sso"],
    queryFn: () => orgSsoApi.get(orgId),
  });
  if (config.isPending) return null;
  if (!config.data) return <ErrorText error={config.error} />;
  return <SsoSettings orgId={orgId} initial={config.data} />;
}

function SsoSettings({ orgId, initial }: { orgId: string; initial: OrgSso }) {
  const { t, i18n } = useTranslation();
  const queryClient = useQueryClient();
  const key = ["orgs", orgId, "sso"];
  const c = useQuery({
    queryKey: key,
    queryFn: () => orgSsoApi.get(orgId),
    initialData: initial,
  }).data;
  const [issuer, setIssuer] = useState(initial.issuer);
  const [clientId, setClientId] = useState(initial.client_id);
  const [secret, setSecret] = useState("");
  const [domains, setDomains] = useState(initial.domains.map((d) => d.domain).join(", "));
  const [enabled, setEnabled] = useState(initial.enabled);
  const [enforced, setEnforced] = useState(initial.enforced);
  const [autoProvision, setAutoProvision] = useState(initial.auto_provision);
  const [role, setRole] = useState<Role>(initial.default_role);
  const done = (data: OrgSso) => {
    queryClient.setQueryData(key, data);
    setEnabled(data.enabled);
    setSecret("");
  };
  const save = useMutation({
    mutationFn: () =>
      orgSsoApi.save(orgId, {
        issuer,
        client_id: clientId,
        client_secret: secret || null,
        domains: domains
          .split(/[\s,;]+/)
          .map((d) => d.trim())
          .filter(Boolean),
        enabled,
        enforced,
        auto_provision: autoProvision,
        default_role: role,
      }),
    onSuccess: done,
  });
  const verify = useMutation({ mutationFn: () => orgSsoApi.verify(orgId), onSuccess: done });
  const test = useMutation({ mutationFn: () => orgSsoApi.test(orgId) });
  const submit = (event: FormEvent) => {
    event.preventDefault();
    save.mutate();
  };
  const check = "flex items-start gap-2 text-sm text-slate-700";

  return (
    <>
      <PageHeader title={t("orgSection.tabs.sso")} description={t("orgSso.intro")} />
      {
        <Card>
          <div className="flex flex-wrap items-center gap-2 text-sm">
            <Badge tone={c.active ? "success" : "neutral"}>
              {c.active ? t("orgSso.active") : t("orgSso.inactive")}
            </Badge>
            {c.enforced && c.active && <Badge tone="warning">{t("orgSso.enforcedBadge")}</Badge>}
            {c.last_login_at && (
              <span className="text-slate-500">
                {t("orgSso.lastLogin", { date: formatDateTime(c.last_login_at, i18n.language) })}
              </span>
            )}
          </div>
        </Card>
      }

      <Card title={t("orgSso.provider")}>
        <ol className="mb-4 list-decimal space-y-1 pl-5 text-sm text-slate-700">
          <li>{t("orgSso.step1")}</li>
          <li>
            {t("orgSso.step2")} <code className="break-all text-xs">{c?.redirect_uri}</code>
          </li>
          <li>{t("orgSso.step3")}</li>
        </ol>
        <form onSubmit={submit} className="space-y-3">
          <Field
            label={t("orgSso.issuer")}
            value={issuer}
            placeholder="https://login.microsoftonline.com/<tenant>/v2.0"
            onChange={(e) => setIssuer(e.target.value)}
          />
          <div className="grid gap-3 sm:grid-cols-2">
            <Field
              label={t("orgSso.clientId")}
              value={clientId}
              onChange={(e) => setClientId(e.target.value)}
            />
            <Field
              label={t("orgSso.secret")}
              type="password"
              autoComplete="off"
              value={secret}
              placeholder={c?.has_secret ? t("orgSso.secretKept") : ""}
              onChange={(e) => setSecret(e.target.value)}
            />
          </div>
          <Field
            label={t("orgSso.domains")}
            value={domains}
            placeholder="ong-kivu.org"
            onChange={(e) => setDomains(e.target.value)}
          />
          <label className={check}>
            <input
              type="checkbox"
              checked={autoProvision}
              onChange={(e) => setAutoProvision(e.target.checked)}
            />
            <span>{t("orgSso.autoProvision")}</span>
          </label>
          {autoProvision && (
            <div className="w-64">
              <Select
                label={t("orgSso.defaultRole")}
                value={role}
                onChange={(e) => setRole(e.target.value as Role)}
              >
                {ROLES.map((r) => (
                  <option key={r} value={r}>
                    {t(`roles.${r}`)}
                  </option>
                ))}
              </Select>
            </div>
          )}
          <label className={check}>
            <input
              type="checkbox"
              checked={enforced}
              onChange={(e) => setEnforced(e.target.checked)}
            />
            <span>{t("orgSso.enforced")}</span>
          </label>
          <label className={check}>
            <input
              type="checkbox"
              checked={enabled}
              onChange={(e) => setEnabled(e.target.checked)}
            />
            <span className="font-medium">{t("orgSso.enabled")}</span>
          </label>
          <ErrorText error={save.error} />
          <div className="flex flex-wrap gap-2">
            <Button type="submit" disabled={save.isPending}>
              {t("common.save")}
            </Button>
            <Button
              type="button"
              variant="outline"
              disabled={!c?.issuer || test.isPending}
              onClick={() => test.mutate()}
            >
              {t("orgSso.test")}
            </Button>
          </div>
          {test.data && (
            <p
              role="status"
              className={test.data.ok ? "text-sm text-emerald-700" : "text-sm text-red-700"}
            >
              {test.data.ok ? t("orgSso.testOk") : test.data.message}
            </p>
          )}
        </form>
      </Card>

      {c && c.domains.length > 0 && (
        <Card title={t("orgSso.verifyTitle")}>
          <p className="text-sm text-slate-700">{t("orgSso.verifyIntro")}</p>
          <dl className="mt-3 grid gap-1 rounded-md bg-slate-50 p-3 text-xs sm:grid-cols-[8rem_1fr]">
            <dt className="text-slate-500">{t("orgSso.txtType")}</dt>
            <dd className="font-mono">TXT</dd>
            <dt className="text-slate-500">{t("orgSso.txtName")}</dt>
            <dd className="font-mono break-all">
              {c.domains.map((d) => `${c.txt_name}.${d.domain}`).join(" · ")}
            </dd>
            <dt className="text-slate-500">{t("orgSso.txtValue")}</dt>
            <dd className="font-mono break-all">{c.txt_value}</dd>
          </dl>
          <ul className="mt-3 space-y-1 text-sm">
            {c.domains.map((d) => (
              <li key={d.domain} className="flex items-center gap-2">
                <span className="font-mono">{d.domain}</span>
                <Badge tone={d.verified ? "success" : "warning"}>
                  {d.verified ? t("orgSso.verified") : t("orgSso.notVerified")}
                </Badge>
              </li>
            ))}
          </ul>
          <div className="mt-3">
            <Button variant="outline" onClick={() => verify.mutate()} disabled={verify.isPending}>
              {t("orgSso.verify")}
            </Button>
          </div>
          <ErrorText error={verify.error} />
        </Card>
      )}
      <p className="text-xs text-slate-500">{t("orgSso.note")}</p>
    </>
  );
}
