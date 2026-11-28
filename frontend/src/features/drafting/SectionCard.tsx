import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useId, useState } from "react";
import { useTranslation } from "react-i18next";

import { LazyRichEditor as RichEditor } from "@/components/LazyRichEditor";
import { Markdown } from "@/components/Markdown";
import { Badge, Button, ErrorText } from "@/components/ui";
import { useJob } from "@/features/projects/useJob";
import { draftingApi, type DraftSection, type DraftVersion } from "@/lib/drafting";
import { draftingKey, draftVersionsQuery } from "@/lib/queries";

const STATUS_TONE = { todo: "neutral", proposed: "warning", validated: "success" } as const;

const NOTE_TONE = {
  amber: "border-amber-200 bg-amber-50 text-amber-900",
  sky: "border-sky-200 bg-sky-50 text-sky-900",
};

/** Ce que l'IA signale avec son texte : faits à vérifier, questions pour compléter. */
function Notes({
  title,
  items,
  tone,
}: {
  title: string;
  items: string[];
  tone: keyof typeof NOTE_TONE;
}) {
  if (!items.length) return null;
  return (
    <div className={`mt-3 rounded-md border p-3 text-sm ${NOTE_TONE[tone]}`}>
      <p className="font-medium">{title}</p>
      <ul className="mt-1 list-disc pl-5">
        {items.map((item, index) => (
          <li key={index}>{item}</li>
        ))}
      </ul>
    </div>
  );
}

/**
 * Une section du brouillon : son texte validé, la proposition en attente, la rédaction par l'IA,
 * l'écriture à la main et l'historique des versions. Un texte n'entre dans le document qu'une
 * fois validé.
 */
