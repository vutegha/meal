import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { useRef, useState } from "react";
import { useTranslation } from "react-i18next";

import { Button, Card, ErrorText, Field } from "@/components/ui";
import { useCurrentOrg } from "@/features/orgs/useCurrentOrg";
import {
  type KnowledgeItem,
  type KnowledgeKind,
  type KnowledgeUpload,
  type KnowledgeUse,
  torKnowledgeApi,
} from "@/lib/api";
import { permissions } from "@/lib/permissions";
import { torKnowledgeQuery } from "@/lib/queries";

const kindStyles: Record<KnowledgeKind, string> = {
  edit: "bg-sky-100 text-sky-800",
  approved: "bg-emerald-100 text-emerald-800",
  reference: "bg-violet-100 text-violet-800",
  note: "bg-amber-100 text-amber-800",
};

const KINDS: KnowledgeKind[] = ["note", "reference", "approved", "edit"];

function UploadBox({ orgId, onDone }: { orgId: string; onDone: (r: KnowledgeUpload) => void }) {
  const { t } = useTranslation();
  const file = useRef<HTMLInputElement>(null);
  const [useAs, setUseAs] = useState<KnowledgeUse>("model");
  const [donor, setDonor] = useState("");
  const upload = useMutation({
    mutationFn: (selected: File) => torKnowledgeApi.upload(orgId, selected, useAs, donor.trim()),
    onSuccess: (result) => {
      if (file.current) file.current.value = "";
      onDone(result);
    },
  });
  return (
    <div className="space-y-2 rounded-md bg-slate-50 p-3">
      <p className="text-sm font-medium text-slate-800">{t("torKnowledge.uploadTitle")}</p>
      <fieldset className="space-y-1 text-sm">
        {(["model", "context"] as const).map((value) => (
          <label key={value} className="flex items-start gap-2">
            <input
              type="radio"
              name="use_as"
              className="mt-1"
              checked={useAs === value}
              onChange={() => setUseAs(value)}
            />
            <span>
              <span className="font-medium">{t(`torKnowledge.use.${value}`)}</span>
              <span className="block text-xs text-slate-500">
                {t(`torKnowledge.useHint.${value}`)}
              </span>
            </span>
          </label>
        ))}
      </fieldset>
      <Field
        label={t("torKnowledge.donor")}
        hint={t("torKnowledge.donorHint")}
        value={donor}
        maxLength={200}
        onChange={(e) => setDonor(e.target.value)}
      />
      <input
        ref={file}
        type="file"
        aria-label={t("torKnowledge.chooseFile")}
        accept=".docx,.pdf,.txt,.md"
        className="block w-full text-sm"
        disabled={upload.isPending}
        onChange={(e) => {
          const selected = e.target.files?.[0];
          if (selected) upload.mutate(selected);
        }}
      />
      <p className="text-xs text-slate-500">{t("torKnowledge.fileHint")}</p>
      {upload.isPending && <p className="text-xs text-slate-600">{t("torKnowledge.reading")}</p>}
      <ErrorText error={upload.error} />
    </div>
  );
}

function NoteBox({ orgId, onDone }: { orgId: string; onDone: () => void }) {
  const { t } = useTranslation();
  const [content, setContent] = useState("");
  const [donor, setDonor] = useState("");
  const add = useMutation({
    mutationFn: () => torKnowledgeApi.addNote(orgId, content.trim(), donor.trim()),
    onSuccess: () => {
      setContent("");
      onDone();
    },
  });
  return (
    <div className="space-y-2 rounded-md bg-slate-50 p-3">
      <label className="block text-sm font-medium text-slate-800">
        {t("torKnowledge.noteTitle")}
        <textarea
          className="mt-1 w-full rounded-md border border-slate-300 px-2 py-1.5 text-sm font-normal"
          rows={2}
          maxLength={2000}
          placeholder={t("torKnowledge.notePlaceholder")}
          value={content}
          onChange={(e) => setContent(e.target.value)}
        />
      </label>
      <Field
        label={t("torKnowledge.donor")}
        value={donor}
        maxLength={200}
        onChange={(e) => setDonor(e.target.value)}
      />
      <Button onClick={() => add.mutate()} disabled={content.trim().length < 3 || add.isPending}>
        {t("torKnowledge.addNote")}
      </Button>
      <ErrorText error={add.error} />
    </div>
  );
}

