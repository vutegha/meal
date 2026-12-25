import { infiniteQueryOptions, keepPreviousData, queryOptions } from "@tanstack/react-query";

import {
  accountabilityApi,
  aiApi,
  api,
  chatApi,
  type CommentTarget,
  dashboardApi,
  type DashboardFilters,
  type ExecutionFilters,
  executionsApi,
  type FeedbackFilters,
  type IttStep,
  type SubmissionFilters,
  myDayApi,
  notificationsApi,
  periodicApi,
  profilesApi,
  projectsApi,
  recordingsApi,
  reportsApi,
  tasksApi,
  templatesApi,
  type TimesheetFilter,
  timesheetApi,
  torApi,
  torKnowledgeApi,
} from "./api";
import {
  type AdminAuditFilters,
  type AdminFilters,
  adminApi,
  type AdminPaymentFilters,
  type AdminUserFilters,
  billingApi,
} from "./billing";
import { formsApi } from "./formsApi";

export const meQuery = queryOptions({ queryKey: ["me"], queryFn: api.me });

export const membersQuery = (orgId: string) =>
  queryOptions({ queryKey: ["orgs", orgId, "members"], queryFn: () => api.members(orgId) });

export const AUDIT_PAGE = 50;

export const auditQuery = (orgId: string, action = "", page = 0) =>
  queryOptions({
    queryKey: ["orgs", orgId, "audit", action, page],
    queryFn: () => api.audit(orgId, { action, offset: page * AUDIT_PAGE, limit: AUDIT_PAGE }),
  });

export const projectsQuery = (orgId: string) =>
  queryOptions({ queryKey: ["orgs", orgId, "projects"], queryFn: () => projectsApi.list(orgId) });

export const projectKey = (orgId: string, projectId: string) => [
  "orgs",
  orgId,
  "projects",
  projectId,
];

export const projectQuery = (orgId: string, projectId: string) =>
  queryOptions({
    queryKey: projectKey(orgId, projectId),
    queryFn: () => projectsApi.get(orgId, projectId),
  });

export const logframeQuery = (orgId: string, projectId: string) =>
  queryOptions({
    queryKey: [...projectKey(orgId, projectId), "logframe"],
    queryFn: () => projectsApi.logframe(orgId, projectId),
  });

export const teamQuery = (orgId: string, projectId: string) =>
  queryOptions({
    queryKey: [...projectKey(orgId, projectId), "team"],
    queryFn: () => projectsApi.team(orgId, projectId),
  });

export const checkQuery = (orgId: string, projectId: string) =>
  queryOptions({
    queryKey: [...projectKey(orgId, projectId), "check"],
    queryFn: () => projectsApi.check(orgId, projectId),
  });

export const budgetLinesQuery = (orgId: string, projectId: string) =>
  queryOptions({
    queryKey: [...projectKey(orgId, projectId), "budget-lines"],
    queryFn: () => projectsApi.budgetLines(orgId, projectId),
  });

export const budgetSummaryQuery = (orgId: string, projectId: string) =>
  queryOptions({
    queryKey: [...projectKey(orgId, projectId), "budget-summary"],
    queryFn: () => projectsApi.budgetSummary(orgId, projectId),
  });

export const ittQuery = (orgId: string, projectId: string, step: IttStep) =>
  queryOptions({
    queryKey: [...projectKey(orgId, projectId), "itt", step],
    queryFn: () => projectsApi.itt(orgId, projectId, step),
  });

export const indicatorsQuery = (orgId: string, projectId: string) =>
  queryOptions({
    queryKey: [...projectKey(orgId, projectId), "indicators"],
    queryFn: () => projectsApi.indicators(orgId, projectId),
  });

export const documentsQuery = (orgId: string, projectId: string) =>
  queryOptions({
    queryKey: [...projectKey(orgId, projectId), "documents"],
    queryFn: () => aiApi.documents(orgId, projectId),
    // Pages scannées en cours de lecture par le worker : on suit leur avancement.
    refetchInterval: (query) => (query.state.data?.some((d) => d.status === "ocr") ? 4000 : false),
  });

export const proposalsQuery = (orgId: string, projectId: string) =>
  queryOptions({
    queryKey: [...projectKey(orgId, projectId), "proposals"],
    queryFn: () => aiApi.proposals(orgId, projectId),
  });

export const torsQuery = (orgId: string, projectId: string) =>
  queryOptions({
    queryKey: [...projectKey(orgId, projectId), "tors"],
    queryFn: () => torApi.list(orgId, projectId),
  });