export function SectionCard({
  orgId,
  draftId,
  section,
  canWrite,
  canValidate,
}: {
  orgId: string;
  draftId: string;
  section: DraftSection;
  canWrite: boolean;
  canValidate: boolean;
}) {
  const { t, i18n } = useTranslation();
  const headingId = useId();
  const queryClient = useQueryClient();
  const [mode, setMode] = useState<"ai" | "write" | null>(null);
  const [instructions, setInstructions] = useState("");
  const [text, setText] = useState("");
  const [showVersions, setShowVersions] = useState(false);
  const proposal = section.proposal;
  const dates = new Intl.DateTimeFormat(i18n.language, { dateStyle: "medium", timeStyle: "short" });

  const refresh = async () => {
    await queryClient.invalidateQueries({ queryKey: draftingKey(orgId) });
    // Une rédaction par l'IA prend un crédit de l'option.
    await queryClient.invalidateQueries({ queryKey: ["orgs", orgId, "billing"] });
  };
  const job = useJob(orgId, refresh);
  const generate = useMutation({
    mutationFn: () => draftingApi.generate(orgId, draftId, section.id, instructions),
    onSuccess: (started) => {
      setMode(null);
      setInstructions("");
      job.start(started);
    },
  });
  // Un texte écrit à la main devient une proposition ; qui a le droit de valider peut le faire
  // entrer dans le document du même geste.
  const write = useMutation({
    mutationFn: async (validate: boolean) => {
      await draftingApi.propose(orgId, draftId, section.id, text);
      if (validate) await draftingApi.accept(orgId, draftId, section.id);
    },
    onSuccess: () => setMode(null),
    onSettled: refresh,
  });
  const accept = useMutation({
    mutationFn: () => draftingApi.accept(orgId, draftId, section.id),
    onSuccess: refresh,
  });
  const reject = useMutation({
    mutationFn: () => draftingApi.reject(orgId, draftId, section.id),
    onSuccess: refresh,
  });
  const versions = useQuery({
    ...draftVersionsQuery(orgId, draftId, section.id),
    enabled: showVersions,
  });
  const drafting = generate.isPending || job.running;
  const deciding = accept.isPending || reject.isPending || write.isPending;

  const startWriting = () => {
    // On repart de la proposition en attente, sinon du texte validé.
    setText(proposal?.content ?? section.content);
    setMode("write");
  };
  const versionLine = (version: DraftVersion) =>
    [
      t("drafting.version", { number: version.number }),
      t(`drafting.origin.${version.origin}`),
      dates.format(new Date(version.created_at)),
    ].join(" · ");

  return (
    <article
      aria-labelledby={headingId}
      className="rounded-lg border border-slate-200 bg-white p-5 shadow-sm"
    >
      <div className="flex flex-wrap items-center gap-2">
        <h2 id={headingId} className="min-w-0 flex-1 text-base font-semibold text-brand-800">
          {section.position}. {section.title}
        </h2>
        <Badge tone={STATUS_TONE[section.status]}>{t(`drafting.status.${section.status}`)}</Badge>
      </div>
      {section.guidance && <p className="mt-1 text-sm text-slate-500">{section.guidance}</p>}

      {mode === "write" ? (
        <div className="mt-4 space-y-2">
          <RichEditor label={section.title} value={text} onChange={setText} />
          <p className="text-xs text-slate-500">
            {t(canValidate ? "drafting.manual.hintValidator" : "drafting.manual.hint")}
          </p>
          <div className="flex flex-wrap gap-2">
            {canValidate && (
              <Button onClick={() => write.mutate(true)} disabled={!text.trim() || write.isPending}>
                {t("drafting.manual.validate")}
              </Button>
            )}
            <Button
              variant={canValidate ? "ghost" : "primary"}
              onClick={() => write.mutate(false)}
              disabled={!text.trim() || write.isPending}
            >
              {t(canValidate ? "drafting.manual.keep" : "drafting.manual.propose")}
            </Button>
            <Button variant="ghost" onClick={() => setMode(null)}>
              {t("common.cancel")}
            </Button>
          </div>
        </div>
      ) : (
        <>
          {proposal && (
            <div className="mt-4 rounded-md border border-amber-300 bg-white p-4">
              <p className="text-sm font-semibold text-amber-900">{t("drafting.proposal.title")}</p>
              <p className="text-xs text-slate-600">{versionLine(proposal)}</p>
              {proposal.instructions && (
                <p className="mt-1 text-xs text-slate-600">
                  {t("drafting.proposal.instructions")} : {proposal.instructions}
                </p>
              )}
              <div className="mt-3">
                <Markdown source={proposal.content} />
              </div>
              <Notes
                title={t("drafting.proposal.toVerify")}
                items={proposal.to_verify}
                tone="sky"
              />
              <Notes
                title={t("drafting.proposal.questions")}
                items={proposal.questions}
                tone="amber"
              />
              {canWrite && (
                <div className="mt-3 flex flex-wrap items-center gap-2">
                  {canValidate && (
                    <Button onClick={() => accept.mutate()} disabled={deciding}>
                      {t("drafting.proposal.accept")}
                    </Button>
                  )}
                  <Button variant="ghost" onClick={startWriting} disabled={deciding}>
                    {t("drafting.proposal.edit")}
                  </Button>
                  <Button variant="danger" onClick={() => reject.mutate()} disabled={deciding}>
                    {t("drafting.proposal.reject")}
                  </Button>
                </div>
              )}
              {canWrite && !canValidate && (
                <p className="mt-2 text-xs text-slate-600">{t("drafting.proposal.awaiting")}</p>
              )}
            </div>
          )}

          {section.content ? (
            proposal ? (
              <details className="mt-4 text-sm">
                <summary className="cursor-pointer font-medium text-slate-700">
                  {t("drafting.validatedText")}
                </summary>
                <div className="mt-2">
                  <Markdown source={section.content} />
                </div>
              </details>
            ) : (
              <div className="mt-4">
                <Markdown source={section.content} />
              </div>
            )
          ) : (
            !proposal && <p className="mt-4 text-sm text-slate-400">{t("drafting.noText")}</p>
          )}

          <div className="mt-4 flex flex-wrap items-center gap-2 border-t border-slate-100 pt-3">
            {canWrite && (
              <Button
                variant="ghost"
                onClick={() => setMode(mode === "ai" ? null : "ai")}
                disabled={drafting}
              >
                ✨ {t(proposal || section.content ? "drafting.ai.rewrite" : "drafting.ai.write")}
              </Button>
            )}
            {canWrite && !proposal && (
              <Button variant="ghost" onClick={startWriting} disabled={drafting}>
                {t(section.content ? "drafting.manual.edit" : "drafting.manual.write")}
              </Button>
            )}
            <span className="flex-1" />
            <button
              type="button"
              className="text-sm font-medium text-brand-700 hover:underline"
              aria-expanded={showVersions}
              onClick={() => setShowVersions(!showVersions)}
            >
              {showVersions ? "▾" : "▸"} {t("drafting.versions")}
            </button>
          </div>

          {mode === "ai" && (
            <div className="mt-2 space-y-2 rounded-md bg-slate-50 p-3">
              <label className="block text-xs font-medium text-slate-700">
                {t("drafting.ai.instructions")}
                <textarea
                  className="mt-1 w-full rounded-md border border-slate-300 bg-white px-2 py-1.5 text-sm font-normal"
                  rows={2}
                  maxLength={2000}
                  placeholder={t("drafting.ai.instructionsPlaceholder")}
                  value={instructions}
                  onChange={(e) => setInstructions(e.target.value)}
                />
              </label>
              <p className="text-xs text-slate-500">{t("drafting.ai.cost")}</p>
              <div className="flex flex-wrap gap-2">
                <Button onClick={() => generate.mutate()} disabled={drafting}>
                  ✨ {t("drafting.ai.start")}
                </Button>
                <Button variant="ghost" onClick={() => setMode(null)}>
                  {t("common.cancel")}
                </Button>
              </div>
            </div>
          )}
          {drafting && (
            <p role="status" className="mt-2 text-sm text-slate-600">
              {t("drafting.ai.running")}
            </p>
          )}

          {showVersions && versions.data && (
            <ul className="mt-2 space-y-1 text-xs text-slate-600">
              {versions.data.map((version) => (
                <li key={version.id}>
                  <details>
                    <summary className="cursor-pointer">
                      {versionLine(version)} · {t(`drafting.state.${version.state}`)}
                    </summary>
                    <div className="mt-2 mb-3 rounded-md bg-slate-50 p-3">
                      <Markdown source={version.content} />
                    </div>
                  </details>
                </li>
              ))}
              {versions.data.length === 0 && <li>{t("drafting.noVersions")}</li>}
            </ul>
          )}
          {showVersions && <ErrorText error={versions.error} />}
        </>
      )}
      <ErrorText
        error={generate.error ?? job.error ?? write.error ?? accept.error ?? reject.error}
      />
    </article>
  );
}