function ItemRow({
  orgId,
  item,
  canManage,
  onChange,
}: {
  orgId: string;
  item: KnowledgeItem;
  canManage: boolean;
  onChange: () => Promise<unknown>;
}) {
  const { t, i18n } = useTranslation();
  const [open, setOpen] = useState(false);
  const detail = useQuery({
    queryKey: ["orgs", orgId, "tor-knowledge", item.id],
    queryFn: () => torKnowledgeApi.get(orgId, item.id),
    enabled: open,
  });
  const update = useMutation({
    mutationFn: (active: boolean) => torKnowledgeApi.update(orgId, item.id, { active }),
    onSuccess: onChange,
  });
  const remove = useMutation({
    mutationFn: () => torKnowledgeApi.remove(orgId, item.id),
    onSuccess: onChange,
  });
  const date = new Intl.DateTimeFormat(i18n.language, { dateStyle: "medium" });
  const label =
    item.kind === "reference"
      ? t(`torKnowledge.kind.reference_${item.use_as}`)
      : t(`torKnowledge.kind.${item.kind}`);

  return (
    <li className={`py-2.5 ${item.active ? "" : "opacity-60"}`}>
      <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
        <span className={`rounded px-1.5 py-0.5 text-xs font-medium ${kindStyles[item.kind]}`}>
          {label}
        </span>
        {item.kind !== "note" && <span className="text-sm font-medium">{item.title}</span>}
        {item.validated && item.kind === "edit" && (
          <span className="text-xs text-emerald-700">✓ {t("torKnowledge.validated")}</span>
        )}
        {item.donor && (
          <span className="rounded bg-slate-100 px-1.5 py-0.5 text-xs text-slate-700">
            {item.donor}
          </span>
        )}
        {!item.active && <span className="text-xs text-slate-500">{t("torKnowledge.paused")}</span>}
        <span className="flex-1" />
        <span className="text-xs text-slate-500">
          {t("torKnowledge.used", { count: item.used_count })} ·{" "}
          {date.format(new Date(item.updated_at))}
        </span>
      </div>
      <p className="mt-1 text-sm text-slate-700">{item.preview}</p>
      <div className="mt-1 flex flex-wrap gap-2">
        <button
          className="text-xs font-medium text-brand-700 hover:underline"
          onClick={() => setOpen(!open)}
        >
          {open ? "▾" : "▸"} {t("torKnowledge.show")}
        </button>
        {item.template_id && (
          <Link
            to="/orgs/$orgId/templates"
            params={{ orgId }}
            className="text-xs font-medium text-brand-700 hover:underline"
          >
            {t("torKnowledge.seeTemplate")}
          </Link>
        )}
        {canManage && (
          <>
            <button
              className="text-xs font-medium text-slate-600 hover:underline"
              onClick={() => update.mutate(!item.active)}
              disabled={update.isPending}
            >
              {item.active ? t("torKnowledge.pause") : t("torKnowledge.resume")}
            </button>
            <button
              className="text-xs font-medium text-red-700 hover:underline"
              onClick={() => {
                if (window.confirm(t("torKnowledge.confirmForget"))) remove.mutate();
              }}
              disabled={remove.isPending}
            >
              {t("torKnowledge.forget")}
            </button>
          </>
        )}
      </div>
      {open && detail.data && (
        <div className="mt-2 space-y-2 text-sm">
          {detail.data.before && (
            <div>
              <p className="text-xs font-medium text-slate-500">{t("torKnowledge.before")}</p>
              <p className="whitespace-pre-wrap rounded bg-slate-50 p-2 text-slate-600 line-through decoration-slate-300">
                {detail.data.before}
              </p>
            </div>
          )}
          <div>
            {detail.data.before && (
              <p className="text-xs font-medium text-slate-500">{t("torKnowledge.after")}</p>
            )}
            <p className="max-h-72 overflow-auto whitespace-pre-wrap rounded bg-slate-50 p-2">
              {detail.data.content}
            </p>
          </div>
        </div>
      )}
      <ErrorText error={update.error ?? remove.error ?? detail.error} />
    </li>
  );
}