export const torKnowledgeQuery = (orgId: string) =>
  queryOptions({
    queryKey: ["orgs", orgId, "tor-knowledge"],
    queryFn: () => torKnowledgeApi.list(orgId),
  });

export const torQuery = (orgId: string, projectId: string, torId: string) =>
  queryOptions({
    queryKey: [...projectKey(orgId, projectId), "tors", torId],
    queryFn: () => torApi.get(orgId, projectId, torId),
  });

export const torVersionsQuery = (orgId: string, projectId: string, torId: string) =>
  queryOptions({
    queryKey: [...projectKey(orgId, projectId), "tors", torId, "versions"],
    queryFn: () => torApi.versions(orgId, projectId, torId),
  });

export const recordingsQuery = (orgId: string, projectId: string, activityId: string) =>
  queryOptions({
    queryKey: [...projectKey(orgId, projectId), "recordings", activityId],
    queryFn: () => recordingsApi.list(orgId, projectId, activityId),
  });

export const executionsQuery = (orgId: string, projectId: string, filters: ExecutionFilters = {}) =>
  queryOptions({
    queryKey: [...projectKey(orgId, projectId), "executions", "list", filters],
    queryFn: () => executionsApi.list(orgId, projectId, filters),
    placeholderData: keepPreviousData,
  });

export const executionsSummaryQuery = (orgId: string, projectId: string) =>
  queryOptions({
    queryKey: [...projectKey(orgId, projectId), "executions", "summary"],
    queryFn: () => executionsApi.summary(orgId, projectId),
  });

export const executionQuery = (orgId: string, projectId: string, executionId: string) =>
  queryOptions({
    queryKey: [...projectKey(orgId, projectId), "executions", executionId],
    queryFn: () => executionsApi.get(orgId, projectId, executionId),
  });

export const pendingDocumentsQuery = (orgId: string, projectId: string) =>
  queryOptions({
    queryKey: [...projectKey(orgId, projectId), "pending-documents"],
    queryFn: () => executionsApi.pendingDocuments(orgId, projectId),
  });

export const executionReportsQuery = (orgId: string, projectId: string, executionId: string) =>
  queryOptions({
    queryKey: [...projectKey(orgId, projectId), "reports", { executionId }],
    queryFn: () => reportsApi.list(orgId, projectId, executionId),
  });

export const reportQuery = (orgId: string, projectId: string, reportId: string) =>
  queryOptions({
    queryKey: [...projectKey(orgId, projectId), "reports", reportId],
    queryFn: () => reportsApi.get(orgId, projectId, reportId),
  });

export const reportsQuery = (orgId: string, projectId: string) =>
  queryOptions({
    queryKey: [...projectKey(orgId, projectId), "reports"],
    queryFn: () => reportsApi.list(orgId, projectId),
  });

export const periodicListQuery = (orgId: string, projectId: string) =>
  queryOptions({
    queryKey: [...projectKey(orgId, projectId), "periodic"],
    queryFn: () => periodicApi.list(orgId, projectId),
  });

export const periodicQuery = (orgId: string, projectId: string, reportId: string) =>
  queryOptions({
    queryKey: [...projectKey(orgId, projectId), "periodic", reportId],
    queryFn: () => periodicApi.get(orgId, projectId, reportId),
  });

export const feedbackQuery = (orgId: string, projectId: string, filters: FeedbackFilters = {}) =>
  queryOptions({
    queryKey: [...projectKey(orgId, projectId), "feedback", "list", filters],
    queryFn: () => accountabilityApi.feedback(orgId, projectId, filters),
    placeholderData: keepPreviousData,
  });

/** Fiche d'un retour, avec le contact : chargée seulement quand on l'ouvre. */
export const feedbackEntryQuery = (orgId: string, projectId: string, feedbackId: string) =>
  queryOptions({
    queryKey: [...projectKey(orgId, projectId), "feedback", "entry", feedbackId],
    queryFn: () => accountabilityApi.feedbackEntry(orgId, projectId, feedbackId),
  });

export const feedbackStatsQuery = (orgId: string, projectId: string) =>
  queryOptions({
    queryKey: [...projectKey(orgId, projectId), "feedback", "stats"],
    queryFn: () => accountabilityApi.feedbackStats(orgId, projectId),
  });

export const feedbackTrendsQuery = (orgId: string, projectId: string) =>
  queryOptions({
    queryKey: [...projectKey(orgId, projectId), "feedback", "trends"],
    queryFn: () => accountabilityApi.feedbackTrends(orgId, projectId),
  });

