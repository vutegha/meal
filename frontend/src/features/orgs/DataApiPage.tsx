import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";
import { useTranslation } from "react-i18next";

import { Button, Card, ErrorText, Field, PageHeader, Select } from "@/components/ui";
import { type ApiToken, apiTokensApi } from "@/lib/api";
import { formatDate } from "@/lib/format";
import { projectsQuery } from "@/lib/queries";

import { useCurrentOrg } from "./useCurrentOrg";

/** Adresse des tables, telle que Power BI ou Excel l'appellent. */
const dataUrl = (table: string) => `${window.location.origin}/api/v1/data/${table}`;
const mcpUrl = () => `${window.location.origin}/api/v1/mcp`;
const claudeCode = () =>
  `claude mcp add --transport http trasseo ${mcpUrl()} --header "Authorization: Bearer VOTRE_JETON"`;
const desktopConfig = () =>
  JSON.stringify(
    {
      mcpServers: {
        trasseo: {
          command: "npx",
          args: ["mcp-remote", mcpUrl(), "--header", "Authorization: Bearer ${TRASSEO_TOKEN}"],
          env: { TRASSEO_TOKEN: "VOTRE_JETON" },
        },
      },
    },
    null,
    2,
  );

const TABLES = ["projects", "indicators", "itt", "indicator_values", "forms"] as const;

/** Requête Power Query (Power BI, Excel) pour une table : le jeton passe dans l'en-tête. */
const powerQuery = (table: string) => `let
    Source = Json.Document(Web.Contents("${dataUrl(table)}",
        [Headers = [Authorization = "Bearer " & JetonTrasseo]])),
    Lignes = Table.FromRecords(Source[value])
in
    Lignes`;

/**
 * Accès API en lecture : l'administrateur crée des jetons pour Power BI, Excel ou un autre
 * outil. Le jeton n'est montré qu'une fois ; il ne donne jamais les données personnelles
 * (questions « Donnée personnelle », photos, plaintes, équipe, positions exactes).
 */
