import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { Icon } from "@/components/icons";
import { Button, ErrorText } from "@/components/ui";
import { type ImportResult, orgSettingsApi, ROLES } from "@/lib/api";
import { cn } from "@/lib/utils";

const TEMPLATE =
  "E-mail;Nom complet;Rôle;Fonction\n" +
  "amani@exemple.org;Amani Kahindo;Agent terrain;Animateur communautaire\n" +
  "neema@exemple.org;Neema Bahati;Chargé MEAL;Chargée de suivi-évaluation\n";

/** Ajout de plusieurs membres depuis une liste CSV ou Excel : aperçu d'abord, puis ajout. */
export function ImportMembers({ orgId }: { orgId: string }) {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const [file, setFile] = useState<File | null>(null);
  const [result, setResult] = useState<ImportResult | null>(null);
  const run = useMutation({
    mutationFn: ({ dryRun, chosen }: { dryRun: boolean; chosen: File }) =>
      orgSettingsApi.importMembers(orgId, chosen, dryRun),
    onSuccess: async (data) => {
      setResult(data);
      if (!data.dry_run) {
        setFile(null);
        await queryClient.invalidateQueries({ queryKey: ["orgs", orgId] });
      }
    },
  });
  const ready = result?.dry_run ? result.rows.filter((r) => r.status === "ok").length : 0;
  const templateUrl = `data:text/csv;charset=utf-8,${encodeURIComponent("﻿" + TEMPLATE)}`;

  return (
    <div className="mt-5 space-y-3 border-t border-slate-100 pt-5">
      <h3 className="flex items-center gap-2 text-sm font-semibold">
        <Icon name="users" className="size-4 text-brand-700" />
        {t("team.import.title")}
      </h3>
      <p className="text-xs text-slate-500">
        {t("team.import.hint")}{" "}
        <a
          href={templateUrl}
          download="modele-equipe.csv"
          className="font-medium text-brand-700 hover:underline"
        >
          {t("team.import.template")}
        </a>
      </p>
      <div className="flex flex-wrap items-center gap-2">
        <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3.5 py-2 text-sm font-medium text-slate-800 focus-within:ring-2 focus-within:ring-brand-600 hover:bg-slate-50">
          <Icon name="plus" className="size-4" />
          {file ? file.name : t("team.import.choose")}
          <input
            type="file"
            accept=".csv,.xlsx,text/csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            className="sr-only"
            onChange={(e) => {
              const chosen = e.target.files?.[0] ?? null;
              setFile(chosen);
              setResult(null);
              if (chosen) run.mutate({ dryRun: true, chosen });
              e.target.value = "";
            }}
          />
        </label>
        {file && result?.dry_run && ready > 0 && (
          <Button
            disabled={run.isPending}
            onClick={() => run.mutate({ dryRun: false, chosen: file })}
          >
            {t("team.import.confirm", { count: ready })}
          </Button>
        )}
      </div>
      <ErrorText error={run.error} />
      {result && (
        <div className="space-y-2">
          <p role="status" className="text-sm font-medium text-slate-800">
            {result.dry_run
              ? t("team.import.preview", { ok: ready, errors: result.errors })
              : t("team.import.done", { count: result.added, errors: result.errors })}
          </p>
          <div className="overflow-x-auto rounded-lg border border-slate-200">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-50 text-slate-500">
                <tr>
                  <th className="px-3 py-2 font-medium">{t("team.import.line")}</th>
                  <th className="px-3 py-2 font-medium">{t("common.email")}</th>
                  <th className="px-3 py-2 font-medium">{t("common.fullName")}</th>
                  <th className="px-3 py-2 font-medium">{t("orgs.role")}</th>
                  <th className="px-3 py-2 font-medium">{t("team.import.status")}</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {result.rows.map((row) => (
                  <tr key={row.line}>
                    <td className="px-3 py-2 text-slate-500">{row.line}</td>
                    <td className="px-3 py-2 text-slate-800">{row.email}</td>
                    <td className="px-3 py-2 text-slate-800">{row.full_name}</td>
                    <td className="px-3 py-2 text-slate-700">
                      {(ROLES as readonly string[]).includes(row.role)
                        ? t(`roles.${row.role}`)
                        : row.role}
                    </td>
                    <td
                      className={cn(
                        "px-3 py-2",
                        row.status === "error" ? "text-red-700" : "text-brand-800",
                      )}
                    >
                      {row.status === "error"
                        ? row.detail
                        : t(row.status === "added" ? "team.import.added" : "team.import.ok")}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
