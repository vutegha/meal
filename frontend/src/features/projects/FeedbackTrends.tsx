import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { Button, Card, ErrorText } from "@/components/ui";
import { accountabilityApi, type FeedbackTrends } from "@/lib/api";
import { formatDate } from "@/lib/format";
import { feedbackTrendsQuery } from "@/lib/queries";
import { useOnline } from "@/lib/useOnline";

import { JobProgress } from "./JobProgress";
import { useJob } from "./useJob";

type Lesson = FeedbackTrends["lessons"][number];

function LessonProposal({
  orgId,
  projectId,
  lesson,
  canPlan,
}: {
  orgId: string;
  projectId: string;
  lesson: Lesson;
  canPlan: boolean;
}) {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const add = useMutation({
    mutationFn: () =>
      accountabilityApi.addLesson(orgId, projectId, {
        ...lesson,
        tags: [t("feedback.trends.lessonTag")],
        activity_id: null,
        source_report_id: null,
      }),
    onSuccess: () =>
      queryClient.invalidateQueries({ queryKey: ["orgs", orgId, "projects", projectId] }),
  });
  return (
    <li className="rounded-md border border-slate-200 p-3">
      <p className="font-medium text-slate-900">{lesson.title}</p>
      <p className="mt-1 text-slate-700">{lesson.description}</p>
      <p className="mt-1 text-slate-700">
        <span className="font-medium">{t("feedback.trends.recommendation")} </span>
        {lesson.recommendation}
      </p>
      {canPlan &&
        (add.isSuccess ? (
          <p role="status" className="mt-2 text-xs text-brand-700">
            {t("feedback.trends.lessonAdded")}
          </p>
        ) : (
          <Button
            variant="ghost"
            className="mt-2"
            onClick={() => add.mutate()}
            disabled={add.isPending}
          >
            + {t("feedback.trends.addLesson")}
          </Button>
        ))}
      <ErrorText error={add.error} />
    </li>
  );
}

/**
 * Tendances des retours : thèmes, signaux faibles et leçons proposées par l'IA à partir des
 * retours non sensibles de la période (les retours sensibles ne sont que comptés).
 */
export function FeedbackTrendsCard({
  orgId,
  projectId,
  canPlan,
}: {
  orgId: string;
  projectId: string;
  canPlan: boolean;
}) {
  const { t, i18n } = useTranslation();
  const lang = i18n.language;
  const online = useOnline();
  const queryClient = useQueryClient();
  const query = feedbackTrendsQuery(orgId, projectId);
  const trends = useQuery(query);
  const [open, setOpen] = useState(false);
  const job = useJob(orgId, () => queryClient.invalidateQueries({ queryKey: query.queryKey }));
  const start = useMutation({
    mutationFn: () => accountabilityApi.startFeedbackTrends(orgId, projectId),
    onSuccess: (started) => {
      setOpen(true);
      job.start(started);
    },
  });
  const busy = start.isPending || job.running;
  const data = trends.data;
  if (!data && !canPlan) return null;

  return (
    <Card title={t("feedback.trends.title")}>
      {!data && !busy && <p className="text-sm text-slate-600">{t("feedback.trends.intro")}</p>}
      {data && (
        <div className="space-y-3 text-sm">
          <p className="text-xs text-slate-500">
            {t("feedback.trends.period", {
              start: formatDate(data.period_start, lang),
              end: formatDate(data.period_end, lang),
              count: data.analysed,
              sensitive: data.sensitive,
            })}
          </p>
          {data.analysed === 0 ? (
            <p className="text-slate-600">{t("feedback.trends.empty")}</p>
          ) : (
            <>
              <p className="text-slate-700">{data.overview}</p>
              {(open ? data.themes : data.themes.slice(0, 3)).map((theme) => (
                <div key={theme.title} className="rounded-md bg-slate-50 p-3">
                  <p className="font-medium text-slate-900">
                    {theme.title}{" "}
                    <span className="font-normal text-slate-500">
                      · {t("feedback.trends.count", { count: theme.references.length })}
                    </span>
                    {theme.weak_signal && (
                      <span className="ml-2 rounded-full bg-amber-100 px-2 py-0.5 text-xs font-medium text-amber-900">
                        {t("feedback.trends.weakSignal")}
                      </span>
                    )}
                  </p>
                  <p className="mt-1 text-slate-700">{theme.summary}</p>
                  {theme.locations.length > 0 && (
                    <p className="mt-1 text-xs text-slate-500">
                      {t("feedback.trends.locations")} {theme.locations.join(", ")}
                    </p>
                  )}
                  <p className="mt-1 text-xs text-slate-500">{theme.references.join(", ")}</p>
                </div>
              ))}
              {data.lessons.length > 0 && open && (
                <div>
                  <p className="mb-2 font-medium text-slate-900">{t("feedback.trends.lessons")}</p>
                  <ul className="space-y-2">
                    {data.lessons.map((lesson) => (
                      <LessonProposal
                        key={lesson.title}
                        orgId={orgId}
                        projectId={projectId}
                        lesson={lesson}
                        canPlan={canPlan}
                      />
                    ))}
                  </ul>
                </div>
              )}
              {(data.themes.length > 3 || data.lessons.length > 0) && (
                <button
                  type="button"
                  className="text-sm text-brand-700 hover:underline"
                  onClick={() => setOpen((o) => !o)}
                >
                  {open ? t("feedback.trends.less") : t("feedback.trends.more")}
                </button>
              )}
              <p className="text-xs text-slate-500">{t("feedback.trends.hint")}</p>
            </>
          )}
        </div>
      )}
      {busy && <JobProgress className="mt-3" label={t("feedback.trends.running")} job={job.job} />}
      <ErrorText error={start.error ?? job.error ?? trends.error} />
      {canPlan && (
        <div className="mt-3">
          <Button
            variant={data ? "ghost" : "primary"}
            onClick={() => start.mutate()}
            disabled={busy || !online}
          >
            ✨ {t(data ? "feedback.trends.again" : "feedback.trends.run")}
          </Button>
        </div>
      )}
    </Card>
  );
}