export function DataApiPage() {
  const { t, i18n } = useTranslation();
  const { orgId } = useCurrentOrg();
  const queryClient = useQueryClient();
  const key = ["orgs", orgId, "api-tokens"];
  const tokens = useQuery({ queryKey: key, queryFn: () => apiTokensApi.list(orgId) });
  const projects = useQuery(projectsQuery(orgId));
  const [name, setName] = useState("");
  const [allProjects, setAllProjects] = useState(true);
  const [chosen, setChosen] = useState<string[]>([]);
  const [submissions, setSubmissions] = useState(false);
  const [days, setDays] = useState(365);
  const [fresh, setFresh] = useState<string | null>(null);
  const [copied, setCopied] = useState<string | null>(null);
  const refresh = () => queryClient.invalidateQueries({ queryKey: key });
  const create = useMutation({
    mutationFn: () =>
      apiTokensApi.create(orgId, {
        name: name.trim(),
        project_ids: allProjects ? [] : chosen,
        include_submissions: submissions,
        days,
      }),
    onSuccess: (created) => {
      setFresh(created.token);
      setCopied(null);
      setName("");
      void refresh();
    },
  });
  const revoke = useMutation({
    mutationFn: (id: string) => apiTokensApi.revoke(orgId, id),
    onSuccess: refresh,
  });
  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (name.trim() && (allProjects || chosen.length)) create.mutate();
  };
  const copy = async (what: string, text: string) => {
    await navigator.clipboard?.writeText(text).catch(() => undefined);
    setCopied(what);
  };
  const projectName = (id: string) => projects.data?.find((p) => p.id === id)?.code ?? "?";
  const state = (token: ApiToken) =>
    token.revoked_at
      ? t("dataApi.revoked")
      : token.expires_at && new Date(token.expires_at) <= new Date()
        ? t("dataApi.expired")
        : token.expires_at
          ? t("dataApi.activeUntil", { date: formatDate(token.expires_at, i18n.language) })
          : t("dataApi.noExpiry");

  return (
    <>
      <PageHeader title={t("orgSection.tabs.dataApi")} description={t("dataApi.intro")} />

      <Card title={t("dataApi.newToken")}>
        <form onSubmit={submit} className="space-y-3">
          <div className="flex flex-wrap items-end gap-3">
            <div className="w-64">
              <Field
                label={t("dataApi.name")}
                value={name}
                maxLength={200}
                placeholder={t("dataApi.namePlaceholder")}
                onChange={(e) => setName(e.target.value)}
              />
            </div>
            <Select
              label={t("dataApi.duration")}
              value={String(days)}
              onChange={(e) => setDays(Number(e.target.value))}
            >
              {[90, 365, 730].map((d) => (
                <option key={d} value={d}>
                  {t("dataApi.days", { count: d })}
                </option>
              ))}
              <option value={0}>{t("dataApi.noExpiry")}</option>
            </Select>
          </div>
          <fieldset className="text-sm text-slate-700">
            <legend className="mb-1 text-xs font-medium text-slate-600">
              {t("dataApi.projects")}
            </legend>
            <label className="flex items-center gap-2">
              <input
                type="checkbox"
                checked={allProjects}
                onChange={(e) => setAllProjects(e.target.checked)}
              />
              {t("dataApi.allProjects")}
            </label>
            {!allProjects && (
              <div className="mt-2 grid gap-1 sm:grid-cols-2">
                {(projects.data ?? []).map((p) => (
                  <label key={p.id} className="flex items-center gap-2">
                    <input
                      type="checkbox"
                      checked={chosen.includes(p.id)}
                      onChange={(e) =>
                        setChosen((list) =>
                          e.target.checked ? [...list, p.id] : list.filter((id) => id !== p.id),
                        )
                      }
                    />
                    <span className="truncate">
                      {p.code} · {p.title}
                    </span>
                  </label>
                ))}
              </div>
            )}
          </fieldset>
          <label className="flex items-start gap-2 text-sm text-slate-700">
            <input
              type="checkbox"
              className="mt-1"
              checked={submissions}
              onChange={(e) => setSubmissions(e.target.checked)}
            />
            <span>
              {t("dataApi.submissions")}
              <span className="block text-xs text-slate-500">{t("dataApi.submissionsHint")}</span>
            </span>
          </label>
          <Button
            type="submit"
            disabled={!name.trim() || (!allProjects && !chosen.length) || create.isPending}
          >
            {t("dataApi.create")}
          </Button>
        </form>
        {fresh && (
          <div
            role="status"
            className="mt-4 rounded-lg border border-brand-200 bg-brand-50 p-3 text-sm"
          >
            <p className="font-medium text-slate-900">{t("dataApi.created")}</p>
            <div className="mt-2 flex flex-wrap items-center gap-2">
              <code className="break-all rounded bg-white px-2 py-1 text-xs">{fresh}</code>
              <Button size="sm" variant="outline" onClick={() => void copy("token", fresh)}>
                {copied === "token" ? t("dataApi.copied") : t("dataApi.copy")}
              </Button>
            </div>
            <p className="mt-2 text-xs text-slate-600">{t("dataApi.onlyOnce")}</p>
          </div>
        )}
        {(tokens.data ?? []).length > 0 && (
          <div className="mt-4 overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="text-xs text-slate-500">
                <tr>
                  <th className="py-1 pr-3 font-medium">{t("dataApi.name")}</th>
                  <th className="py-1 pr-3 font-medium">{t("dataApi.scope")}</th>
                  <th className="py-1 pr-3 font-medium">{t("dataApi.state")}</th>
                  <th className="py-1 pr-3 font-medium">{t("dataApi.uses")}</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {(tokens.data ?? []).map((token) => (
                  <tr key={token.id} className="border-t border-slate-100 align-top">
                    <td className="py-1.5 pr-3">
                      <span className="font-medium text-slate-900">{token.name}</span>
                      <code className="ml-2 text-xs text-slate-500">{token.prefix}…</code>
                    </td>
                    <td className="py-1.5 pr-3 text-xs text-slate-600">
                      {token.project_ids.length
                        ? token.project_ids.map(projectName).join(", ")
                        : t("dataApi.allProjects")}
                      {token.include_submissions && ` · ${t("dataApi.withSubmissions")}`}
                    </td>
                    <td className="py-1.5 pr-3 text-xs text-slate-600">{state(token)}</td>
                    <td className="py-1.5 pr-3 text-xs text-slate-600">
                      {token.use_count}
                      {token.last_used_at &&
                        ` · ${t("dataApi.lastUse", { date: formatDate(token.last_used_at, i18n.language) })}`}
                    </td>
                    <td className="py-1.5 text-right">
                      {!token.revoked_at && (
                        <Button
                          size="sm"
                          variant="ghost"
                          onClick={() => revoke.mutate(token.id)}
                          disabled={revoke.isPending}
                        >
                          {t("dataApi.revoke")}
                        </Button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <ErrorText error={tokens.error ?? create.error ?? revoke.error} />
      </Card>

      <Card title={t("dataApi.powerBi")}>
        <ol className="list-decimal space-y-1 pl-5 text-sm text-slate-700">
          <li>{t("dataApi.step1")}</li>
          <li>{t("dataApi.step2")}</li>
          <li>{t("dataApi.step3")}</li>
        </ol>
        <pre className="mt-3 overflow-x-auto rounded-lg bg-slate-900 p-3 text-xs text-slate-100">
          {powerQuery("indicators")}
        </pre>
        <div className="mt-2">
          <Button
            size="sm"
            variant="outline"
            onClick={() => void copy("query", powerQuery("indicators"))}
          >
            {copied === "query" ? t("dataApi.copied") : t("dataApi.copyQuery")}
          </Button>
        </div>
        <h3 className="mt-4 text-sm font-semibold text-slate-900">{t("dataApi.tables")}</h3>
        <ul className="mt-2 space-y-1.5 text-sm">
          {TABLES.map((table) => (
            <li key={table}>
              <code className="break-all text-xs text-slate-700">{dataUrl(table)}</code>
              <span className="block text-xs text-slate-500">{t(`dataApi.table.${table}`)}</span>
            </li>
          ))}
          <li>
            <code className="break-all text-xs text-slate-700">
              {dataUrl("forms/{form_id}/submissions")}
            </code>
            <span className="block text-xs text-slate-500">{t("dataApi.table.submissions")}</span>
          </li>
        </ul>
        <p className="mt-3 text-xs text-slate-500">{t("dataApi.csvHint")}</p>
        <p className="mt-1 text-xs text-slate-500">{t("dataApi.privacy")}</p>
      </Card>

      <Card title={t("dataApi.mcp.title")}>
        <p className="text-sm text-slate-700">{t("dataApi.mcp.intro")}</p>
        <p className="mt-3 text-xs font-semibold text-slate-600">{t("dataApi.mcp.address")}</p>
        <code className="block break-all text-xs text-slate-700">{mcpUrl()}</code>
        <p className="mt-3 text-xs font-semibold text-slate-600">{t("dataApi.mcp.claudeCode")}</p>
        <pre className="mt-1 overflow-x-auto rounded-lg bg-slate-900 p-3 text-xs text-slate-100">
          {claudeCode()}
        </pre>
        <p className="mt-3 text-xs font-semibold text-slate-600">{t("dataApi.mcp.desktop")}</p>
        <pre className="mt-1 overflow-x-auto rounded-lg bg-slate-900 p-3 text-xs text-slate-100">
          {desktopConfig()}
        </pre>
        <div className="mt-2">
          <Button size="sm" variant="outline" onClick={() => void copy("mcp", desktopConfig())}>
            {copied === "mcp" ? t("dataApi.copied") : t("dataApi.copy")}
          </Button>
        </div>
        <h3 className="mt-4 text-sm font-semibold text-slate-900">{t("dataApi.mcp.tools")}</h3>
        <p className="mt-1 text-xs text-slate-600">{t("dataApi.mcp.toolList")}</p>
        <p className="mt-3 text-xs text-slate-500">{t("dataApi.mcp.privacy")}</p>
      </Card>
    </>
  );
}
