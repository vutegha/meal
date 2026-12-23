import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { Button, Card, ErrorText } from "@/components/ui";
import { type AttendanceItem, executionsApi, type ParticipantCategory } from "@/lib/api";
import { parseAttendance } from "@/lib/attendance";
import { sendOrQueue, usePendingActions } from "@/lib/outbox";

import { WaitingNote } from "./WaitingNote";

const CATEGORIES: ParticipantCategory[] = ["women", "men", "girls", "boys"];

/** Saisie d'une liste de présence : coller des lignes ou les ajouter une par une. Sert à une
 * exécution enregistrée et à une nouvelle exécution, même sans réseau. */
export function AttendanceEditor({
  rows,
  onChange,
}: {
  rows: AttendanceItem[];
  onChange: (rows: AttendanceItem[]) => void;
}) {
  const { t } = useTranslation();
  const [paste, setPaste] = useState("");
  const [unread, setUnread] = useState<number[]>([]);
  const update = (index: number, patch: Partial<AttendanceItem>) =>
    onChange(rows.map((r, i) => (i === index ? { ...r, ...patch } : r)));
  return (
    <div className="space-y-3">
      <label className="block text-sm font-medium text-slate-700">
        {t("attendance.paste")}
        <textarea
          className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 font-mono text-xs font-normal"
          rows={3}
          placeholder={"KW-001;F\nKW-002;H;oui"}
          value={paste}
          onChange={(e) => setPaste(e.target.value)}
        />
      </label>
      <div className="flex flex-wrap items-center gap-2">
        <Button
          type="button"
          variant="outline"
          disabled={!paste.trim()}
          onClick={() => {
            const parsed = parseAttendance(paste);
            const known = new Set(rows.map((r) => r.code));
            onChange([...rows, ...parsed.items.filter((i) => !known.has(i.code))]);
            setUnread(parsed.errors);
            setPaste("");
          }}
        >
          {t("attendance.read")}
        </Button>
        <span className="text-xs text-slate-500">{t("attendance.pasteHint")}</span>
      </div>
      {unread.length > 0 && (
        <p className="text-xs text-amber-700">
          {t("attendance.unread", { lines: unread.join(", ") })}
        </p>
      )}
      {rows.length > 0 && (
        <table className="w-full text-left text-sm">
          <thead className="text-xs text-slate-500">
            <tr>
              <th className="py-1 pr-2 font-medium">{t("attendance.code")}</th>
              <th className="py-1 pr-2 font-medium">{t("attendance.category")}</th>
              <th className="py-1 pr-2 font-medium">{t("execution.people.with_disability")}</th>
              <th />
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {rows.map((row, index) => (
              <tr key={index}>
                <td className="py-1 pr-2">
                  <input
                    aria-label={t("attendance.code")}
                    className="w-32 rounded border border-slate-300 px-2 py-1 font-mono text-xs uppercase"
                    required
                    maxLength={40}
                    pattern="[A-Za-z0-9][A-Za-z0-9._/\-]*"
                    value={row.code}
                    onChange={(e) => update(index, { code: e.target.value.toUpperCase() })}
                  />
                </td>
                <td className="py-1 pr-2">
                  <select
                    aria-label={t("attendance.category")}
                    className="rounded border border-slate-300 px-2 py-1 text-xs"
                    value={row.category}
                    onChange={(e) =>
                      update(index, { category: e.target.value as ParticipantCategory })
                    }
                  >
                    {CATEGORIES.map((c) => (
                      <option key={c} value={c}>
                        {t(`execution.people.${c}`)}
                      </option>
                    ))}
                  </select>
                </td>
                <td className="py-1 pr-2">
                  <input
                    type="checkbox"
                    aria-label={t("execution.people.with_disability")}
                    checked={row.with_disability}
                    onChange={(e) => update(index, { with_disability: e.target.checked })}
                  />
                </td>
                <td className="py-1 text-right">
                  <Button
                    type="button"
                    variant="ghost"
                    onClick={() => onChange(rows.filter((_, i) => i !== index))}
                  >
                    {t("common.remove")}
                  </Button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      <Button
        type="button"
        variant="ghost"
        onClick={() => onChange([...rows, { code: "", category: "women", with_disability: false }])}
      >
        + {t("attendance.add")}
      </Button>
    </div>
  );
}

/**
 * Liste de présence pseudonymisée (R12) : un code par participant (numéro de carte), jamais le
 * nom. Sert à compter les personnes uniques sur plusieurs séances.
 */
export function AttendanceCard({
  orgId,
  projectId,
  executionId,
  label,
  canEdit,
}: {
  orgId: string;
  projectId: string;
  executionId: string;
  /** Titre de l'exécution, pour la reconnaître parmi les envois en attente. */
  label: string;
  canEdit: boolean;
}) {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const key = ["orgs", orgId, "projects", projectId, "executions", executionId, "attendance"];
  const list = useQuery({
    queryKey: key,
    queryFn: () => executionsApi.attendance(orgId, projectId, executionId),
    enabled: canEdit,
  });
  const [rows, setRows] = useState<AttendanceItem[] | null>(null);
  const [updateCounts, setUpdateCounts] = useState(true);
  const waiting = usePendingActions(projectId).find(
    ({ payload }) => payload.kind === "attendance" && payload.executionId === executionId,
  );
  const save = useMutation({
    networkMode: "always",
    mutationFn: (items: AttendanceItem[]) =>
      sendOrQueue({
        client_uuid: waiting?.client_uuid,
        orgId,
        projectId,
        label,
        payload: { kind: "attendance", executionId, items, updateCounts },
      }),
    onSuccess: () => {
      setRows(null);
      void queryClient.invalidateQueries({ queryKey: ["orgs", orgId, "projects", projectId] });
    },
  });
  if (!canEdit) return null;
  // Liste enregistrée sans réseau : c'est elle que l'on montre et que l'on reprend.
  const items =
    waiting?.payload.kind === "attendance" ? waiting.payload.items : (list.data?.items ?? []);
  const editing = rows != null;

  return (
    <Card title={t("attendance.title")}>
      <p className="mb-3 text-sm text-slate-600">{t("attendance.intro")}</p>
      <ErrorText error={list.error ?? save.error} />
      {!editing ? (
        <>
          <p className="text-sm text-slate-700">
            {items.length ? t("attendance.count", { count: items.length }) : t("attendance.empty")}
          </p>
          {items.length > 0 && (
            <p className="mt-1 font-mono text-xs break-words text-slate-500">
              {items.map((i) => i.code).join(" · ")}
            </p>
          )}
          <WaitingNote action={waiting} />
          <Button className="mt-3" variant="ghost" onClick={() => setRows(items)}>
            {items.length ? t("attendance.edit") : t("attendance.start")}
          </Button>
        </>
      ) : (
        <form
          className="space-y-3"
          onSubmit={(event) => {
            event.preventDefault();
            save.mutate(rows);
          }}
        >
          <AttendanceEditor rows={rows} onChange={setRows} />
          <label className="flex items-center gap-2 text-sm">
            <input
              type="checkbox"
              checked={updateCounts}
              onChange={(e) => setUpdateCounts(e.target.checked)}
            />
            {t("attendance.updateCounts")}
          </label>
          <div className="flex gap-2">
            <Button type="submit" disabled={save.isPending}>
              {t("common.save")}
            </Button>
            <Button type="button" variant="ghost" onClick={() => setRows(null)}>
              {t("common.cancel")}
            </Button>
          </div>
        </form>
      )}
    </Card>
  );
}
