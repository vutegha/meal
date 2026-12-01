import { useMutation } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";
import { useTranslation } from "react-i18next";

import { Markdown } from "@/components/Markdown";
import { Button, Card, ErrorText } from "@/components/ui";
import { aiApi, type ProjectAnswer } from "@/lib/api";
import { useOnline } from "@/lib/useOnline";

interface Exchange {
  question: string;
  answer: ProjectAnswer;
}

/**
 * « Demander au projet » : une question en langage courant, une réponse appuyée sur les chiffres
 * calculés par l'application et les documents du projet, avec ses sources.
 */
export function AskProject({ orgId, projectId }: { orgId: string; projectId: string }) {
  const { t } = useTranslation();
  const online = useOnline();
  const [question, setQuestion] = useState("");
  const [history, setHistory] = useState<Exchange[]>([]);
  const ask = useMutation({
    mutationFn: (q: string) => aiApi.ask(orgId, projectId, q),
    onSuccess: (answer, q) => {
      setHistory((h) => [{ question: q, answer }, ...h].slice(0, 5));
      setQuestion("");
    },
  });
  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (question.trim().length >= 5) ask.mutate(question.trim());
  };

  return (
    <Card title={`✨ ${t("ask.title")}`}>
      <form onSubmit={submit} className="flex flex-col gap-2 sm:flex-row">
        <input
          aria-label={t("ask.title")}
          className="min-w-0 flex-1 rounded-md border border-slate-300 px-3 py-2 text-sm"
          placeholder={t("ask.placeholder")}
          maxLength={500}
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
        />
        <Button type="submit" disabled={ask.isPending || !online || question.trim().length < 5}>
          {ask.isPending ? t("ask.running") : t("ask.run")}
        </Button>
      </form>
      <p className="mt-2 text-xs text-slate-500">{t("ask.hint")}</p>
      <ErrorText error={ask.error} />
      {history.map(({ question: q, answer }, index) => (
        <div key={index} className="mt-4 border-t border-slate-100 pt-3">
          <p className="mb-2 text-sm font-medium text-slate-900">{q}</p>
          {answer.unknown && (
            <p className="mb-2 rounded-md bg-amber-50 px-3 py-1.5 text-xs text-amber-900">
              {t("ask.unknown")}
            </p>
          )}
          <Markdown source={answer.answer} />
          {answer.sources.length > 0 && (
            <p className="mt-2 text-xs text-slate-500">
              {t("ask.sources")} {answer.sources.map((s) => `[${s.ref}] ${s.label}`).join(" · ")}
            </p>
          )}
        </div>
      ))}
    </Card>
  );
}
