import { useMutation, useQuery } from "@tanstack/react-query";
import { Link, useParams } from "@tanstack/react-router";
import { useEffect } from "react";
import { useTranslation } from "react-i18next";

import { LanguageSwitcher } from "@/components/LanguageSwitcher";
import { Logo } from "@/components/Logo";
import { Button, ErrorText } from "@/components/ui";
import { IttTable } from "@/features/projects/IttTable";
import { download, type IttStep, sharedApi } from "@/lib/api";
import { formatDate, formatMoney, formatRate } from "@/lib/format";

/**
 * Page de consultation d'un projet pour un bailleur ou un partenaire, ouverte par un lien sans
 * compte : ITT, rapports approuvés (PDF) et, si l'organisation l'a coché, budget. Lecture seule.
 */
export function SharedProjectPage() {
  const { t, i18n } = useTranslation();
  const { token } = useParams({ from: "/partage/$token" });
  const view = useQuery({
    queryKey: ["shared", token, "quarter"],
    queryFn: () => sharedApi.view(token, "quarter"),
    retry: false,
  });
  const report = useMutation({
    mutationFn: ({ id, title }: { id: string; title: string }) =>
      download(sharedApi.reportPath(token, id), `${title}.pdf`),
  });
  useEffect(() => {
    // Page privée : jamais indexée.
    const meta = document.createElement("meta");
    meta.name = "robots";
    meta.content = "noindex, nofollow";
    document.head.appendChild(meta);
    return () => meta.remove();
  }, []);
  const lang = i18n.language;
  const data = view.data;

  return (
    <div className="min-h-screen bg-slate-50">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-6xl items-center justify-between gap-4 px-4 py-3">
          <Link to="/" aria-label={t("app.name")}>
            <Logo className="text-xl [&_svg]:size-7" />
          </Link>
          <div className="flex items-center gap-3">
            <span className="hidden text-xs text-slate-500 sm:inline">{t("shared.readOnly")}</span>
            <LanguageSwitcher />
          </div>
        </div>
      </header>
      <main className="mx-auto max-w-6xl space-y-5 px-4 py-6">
        {view.isLoading && <p className="text-sm text-slate-500">{t("shared.loading")}</p>}
        {view.error && (
          <div className="rounded-xl border border-slate-200 bg-white p-6">
            <h1 className="text-lg font-semibold text-slate-900">{t("shared.unavailable")}</h1>
            <ErrorText error={view.error} />
          </div>
        )}
        {data && (
          <>
            <section className="rounded-xl border border-slate-200/80 bg-white p-5">
              <p className="text-xs font-medium uppercase tracking-wide text-brand-700">
                {data.project.organization}
              </p>
              <h1 className="mt-1 text-xl font-semibold text-slate-900">
                <span className="font-mono text-slate-500">{data.project.code}</span>{" "}
                {data.project.title}
              </h1>
              <dl className="mt-3 grid gap-x-6 gap-y-1 text-sm text-slate-700 sm:grid-cols-3">
                {data.project.donor && (
                  <div>
                    <dt className="text-xs text-slate-500">{t("shared.donor")}</dt>
                    <dd>{data.project.donor}</dd>
                  </div>
                )}
                {data.project.start_date && data.project.end_date && (
                  <div>
                    <dt className="text-xs text-slate-500">{t("shared.period")}</dt>
                    <dd>
                      {formatDate(data.project.start_date, lang)} –{" "}
                      {formatDate(data.project.end_date, lang)}
                    </dd>
                  </div>
                )}
                {data.project.zones.length > 0 && (
                  <div>
                    <dt className="text-xs text-slate-500">{t("shared.zones")}</dt>
                    <dd>{data.project.zones.join(", ")}</dd>
                  </div>
                )}
              </dl>
              {data.project.description && (
                <p className="mt-3 max-w-3xl whitespace-pre-line text-sm text-slate-600">
                  {data.project.description}
                </p>
              )}
              <p className="mt-3 text-xs text-slate-500">
                {t("shared.sharedWith", {
                  label: data.label,
                  date: formatDate(data.expires_at, lang),
                })}
              </p>
            </section>

            <section className="rounded-xl border border-slate-200/80 bg-white p-5">
              <h2 className="mb-3 text-base font-semibold text-slate-900">{t("shared.itt")}</h2>
              <IttTable
                initial={data.itt}
                source={{
                  queryKey: ["shared", token, "itt"],
                  load: async (step: IttStep) => (await sharedApi.view(token, step)).itt,
                  exportFile: (step, format) =>
                    download(
                      sharedApi.ittPath(token, step, format),
                      `itt-${data.project.code}.${format}`,
                    ),
                }}
              />
            </section>

            {data.reports && (
              <section className="rounded-xl border border-slate-200/80 bg-white p-5">
                <h2 className="text-base font-semibold text-slate-900">{t("shared.reports")}</h2>
                {data.reports.length === 0 ? (
                  <p className="mt-2 text-sm text-slate-500">{t("shared.noReports")}</p>
                ) : (
                  <ul className="mt-3 divide-y divide-slate-100">
                    {data.reports.map((r) => (
                      <li key={r.id} className="flex flex-wrap items-center gap-3 py-2">
                        <div className="min-w-0 flex-1">
                          <p className="text-sm font-medium text-slate-900">{r.title}</p>
                          <p className="text-xs text-slate-500">
                            {formatDate(r.period_start, lang)} – {formatDate(r.period_end, lang)}
                            {r.sent_at &&
                              ` · ${t("shared.sentOn", { date: formatDate(r.sent_at, lang) })}`}
                          </p>
                        </div>
                        <Button
                          size="sm"
                          variant="outline"
                          disabled={report.isPending}
                          onClick={() => report.mutate({ id: r.id, title: r.title })}
                        >
                          ⬇ PDF
                        </Button>
                      </li>
                    ))}
                  </ul>
                )}
                <ErrorText error={report.error} />
              </section>
            )}

            {data.budget && (
              <section className="rounded-xl border border-slate-200/80 bg-white p-5">
                <h2 className="text-base font-semibold text-slate-900">{t("shared.budget")}</h2>
                <dl className="mt-3 grid gap-3 text-sm sm:grid-cols-3">
                  <div>
                    <dt className="text-xs text-slate-500">{t("shared.planned")}</dt>
                    <dd className="text-lg font-semibold tabular-nums">
                      {formatMoney(data.budget.planned, data.budget.currency, lang)}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-xs text-slate-500">{t("shared.spent")}</dt>
                    <dd className="text-lg font-semibold tabular-nums">
                      {formatMoney(data.budget.spent, data.budget.currency, lang)}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-xs text-slate-500">{t("shared.executionRate")}</dt>
                    <dd className="text-lg font-semibold tabular-nums">
                      {formatRate(data.budget.execution_rate, lang)}
                    </dd>
                  </div>
                </dl>
                {data.budget.by_activity.length > 0 && (
                  <table className="mt-4 w-full text-left text-sm">
                    <thead className="text-xs text-slate-500">
                      <tr>
                        <th className="py-1 pr-3 font-medium">{t("shared.activity")}</th>
                        <th className="py-1 pr-3 text-right font-medium">{t("shared.planned")}</th>
                        <th className="py-1 pr-3 text-right font-medium">{t("shared.spent")}</th>
                        <th className="py-1 text-right font-medium">%</th>
                      </tr>
                    </thead>
                    <tbody>
                      {data.budget.by_activity.map((a) => (
                        <tr key={a.activity_id ?? a.code} className="border-t border-slate-100">
                          <td className="py-1 pr-3">
                            <span className="font-mono text-slate-500">{a.code}</span> {a.title}
                          </td>
                          <td className="py-1 pr-3 text-right tabular-nums">
                            {formatMoney(a.planned, data.budget!.currency, lang)}
                          </td>
                          <td className="py-1 pr-3 text-right tabular-nums">
                            {formatMoney(a.spent, data.budget!.currency, lang)}
                          </td>
                          <td className="py-1 text-right tabular-nums">
                            {formatRate(a.execution_rate, lang)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                )}
              </section>
            )}
            <p className="text-center text-xs text-slate-400">{t("shared.footer")}</p>
          </>
        )}
      </main>
    </div>
  );
}