export const smsConfigQuery = (orgId: string) =>
  queryOptions({
    queryKey: ["orgs", orgId, "sms-config"],
    queryFn: () => accountabilityApi.smsConfig(orgId),
    staleTime: Infinity,
  });

export const feedbackSmsQuery = (orgId: string, projectId: string, feedbackId: string) =>
  queryOptions({
    queryKey: [...projectKey(orgId, projectId), "feedback", feedbackId, "sms"],
    queryFn: () => accountabilityApi.feedbackSms(orgId, projectId, feedbackId),
    // Les réponses arrivent par le prestataire : on relit l'échange tant qu'il est ouvert.
    refetchInterval: 15_000,
  });

export const lessonsQuery = (orgId: string, projectId: string | null, q = "", tag = "") =>
  queryOptions({
    queryKey: projectId
      ? [...projectKey(orgId, projectId), "lessons", { q, tag }]
      : ["orgs", orgId, "lessons", { q, tag }],
    queryFn: () => accountabilityApi.lessons(orgId, projectId, q, tag),
  });

export const aiUsageQuery = (orgId: string) =>
  queryOptions({
    queryKey: ["orgs", orgId, "ai-usage"],
    queryFn: () => aiApi.usage(orgId),
  });

export const templatesQuery = (orgId: string) =>
  queryOptions({
    queryKey: ["orgs", orgId, "templates"],
    queryFn: () => templatesApi.list(orgId),
  });

export const builtinTemplatesQuery = (orgId: string) =>
  queryOptions({
    queryKey: ["orgs", orgId, "templates", "builtin"],
    queryFn: () => templatesApi.builtin(orgId),
    staleTime: Infinity,
  });

export const formsQuery = (orgId: string, projectId: string) =>
  queryOptions({
    queryKey: [...projectKey(orgId, projectId), "forms"],
    queryFn: () => formsApi.list(orgId, projectId),
  });

export const formQuery = (orgId: string, projectId: string, formId: string) =>
  queryOptions({
    queryKey: [...projectKey(orgId, projectId), "forms", formId],
    queryFn: () => formsApi.get(orgId, projectId, formId),
  });

export const formSummaryQuery = (orgId: string, projectId: string, formId: string) =>
  queryOptions({
    queryKey: [...projectKey(orgId, projectId), "forms", formId, "summary"],
    queryFn: () => formsApi.summary(orgId, projectId, formId),
  });

export const submissionsQuery = (
  orgId: string,
  projectId: string,
  formId: string,
  filters: SubmissionFilters = {},
) =>
  queryOptions({
    queryKey: [...projectKey(orgId, projectId), "forms", formId, "submissions", filters],
    queryFn: () => formsApi.submissions(orgId, projectId, formId, filters),
    placeholderData: keepPreviousData,
  });

export const catalogQuery = queryOptions({
  queryKey: ["billing", "plans"],
  queryFn: billingApi.catalog,
  staleTime: Infinity,
});

export const subscriptionQuery = (orgId: string) =>
  queryOptions({ queryKey: ["orgs", orgId, "billing"], queryFn: () => billingApi.get(orgId) });

export const paymentsQuery = (orgId: string) =>
  queryOptions({
    queryKey: ["orgs", orgId, "billing", "payments"],
    queryFn: () => billingApi.payments(orgId),
  });

export const orgDashboardQuery = (orgId: string, filters: DashboardFilters) =>
  queryOptions({
    queryKey: ["orgs", orgId, "dashboard", filters],
    queryFn: () => dashboardApi.org(orgId, filters),
  });

export const adminSubscriptionsQuery = (filters: AdminFilters) =>
  queryOptions({
    queryKey: ["admin", "subscriptions", filters],
    queryFn: () => adminApi.subscriptions(filters),
  });

export const adminOrganizationQuery = (orgId: string) =>
  queryOptions({
    queryKey: ["admin", "organization", orgId],
    queryFn: () => adminApi.organization(orgId),
  });

export const adminUsersQuery = (filters: AdminUserFilters) =>
  queryOptions({
    queryKey: ["admin", "users", filters],
    queryFn: () => adminApi.users(filters),
  });

export const adminAuditQuery = (filters: AdminAuditFilters) =>
  queryOptions({
    queryKey: ["admin", "audit", filters],
    queryFn: () => adminApi.audit(filters),
  });

export const adminPaymentsQuery = (filters: AdminPaymentFilters) =>
  queryOptions({
    queryKey: ["admin", "payments", filters],
    queryFn: () => adminApi.payments(filters),
  });

export const myDayQuery = (orgId: string) =>
  queryOptions({ queryKey: ["orgs", orgId, "my-day"], queryFn: () => myDayApi.get(orgId) });

