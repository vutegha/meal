import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { type ReactNode, useState } from "react";
import { useTranslation } from "react-i18next";

import { Card, ErrorText, PageHeader } from "@/components/ui";
import type { MemberCommitments } from "@/lib/api";
import { commitmentsQuery } from "@/lib/queries";
import { initials } from "@/lib/schedule";

import { useCurrentOrg } from "./useCurrentOrg";

const PERIODS = [30, 90, 180, 365];

/** Engagements tenus par chaque membre visible : chiffres bruts, ni note ni classement. */
export function CommitmentsPage() {
  const { t } = useTranslation();
  const { orgId, role } = useCurrentOrg();
  const [days, setDays] = useState(90);
  const data = useQuery(commitmentsQuery(orgId, days));
  const team = role === "admin" || role === "project_manager";

  return (
    <>
      <PageHeader
        title={t(team ? "commitments.titleTeam" : "commitments.titleOwn")}
        description={
          <>
            <p>{t("commitments.intro")}</p>
            <p className="mt-1.5 text-xs text-slate-500">{t("commitments.visibility")}</p>
          </>
        }
        actions={
          <label className="inline-flex items-center gap-2 text-sm">
            <span className="text-slate-600">{t("commitments.period")}</span>
            <select
              className="h-9 rounded-lg border border-slate-200 bg-white px-2.5 text-sm shadow-sm"
              value={days}
              onChange={(e) => setDays(Number(e.target.value))}
            >
              {PERIODS.map((n) => (
                <option key={n} value={n}>
                  {t("commitments.days", { count: n })}
                </option>
              ))}
            </select>
          </label>
        }
      />
      <ErrorText error={data.error} />
      {data.isPending && <p className="text-sm text-slate-500">{t("common.loading")}</p>}
      {data.data && !data.data.enabled && (
        <Card>
          <p className="text-sm text-slate-600">{t("commitments.disabled")}</p>
        </Card>
      )}
      {data.data?.enabled && (
        <ul className="grid gap-4 lg:grid-cols-2">
          {data.data.members.map((m) => (
            <MemberSheet key={m.user_id} orgId={orgId} member={m} />
          ))}
        </ul>
      )}
    </>
  );
}

function MemberSheet({ orgId, member }: { orgId: string; member: MemberCommitments }) {
  const { t } = useTranslation();
  const a = member.activities;
  const f = member.feedback;
  const p = member.produced;
  const assigned = a.on_time + a.late + a.overdue + a.ongoing;
  const empty =
    assigned === 0 &&
    member.indicators.due === 0 &&
    f.on_time + f.late + f.overdue === 0 &&
    p.executions + p.tors + p.reports === 0;
  return (
    <li className="rounded-xl border border-slate-200/80 bg-white p-5 shadow-[0_1px_2px_rgba(23,36,42,0.04),0_1px_3px_rgba(23,36,42,0.06)]">
      <div className="flex items-center gap-3">
        <span className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-brand-50 text-xs font-semibold text-brand-800">
          {initials(member.full_name)}
        </span>
        <div className="min-w-0">
          <Link
            to="/orgs/$orgId/people/$userId"
            params={{ orgId, userId: member.user_id }}
            className="block truncate font-semibold text-slate-900 hover:text-brand-700 hover:underline"
          >
            {member.full_name}
          </Link>
          <p className="text-xs text-slate-500">{t(`roles.${member.role}`)}</p>
        </div>
      </div>
      {empty ? (
        <p className="mt-3 text-sm text-slate-500">{t("commitments.nothing")}</p>
      ) : (
        <dl className="mt-3 space-y-3 text-sm">
          {assigned > 0 && (
            <Row label={t("commitments.activities")}>
              <Chip tone="good" value={a.on_time} label={t("commitments.onTime")} />
              <Chip tone="warn" value={a.late} label={t("commitments.late")} />
              <Chip tone="bad" value={a.overdue} label={t("commitments.overdue")} />
              <Chip tone="neutral" value={a.ongoing} label={t("commitments.ongoing")} />
              {a.average_delay_days > 0 && (
                <span className="text-xs text-slate-500">
                  {t("commitments.delay", { days: a.average_delay_days })}
                </span>
              )}
            </Row>
          )}
          {member.indicators.due > 0 && (
            <Row label={t("commitments.indicators")}>
              <span className="text-slate-700">
                {t("commitments.entered", {
                  entered: member.indicators.entered,
                  due: member.indicators.due,
                })}
              </span>
            </Row>
          )}
          {f.on_time + f.late + f.overdue > 0 && (
            <Row label={t("commitments.feedback")}>
              <Chip tone="good" value={f.on_time} label={t("commitments.onTime")} />
              <Chip tone="warn" value={f.late} label={t("commitments.late")} />
              <Chip tone="bad" value={f.overdue} label={t("commitments.overdue")} />
            </Row>
          )}
          <Row label={t("commitments.produced")}>
            <span className="text-slate-700">
              {p.executions} {t("commitments.executions")} · {p.tors} {t("commitments.tors")} ·{" "}
              {p.reports} {t("commitments.reports")}
            </span>
          </Row>
        </dl>
      )}
    </li>
  );
}

function Row({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div>
      <dt className="text-xs font-medium text-slate-500">{label}</dt>
      <dd className="mt-1 flex flex-wrap items-center gap-1.5">{children}</dd>
    </div>
  );
}

const TONES = {
  good: "bg-emerald-50 text-emerald-800",
  warn: "bg-mango-50 text-mango-700",
  bad: "bg-red-50 text-red-700",
  neutral: "bg-slate-100 text-slate-700",
};

function Chip({ tone, value, label }: { tone: keyof typeof TONES; value: number; label: string }) {
  if (value === 0) return null;
  return (
    <span className={`rounded-full px-2 py-0.5 text-xs font-medium ${TONES[tone]}`}>
      {value} {label}
    </span>
  );
}