/** « Ce que Trasséo a appris » : améliorations, TdR approuvés, imports et consignes. */
export function TorKnowledgePanel({ orgId }: { orgId: string }) {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const { role } = useCurrentOrg();
  const canManage = permissions.plan(role);
  const isAdmin = permissions.manageOrg(role);
  const knowledge = useQuery(torKnowledgeQuery(orgId));
  const [adding, setAdding] = useState<"upload" | "note" | null>(null);
  const [uploaded, setUploaded] = useState<KnowledgeUpload | null>(null);
  const [filter, setFilter] = useState<KnowledgeKind | "all">("all");
  const refresh = () =>
    queryClient.invalidateQueries({ queryKey: torKnowledgeQuery(orgId).queryKey });
  const learning = useMutation({
    mutationFn: (enabled: boolean) => torKnowledgeApi.setLearning(orgId, enabled),
    onSuccess: refresh,
  });

  const items = knowledge.data?.items ?? [];
  const shown = filter === "all" ? items : items.filter((item) => item.kind === filter);
  const active = items.filter((item) => item.active).length;

  return (
    <Card title={t("torKnowledge.title")}>
      <p className="text-sm text-slate-600">{t("torKnowledge.intro")}</p>
      {knowledge.data && (
        <p className="mt-2 text-sm font-medium text-slate-800">
          {t("torKnowledge.summary", { count: active })}
        </p>
      )}
      {knowledge.data && (
        <label className="mt-2 flex items-start gap-2 text-sm">
          <input
            type="checkbox"
            className="mt-1"
            checked={knowledge.data.learning}
            disabled={!isAdmin || learning.isPending}
            onChange={(e) => learning.mutate(e.target.checked)}
          />
          <span>
            {t("torKnowledge.learning")}
            <span className="block text-xs text-slate-500">
              {isAdmin ? t("torKnowledge.learningHint") : t("torKnowledge.learningAdminOnly")}
            </span>
          </span>
        </label>
      )}
      <ErrorText error={knowledge.error ?? learning.error} />

      {canManage && (
        <div className="mt-3 flex flex-wrap gap-2">
          <Button
            variant={adding === "upload" ? "primary" : "outline"}
            onClick={() => {
              setUploaded(null);
              setAdding(adding === "upload" ? null : "upload");
            }}
          >
            ⬆ {t("torKnowledge.upload")}
          </Button>
          <Button
            variant={adding === "note" ? "primary" : "outline"}
            onClick={() => setAdding(adding === "note" ? null : "note")}
          >
            ✎ {t("torKnowledge.note")}
          </Button>
        </div>
      )}
      {adding && (
        <div className="mt-2">
          {adding === "upload" ? (
            <UploadBox
              orgId={orgId}
              onDone={async (result) => {
                setUploaded(result);
                setAdding(null);
                await refresh();
              }}
            />
          ) : (
            <NoteBox
              orgId={orgId}
              onDone={async () => {
                setAdding(null);
                await refresh();
              }}
            />
          )}
        </div>
      )}
      {uploaded && (
        <div className="mt-2 rounded-md border border-emerald-200 bg-emerald-50 p-3 text-sm text-emerald-900">
          <p>{t("torKnowledge.uploaded", { name: uploaded.item.title })}</p>
          {uploaded.template && (
            <p className="mt-1">
              {t(
                uploaded.template.is_default
                  ? "torKnowledge.templateDefault"
                  : "torKnowledge.templateCreated",
                { name: uploaded.template.name, count: uploaded.template.sections },
              )}{" "}
              <Link
                to="/orgs/$orgId/templates"
                params={{ orgId }}
                className="font-medium underline"
              >
                {t("torKnowledge.seeTemplate")}
              </Link>
            </p>
          )}
          {uploaded.template_note && (
            <p className="mt-1">{t(`torKnowledge.templateNote.${uploaded.template_note}`)}</p>
          )}
        </div>
      )}

      {items.length > 0 ? (
        <>
          <div className="mt-4 flex flex-wrap gap-1" role="group">
            {(["all", ...KINDS] as const).map((kind) => (
              <button
                key={kind}
                className={`rounded-full px-2.5 py-1 text-xs font-medium ${
                  filter === kind ? "bg-brand-700 text-white" : "bg-slate-100 text-slate-700"
                }`}
                onClick={() => setFilter(kind)}
              >
                {t(`torKnowledge.filter.${kind}`)} (
                {kind === "all" ? items.length : items.filter((i) => i.kind === kind).length})
              </button>
            ))}
          </div>
          <ul className="mt-2 divide-y divide-slate-100">
            {shown.map((item) => (
              <ItemRow
                key={item.id}
                orgId={orgId}
                item={item}
                canManage={canManage}
                onChange={refresh}
              />
            ))}
          </ul>
        </>
      ) : (
        knowledge.data && <p className="mt-3 text-sm text-slate-500">{t("torKnowledge.empty")}</p>
      )}
    </Card>
  );
}