export const myTasksQuery = (orgId: string) =>
  queryOptions({
    queryKey: ["orgs", orgId, "my-day", "tasks"],
    queryFn: () => myDayApi.tasks(orgId),
  });

export const myActivitiesQuery = (orgId: string) =>
  queryOptions({
    queryKey: ["orgs", orgId, "my-day", "activities"],
    queryFn: () => myDayApi.activities(orgId),
  });

export const timesheetQuery = (orgId: string, filter: TimesheetFilter) =>
  queryOptions({
    queryKey: ["orgs", orgId, "timesheets", filter],
    queryFn: () => timesheetApi.get(orgId, filter),
  });

export const commitmentsQuery = (orgId: string, days: number) =>
  queryOptions({
    queryKey: ["orgs", orgId, "commitments", days],
    queryFn: () => myDayApi.commitments(orgId, days),
  });

export const orgProfileQuery = (orgId: string) =>
  queryOptions({
    queryKey: ["orgs", orgId, "profile"],
    queryFn: () => profilesApi.organization(orgId),
  });

export const personQuery = (orgId: string, userId: string) =>
  queryOptions({
    queryKey: ["orgs", orgId, "people", userId],
    queryFn: () => profilesApi.person(orgId, userId),
  });

export const notificationsQuery = (orgId: string, unread: boolean, offset: number) =>
  queryOptions({
    queryKey: ["orgs", orgId, "notifications", { unread, offset }],
    queryFn: () => notificationsApi.list(orgId, unread, offset),
    placeholderData: keepPreviousData,
  });

/** Nombre de non lues pour la cloche : une petite requête toutes les deux minutes, en ligne
 * seulement, et pas quand l'onglet est caché (économie de données sur le terrain). */
export const notificationCountQuery = (orgId: string) =>
  queryOptions({
    queryKey: ["orgs", orgId, "notifications", "count"],
    queryFn: () => notificationsApi.count(orgId),
    refetchInterval: 120_000,
    refetchIntervalInBackground: false,
    staleTime: 60_000,
  });

/** Discussion ouverte : relue toutes les cinq secondes, la page la plus récente d'abord. Arrêtée
 * quand l'onglet n'est plus à l'écran. */
export const chatMessagesQuery = (orgId: string) =>
  infiniteQueryOptions({
    queryKey: ["orgs", orgId, "chat", "messages"],
    queryFn: ({ pageParam }) => chatApi.messages(orgId, pageParam),
    initialPageParam: null as string | null,
    getNextPageParam: (page) => (page.has_more ? page.items[0]?.id : undefined),
    refetchInterval: 5_000,
    refetchIntervalInBackground: false,
    refetchOnWindowFocus: "always",
    // Rouvrir la discussion repart de la dernière page.
    gcTime: 0,
  });

export const chatPeopleQuery = (orgId: string) =>
  queryOptions({
    queryKey: ["orgs", orgId, "chat-people"],
    queryFn: () => chatApi.people(orgId),
    staleTime: 60_000,
  });

export const chatBlocksQuery = (orgId: string) =>
  queryOptions({
    queryKey: ["orgs", orgId, "chat", "blocks"],
    queryFn: () => chatApi.blocks(orgId),
    staleTime: 60_000,
  });

export const chatReportsQuery = (orgId: string) =>
  queryOptions({
    queryKey: ["orgs", orgId, "chat", "reports"],
    queryFn: () => chatApi.reports(orgId),
    staleTime: 30_000,
  });

export const chatUnreadQuery = (orgId: string) =>
  queryOptions({
    queryKey: ["orgs", orgId, "chat", "unread"],
    queryFn: () => chatApi.unread(orgId),
    refetchInterval: 30_000,
    refetchIntervalInBackground: false,
    staleTime: 15_000,
  });

export const peopleQuery = (orgId: string, projectId: string) =>
  queryOptions({
    queryKey: [...projectKey(orgId, projectId), "people"],
    queryFn: () => tasksApi.people(orgId, projectId),
    staleTime: 60_000,
  });

export const tasksQuery = (orgId: string, projectId: string) =>
  queryOptions({
    queryKey: [...projectKey(orgId, projectId), "tasks"],
    queryFn: () => tasksApi.list(orgId, projectId),
  });

export const commentsQuery = (orgId: string, projectId: string, target: CommentTarget) =>
  queryOptions({
    queryKey: [...projectKey(orgId, projectId), "comments", target],
    queryFn: () => tasksApi.comments(orgId, projectId, target),
  });
