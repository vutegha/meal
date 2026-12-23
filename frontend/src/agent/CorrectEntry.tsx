import { useQuery } from "@tanstack/react-query";
import { type FormEvent, useEffect, useState } from "react";
import { useTranslation } from "react-i18next";

import { Button, ErrorText } from "@/components/ui";
import { AttendanceEditor } from "@/features/projects/AttendanceCard";
import { ExecutionForm } from "@/features/projects/ExecutionForm";
import { FeedbackForm } from "@/features/projects/FeedbackTab";
import { FillForm } from "@/features/projects/FormsTab";
import { ValueForm } from "@/features/projects/IndicatorsTab";
import type { AttendanceItem, FeedbackIn } from "@/lib/api";
import {
  executionDraft,
  type OutboxItem,
  type PendingAction,
  type PendingExecutionDraft,
  type PendingSubmission,
  readEntry,
  sendOrQueue,
} from "@/lib/outbox";
import { formQuery, indicatorsQuery } from "@/lib/queries";

type Draft =
  | { table: "executions"; draft: PendingExecutionDraft }
  | { table: "feedback"; draft: FeedbackIn }
  | { table: "submissions"; draft: PendingSubmission }
  | { table: "actions"; draft: PendingAction };

async function load({ table, id }: OutboxItem): Promise<Draft | null> {
  if (table === "executions") {
    const draft = await executionDraft(id);
    return draft && { table, draft };
  }
  if (table === "feedback") {
    const row = await readEntry("feedback", id);
    return row ? { table, draft: row.body } : null;
  }
  if (table === "submissions") {
    const draft = await readEntry("submissions", id);
    return draft ? { table, draft } : null;
  }
  if (table === "actions") {
    const draft = await readEntry("actions", id);
    return draft ? { table, draft } : null;
  }
  return null;
}

/** Saisie refusée, rouverte dans son formulaire d'origine et renvoyée sous la même identité. */
export function CorrectEntry({ item, onDone }: { item: OutboxItem; onDone: () => void }) {
  const { t } = useTranslation();
  const [entry, setEntry] = useState<Draft | null>(null);
  useEffect(() => {
    let shown = true;
    void load(item).then((found) => shown && setEntry(found));
    return () => {
      shown = false;
    };
    // La saisie est lue une fois : la relire effacerait la correction en cours.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [item.id]);
  const at = { orgId: item.orgId, projectId: item.projectId };
  if (!entry) return <p className="text-sm text-slate-500">{t("common.loading")}</p>;
  if (entry.table === "executions")
    return <ExecutionForm {...at} draft={entry.draft} onDone={onDone} />;
  if (entry.table === "feedback")
    return <FeedbackForm {...at} draft={entry.draft} onDone={onDone} />;
  if (entry.table === "submissions")
    return <CorrectSubmission {...at} draft={entry.draft} onDone={onDone} />;
  if (entry.draft.payload.kind === "value")
    return (
      <CorrectValue
        {...at}
        draft={entry.draft}
        indicatorId={entry.draft.payload.indicatorId}
        onDone={onDone}
      />
    );
  return <CorrectAction action={entry.draft} onDone={onDone} />;
}

interface At {
  orgId: string;
  projectId: string;
  onDone: () => void;
}

function CorrectSubmission({ orgId, projectId, draft, onDone }: At & { draft: PendingSubmission }) {
  const { t } = useTranslation();
  const form = useQuery(formQuery(orgId, projectId, draft.formId));
  if (form.error) return <ErrorText error={form.error} />;
  if (!form.data) return <p className="text-sm text-slate-500">{t("common.loading")}</p>;
  return (
    <FillForm orgId={orgId} projectId={projectId} form={form.data} draft={draft} onDone={onDone} />
  );
}

function CorrectValue({
  orgId,
  projectId,
  draft,
  indicatorId,
  onDone,
}: At & { draft: PendingAction; indicatorId: string }) {
  const { t } = useTranslation();
  const indicators = useQuery(indicatorsQuery(orgId, projectId));
  const indicator = indicators.data?.find((i) => i.id === indicatorId);
  if (indicators.error) return <ErrorText error={indicators.error} />;
  if (!indicators.data) return <p className="text-sm text-slate-500">{t("common.loading")}</p>;
  if (!indicator) return <p className="text-sm text-slate-600">{t("indicators.noMatch")}</p>;
  return (
    <ValueForm
      orgId={orgId}
      projectId={projectId}
      indicator={indicator}
      draft={draft}
      onDone={onDone}
    />
  );
}

/** Commentaire, résultat d'une tâche ou liste de présence. */
function CorrectAction({ action, onDone }: { action: PendingAction; onDone: () => void }) {
  const { t } = useTranslation();
  const { payload } = action;
  const [text, setText] = useState(
    payload.kind === "comment" ? payload.text : payload.kind === "task" ? payload.result : "",
  );
  const [rows, setRows] = useState<AttendanceItem[]>(
    payload.kind === "attendance" ? payload.items : [],
  );
  const [error, setError] = useState<unknown>(null);
  const [saving, setSaving] = useState(false);
  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setSaving(true);
    setError(null);
    try {
      await sendOrQueue({
        client_uuid: action.client_uuid,
        orgId: action.orgId,
        projectId: action.projectId,
        label: action.label,
        payload:
          payload.kind === "comment"
            ? { ...payload, text: text.trim() }
            : payload.kind === "task"
              ? { ...payload, result: text.trim() }
              : payload.kind === "attendance"
                ? { ...payload, items: rows }
                : payload,
      });
      onDone();
    } catch (e) {
      setError(e);
      setSaving(false);
    }
  };
  return (
    <form onSubmit={submit} className="space-y-3">
      {payload.kind === "attendance" ? (
        <AttendanceEditor rows={rows} onChange={setRows} />
      ) : (
        <label className="block text-sm font-medium text-slate-700">
          {t(payload.kind === "task" ? "tasks.complete.result" : "comments.label")}
          <textarea
            rows={4}
            required
            className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm font-normal"
            value={text}
            onChange={(e) => setText(e.target.value)}
          />
        </label>
      )}
      <ErrorText error={error} />
      <div className="flex gap-2">
        <Button type="submit" disabled={saving}>
          {t("agent.outbox.resend")}
        </Button>
        <Button type="button" variant="ghost" onClick={onDone}>
          {t("common.cancel")}
        </Button>
      </div>
    </form>
  );
}
