import { describe, expect, it } from "vitest";

import type { PeriodicSummary, ReportingDeadline } from "./api";
import { deadlineState } from "./reporting";

const deadline: ReportingDeadline = {
  kind: "quarterly",
  period_start: "2026-01-01",
  period_end: "2026-03-31",
  due_date: "2026-04-30",
  label: "T1",
};
const report = {
  id: "r1",
  kind: "quarterly",
  period_start: "2026-01-01",
  period_end: "2026-03-31",
  title: "T1",
  status: "approved",
  version: 2,
  updated_at: "2026-04-20T10:00:00Z",
} as PeriodicSummary;

describe("deadlineState", () => {
  it("classe les échéances", () => {
    expect(deadlineState(deadline, [], "2026-03-01").state).toBe("upcoming");
    expect(deadlineState(deadline, [], "2026-04-20").state).toBe("soon");
    expect(deadlineState(deadline, [report], "2026-05-02")).toEqual({ state: "late", report });
    const sent = { ...report, sent_at: "2026-05-03T08:00:00Z" };
    expect(deadlineState(deadline, [sent], "2026-05-04").state).toBe("sent");
  });
});
