import { currentLanguage, type Language, translate } from "../i18n";
import { API_ORIGIN } from "./agentApp";
import { apiFetch } from "./transport";
import { type Tokens, tokenStore } from "./tokens";
import type { components } from "./schema.gen";

export type Role =
  "admin" | "project_manager" | "meal_officer" | "field_agent" | "finance" | "viewer";

export const ROLES: Role[] = [
  "admin",
  "project_manager",
  "meal_officer",
  "field_agent",
  "finance",
  "viewer",
];

export type AccountType = "individual" | "organization";

export interface Organization {
  id: string;
  name: string;
  slug: string;
  default_language: string;
  created_at: string;
  role: Role;
  /** Compte individuel ou organisation, d'après la formule de l'espace. */
  account_type: AccountType;
  plan: string | null;
  /** Fonctions ouvertes par la formule (voir lib/billing.ts). */
  features: string[];
  /** État de l'abonnement, pour prévenir les membres d'un espace expiré. */
  subscription_status: "trialing" | "active" | "canceled" | "expired" | null;
  /** Espace suspendu par l'équipe de la plateforme : ses pages sont fermées. */
  suspended: boolean;
  /** Accès de cette personne suspendu par un administrateur de l'espace. */
  access_suspended: boolean;
  /** Version du logo de l'organisation ; null : pas de logo. */
  logo_version: string | null;
}

export interface User {
  id: string;
  email: string;
  full_name: string;
  is_active: boolean;
}

export interface Me extends User {
  /** Langue de l'interface choisie par la personne ; null : celle de l'appareil. */
  language?: Language | null;
  /** Équipe qui exploite la plateforme : accès au back-office. */
  is_platform_admin: boolean;
  /** Rôle dans l'équipe de la plateforme : « support » consulte sans gestes sensibles. */
  platform_role?: "admin" | "support" | string;
  organizations: Organization[];
  /** Mot de passe initial fixé par un administrateur : à remplacer. */
  must_change_password: boolean;
  totp_enabled: boolean;
  recovery_codes_left: number;
  /** Code à 6 chiffres envoyé par e-mail à chaque connexion. */
  email_otp_enabled?: boolean;
  /** Nombre de clés d'accès (passkeys) enregistrées. */
  passkeys?: number;
  /** Au moins une méthode de double authentification active. */
  mfa_enabled?: boolean;
  /** Administrateur sans double authentification. */
  mfa_recommended: boolean;
  /** E-mails de notification : alertes immédiates et résumé du lundi. */
  email_alerts: boolean;
  email_digest: boolean;
  email_planning: boolean;
  /** Téléphone des alertes (WhatsApp, repli SMS), et accord pour les y recevoir. */
  phone?: string;
  phone_alerts?: boolean;
}

/** Rappel ou alerte adressé à la personne connectée (texte composé dans sa langue). */
export interface AppNotification {
  id: string;
  kind: string;
  text: string;
  project_id: string | null;
  project_code: string;
  /** Onglet du projet où agir. */
  tab: string | null;
  entity_id: string | null;
  urgent: boolean;
  created_at: string;
  read_at: string | null;
}

export interface NotificationPage {
  items: AppNotification[];
  total: number;
  unread: number;
}

export interface UserSessionInfo {
  id: string;
  created_at: string;
  rotated_at: string | null;
  user_agent: string;
  current: boolean;
}

export interface RecoveryCodes {
  recovery_codes: string[];
}

export interface EmailCodeSent {
  sent: boolean;
  email_hint: string;
  minutes: number;
}

export interface PasskeyOptions {
  challenge_id: string;
  options: Record<string, unknown>;
}

export interface PasskeyInfo {
  id: string;
  name: string;
  created_at: string;
  last_used_at: string | null;
}

export interface TotpSetup {
  secret: string;
  uri: string;
  qr_svg: string;
}

export interface Member {
  id: string;
  role: Role;
  /** L'adresse e-mail n'est transmise qu'aux administrateurs de l'organisation. */
  user: Omit<User, "email"> & { email: string | null };
  created_at: string;
  job_title: string;
  duty_station: string;
  /** Accès suspendu par un administrateur (réversible). */
  suspended_at: string | null;
}

export interface AppSessions {
  member_id: string;
  sessions: number;
  last_seen_at: string;
}

/** Réponse à l'ajout d'un membre : lien d'invitation pour une personne qui n'avait pas de compte. */
export interface MemberAdded extends Member {
  invite_path: string | null;
  invite_expires_at: string | null;
  invite_emailed: boolean;
}

export interface AuditEntry {
  id: string;
  actor_id: string | null;
  actor_name: string;
  actor_email: string;
  action: string;
  entity_type: string;
  entity_id: string | null;
  data: Record<string, unknown>;
  created_at: string;
}

export interface PrivacySettings {
  ai_enabled: boolean;
  feedback_retention_months: number;
  sms_acknowledgement: boolean;
  privacy_contact: string;
  /** Suivi des engagements des membres (page Engagements). */
  member_tracking?: boolean;
  /** Mois avant l'effacement des réponses personnelles des formulaires (0 = jamais). */
  form_personal_retention_months?: number;
  /** Mois avant l'effacement des messages de la discussion de groupe (0 = jamais). */
  chat_retention_months?: number;
  /** Double authentification exigée : administrateurs, rôles sensibles ou tous. */
  mfa_policy?: "admins" | "sensitive" | "all";
}

export interface PersonalData {
  query: string;
  feedback: {
    id: string;
    project_code: string;
    reference: string;
    received_on: string;
    category: string;
    status: string;
    sensitive: boolean;
    contact: string;
    description: string;
    response: string;
    anonymized: boolean;
    messages: { date: string; direction: string; channel: string; phone: string; body: string }[];
  }[];
  submissions: {
    id: string;
    project_code: string;
    form_title: string;
    collected_at: string;
    location: string;
    answers: Record<string, unknown>;
  }[];
  evidence: {
    id: string;
    project_code: string;
    filename: string;
    kind: string;
    caption: string;
    excerpt: string;
  }[];
  chat: { id: string; author_name: string; created_at: string; body: string }[];
}

export type SsoProvider = "google" | "microsoft";

/** Inscription : lien de validation envoyé (pas de session), ou compte actif tout de suite. */
export interface RegisterResult {
  verification_required: boolean;
  email: string | null;
  emailed: boolean;
  access_token: string | null;
  refresh_token: string | null;
}

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
    /** Mot de passe correct, mais le code de double authentification est attendu. */
    public otpRequired = false,
    /** Méthodes actives : email, totp, passkey. */
    public mfaMethods: string[] = [],
    /** Adresse (masquée) où le code vient de partir, ou « unavailable » / « limited ». */
    public otpEmail: string | null = null,
    /** Compte créé mais adresse pas encore confirmée par le lien reçu à l'inscription. */
    public emailUnverified = false,
    /** Champ en cause (erreur de validation), pour afficher le message sous ce champ. */
    public field: string | null = null,
  ) {
    super(message);
  }
}

export const BASE = `${API_ORIGIN}/api/v1`;

async function send(path: string, init: RequestInit, token?: string): Promise<Response> {
  const headers = new Headers(init.headers);
  // Messages d'erreur, reçus et e-mails dans la langue de l'interface.
  headers.set("Accept-Language", currentLanguage());
  if (typeof init.body === "string") headers.set("Content-Type", "application/json");
  if (token) headers.set("Authorization", `Bearer ${token}`);
  return apiFetch(`${BASE}${path}`, { ...init, headers });
}

let refreshing: Promise<Tokens | null> | null = null;

/**
 * Renouvelle le jeton d'accès. Seul un refus du serveur met fin à la session (renvoie null) ;
 * une coupure réseau ou un serveur indisponible lève une erreur et garde la session, pour que
 * l'agent sur le terrain reste connecté et réessaie plus tard.
 */
async function refreshTokens(): Promise<Tokens | null> {
  const tokens = tokenStore.get();
  if (!tokens) return null;
  refreshing ??= send("/auth/refresh", {
    method: "POST",
    body: JSON.stringify({ refresh_token: tokens.refresh_token }),
  })
    .then(async (r) => {
      if (r.ok) return (await r.json()) as Tokens;
      if (r.status >= 500) throw new ApiError(r.status, await errorMessage(r));
      return null;
    })
    .finally(() => {
      refreshing = null;
    });
  const fresh = await refreshing;
  // Une autre requête a pu fermer ou ouvrir une session entre-temps : on ne l'écrase pas.
  if (tokenStore.get()?.refresh_token === tokens.refresh_token) tokenStore.set(fresh);
  return fresh;
}

/** Champ signalé par une erreur de validation de l'API (`loc` : ["body", "email"]). */
const FIELD_NAMES: Record<string, string> = {
  email: "common.email",
  password: "common.password",
  new_password: "common.password",
  full_name: "common.fullName",
};

const VALUE_ERROR = "Value error, ";
const PASSWORD_FIELDS = ["password", "new_password"];

/** Message d'erreur de l'API et champ en cause, le cas échéant. */
async function errorDetails(
  response: Response,
): Promise<{ message: string; field: string | null }> {
  try {
    const body = (await response.json()) as { detail?: unknown };
    if (typeof body.detail === "string") return { message: body.detail, field: null };
    // Erreur de validation : jamais le libellé technique (« Unprocessable Content »). Le message
    // d'un validateur du serveur (déjà traduit) dit quoi corriger ; sinon, le champ en cause.
    if (Array.isArray(body.detail) && body.detail.length) {
      const first = body.detail[0] as { loc?: unknown[]; msg?: unknown; type?: unknown };
      const loc = first.loc ?? [];
      const field = String(loc[loc.length - 1] ?? "");
      const known = FIELD_NAMES[field] ? field : null;
      if (typeof first.msg === "string" && first.msg.startsWith(VALUE_ERROR)) {
        return { message: first.msg.slice(VALUE_ERROR.length), field: known };
      }
      if (PASSWORD_FIELDS.includes(field) && first.type === "string_too_short") {
        return { message: translate("errors.passwordTooShort"), field };
      }
      return {
        message: known
          ? translate("errors.invalidField", { field: translate(FIELD_NAMES[field]) })
          : translate("errors.invalid"),
        field: known,
      };
    }
  } catch {
    // corps non JSON
  }
  return { message: statusMessage(response.status), field: null };
}

async function errorMessage(response: Response): Promise<string> {
  return (await errorDetails(response)).message;
}

function statusMessage(status: number): string {
  if (status === 401) return translate("errors.unauthorized");
  if (status === 403) return translate("errors.forbidden");
  if (status === 404) return translate("errors.notFound");
  if (status === 413) return translate("errors.tooLarge");
  if (status === 422) return translate("errors.invalid");
  if (status === 429) return translate("errors.tooMany");
  return translate("errors.server");
}

/** fetch authentifié pour le client généré : jeton, puis nouvel essai après rafraîchissement. */
export async function authFetch(input: Request): Promise<Response> {
  const retry = input.clone();
  const withToken = (req: Request, token?: string) => {
    req.headers.set("Accept-Language", currentLanguage());
    if (token) req.headers.set("Authorization", `Bearer ${token}`);
    return apiFetch(req);
  };
  let response = await withToken(input, tokenStore.get()?.access_token);
  if (response.status === 401 && tokenStore.get()) {
    const fresh = await refreshTokens();
    if (fresh) response = await withToken(retry, fresh.access_token);
  }
  return response;
}

export function detailMessage(body: unknown, fallback: string): string {
  const detail = (body as { detail?: unknown } | undefined)?.detail;
  return typeof detail === "string" ? detail : fallback;
}

export async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  let response = await send(path, init, tokenStore.get()?.access_token);
  if (response.status === 401 && tokenStore.get()) {
    const fresh = await refreshTokens();
    if (fresh) response = await send(path, init, fresh.access_token);
  }
  if (!response.ok) {
    const otpRequired = response.headers.get("X-OTP-Required") === "1";
    const methods = (response.headers.get("X-MFA-Methods") ?? "").split(",").filter(Boolean);
    const { message, field } = await errorDetails(response);
    throw new ApiError(
      response.status,
      message,
      otpRequired,
      methods,
      response.headers.get("X-OTP-Email"),
      response.headers.get("X-Email-Unverified") === "1",
      field,
    );
  }
  return (response.status === 204 ? undefined : await response.json()) as T;
}

const json = (method: string, body: unknown): RequestInit => ({
  method,
  body: JSON.stringify(body),
});

/** Une ligne du journal de sécurité d'un compte (connexion, essai refusé, mot de passe…). */
export interface AccountEvent {
  id: string;
  action: string;
  ip: string;
  user_agent: string;
  data: Record<string, unknown>;
  created_at: string;
}

export const api = {
  login: (email: string, password: string, otp?: string, sendEmailCode = false) =>
    request<Tokens>(
      "/auth/login",
      json("POST", {
        email,
        password,
        otp: otp || undefined,
        send_email_code: sendEmailCode || undefined,
      }),
    ),
  passkeyLoginOptions: (email?: string) =>
    request<PasskeyOptions>("/auth/passkey/login/options", json("POST", { email: email || null })),
  passkeyLogin: (challenge_id: string, credential: unknown) =>
    request<Tokens>("/auth/passkey/login", json("POST", { challenge_id, credential })),
  passkeys: () => request<PasskeyInfo[]>("/auth/passkeys"),
  passkeyRegisterOptions: () =>
    request<PasskeyOptions>("/auth/passkeys/options", { method: "POST" }),
  passkeyRegister: (challenge_id: string, credential: unknown, name: string) =>
    request<RecoveryCodes>("/auth/passkeys", json("POST", { challenge_id, credential, name })),
  passkeyDelete: (id: string, password: string) =>
    request<void>(`/auth/passkeys/${id}/delete`, json("POST", { password })),
  emailCode: () => request<EmailCodeSent>("/auth/email-code", { method: "POST" }),
  emailOtpEnable: (code: string) =>
    request<RecoveryCodes>("/auth/email-otp/enable", json("POST", { code })),
  emailOtpDisable: (code: string) =>
    request<void>("/auth/email-otp/disable", json("POST", { code })),
  logout: () => request<void>("/auth/logout", { method: "POST" }),
  logoutAll: () => request<void>("/auth/logout-all", { method: "POST" }),
  revokeSession: (sessionId: string) =>
    request<void>(`/auth/sessions/${sessionId}/revoke`, { method: "POST" }),
  sessions: () => request<UserSessionInfo[]>("/auth/sessions"),
  securityEvents: () => request<AccountEvent[]>("/auth/security-events"),
  changePassword: (current_password: string, new_password: string) =>
    request<void>("/auth/password", json("POST", { current_password, new_password })),
  forgotPassword: (email: string) =>
    request<void>("/auth/password/forgot", json("POST", { email })),
  resetPassword: (token: string, new_password: string) =>
    request<Partial<Tokens> & { login_required?: boolean }>(
      "/auth/password/reset",
      json("POST", { token, new_password }),
    ),
  totpSetup: () => request<TotpSetup>("/auth/totp/setup", { method: "POST" }),
  totpEnable: (code: string) => request<RecoveryCodes>("/auth/totp/enable", json("POST", { code })),
  totpRecoveryCodes: (code: string) =>
    request<RecoveryCodes>("/auth/totp/recovery-codes", json("POST", { code })),
  totpDisable: (code: string) => request<void>("/auth/totp/disable", json("POST", { code })),
  deleteAccount: (password: string, code?: string) =>
    request<void>("/auth/me/delete", json("POST", { password, code: code || undefined })),
  closeOrganization: (
    orgId: string,
    body: { name: string; password: string; code?: string; delete_account: boolean },
  ) =>
    request<void>(`/orgs/${orgId}/close`, json("POST", { ...body, code: body.code || undefined })),
  memberResetLink: (orgId: string, memberId: string) =>
    request<{ path: string; expires_at: string }>(`/orgs/${orgId}/members/${memberId}/reset-link`, {
      method: "POST",
    }),
  register: (body: {
    email: string;
    full_name: string;
    password: string;
    organization_name?: string;
    account_type?: AccountType;
    plan?: string;
    cycle?: "monthly" | "annual" | "usage";
    language?: Language;
  }) => request<RegisterResult>("/auth/register", json("POST", body)),
  verifyEmail: (token: string) => request<Tokens>("/auth/verify-email", json("POST", { token })),
  resendVerification: (email: string) =>
    request<void>("/auth/verify-email/resend", json("POST", { email })),
  ssoProviders: () => request<{ providers: SsoProvider[] }>("/auth/oauth/providers"),
  /** L'adresse relève-t-elle de l'annuaire d'une organisation (connexion unique) ? */
  ssoLookup: (email: string) =>
    request<{ sso: boolean; enforced: boolean }>(
      `/auth/sso/lookup?email=${encodeURIComponent(email)}`,
    ),
  ssoExchange: (ticket: string, verifier?: string) =>
    request<Tokens>("/auth/oauth/exchange", json("POST", { ticket, verifier })),
  /** Notifications de l'application mobile sur ce téléphone. */
  registerPushDevice: (token: string, platform: "android" | "ios") =>
    request<void>("/auth/push-device", json("PUT", { token, platform })),
  forgetPushDevice: () => request<void>("/auth/push-device", { method: "DELETE" }),
  /** Membres connectés dans l'application mobile. */
  appSessions: (orgId: string) => request<AppSessions[]>(`/orgs/${orgId}/app-sessions`),
  revokeAppSessions: (orgId: string, memberId: string) =>
    request<void>(`/orgs/${orgId}/members/${memberId}/app-sessions/revoke`, { method: "POST" }),
  me: () => request<Me>("/auth/me"),
  updateMe: (body: {
    language?: Language | null;
    email_alerts?: boolean;
    email_digest?: boolean;
    email_planning?: boolean;
    phone?: string;
    phone_alerts?: boolean;
  }) => request<Me>("/auth/me", json("PATCH", body)),
  members: (orgId: string) => request<Member[]>(`/orgs/${orgId}/members`),
  addMember: (
    orgId: string,
    body: { email: string; role: Role; full_name?: string; initial_password?: string },
  ) => request<MemberAdded>(`/orgs/${orgId}/members`, json("POST", body)),
  updateMember: (orgId: string, memberId: string, role: Role) =>
    request<Member>(`/orgs/${orgId}/members/${memberId}`, json("PATCH", { role })),
  suspendMember: (orgId: string, memberId: string) =>
    request<Member>(`/orgs/${orgId}/members/${memberId}/suspend`, { method: "POST" }),
  reactivateMember: (orgId: string, memberId: string) =>
    request<Member>(`/orgs/${orgId}/members/${memberId}/reactivate`, { method: "POST" }),
  removeMember: (orgId: string, memberId: string) =>
    request<void>(`/orgs/${orgId}/members/${memberId}`, { method: "DELETE" }),
  audit: (orgId: string, params: { action?: string; offset?: number; limit?: number } = {}) => {
    const query = new URLSearchParams();
    if (params.action) query.set("action", params.action);
    if (params.offset) query.set("offset", String(params.offset));
    if (params.limit) query.set("limit", String(params.limit));
    const qs = query.toString();
    return request<AuditEntry[]>(`/orgs/${orgId}/audit${qs ? `?${qs}` : ""}`);
  },
  privacy: (orgId: string) => request<PrivacySettings>(`/orgs/${orgId}/privacy`),
  updatePrivacy: (orgId: string, body: Partial<PrivacySettings>) =>
    request<PrivacySettings>(`/orgs/${orgId}/privacy`, json("PATCH", body)),
  searchPerson: (orgId: string, q: string) =>
    request<PersonalData>(`/orgs/${orgId}/personal-data?q=${encodeURIComponent(q)}`),
  erasePerson: (
    orgId: string,
    body: { feedback_ids: string[]; submission_ids: string[]; chat_ids: string[]; reason: string },
  ) =>
    request<{ feedback: number; submissions: number; chat: number }>(
      `/orgs/${orgId}/personal-data/erase`,
      json("POST", body),
    ),
};

// --- Projets (étape 2) -----------------------------------------------------

export type ProjectStatus = "draft" | "active" | "closed";
export type NodeLevel = "goal" | "outcome" | "output" | "activity" | "sub_activity";

export const CHILD_LEVEL: Record<NodeLevel, NodeLevel | null> = {
  goal: "outcome",
  outcome: "output",
  output: "activity",
  activity: "sub_activity",
  sub_activity: null,
};

export interface Project {
  id: string;
  code: string;
  title: string;
  description: string;
  donor: string;
  start_date: string | null;
  end_date: string | null;
  currency: string;
  language: string;
  status: ProjectStatus;
  zones: string[];
  target_groups: string[];
  exchange_rates: ExchangeRate[];
  /** Échéances des rapports dus au bailleur. */
  reporting_schedule: ReportingDeadline[];
  created_at: string;
  /** Archivé : lecture seule, hors de la liste des projets. Un projet ne se supprime pas. */
  archived_at?: string | null;
  /** Chronogramme validé : Trasséo a proposé le plan de suivi-évaluation. */
  schedule_validated_at?: string | null;
}

/** Échéance d'un rapport au bailleur : période couverte et date limite d'envoi. */
export interface ReportingDeadline {
  kind: PeriodicKind;
  period_start: string;
  period_end: string;
  due_date: string;
  label: string;
}

/** 1 unité de `currency` vaut `rate` unités de la devise du projet, à partir de `valid_from`. */
export interface ExchangeRate {
  currency: string;
  rate: string;
  valid_from: string;
}

export type ProjectInput = Pick<Project, "code" | "title"> &
  Partial<Omit<Project, "id" | "created_at" | "exchange_rates" | "reporting_schedule">>;

export interface ExpenseInput {
  amount: string;
  spent_on: string;
  reference: string;
  currency?: string;
  exchange_rate?: string | null;
}

export interface LogframeNode {
  id: string;
  parent_id: string | null;
  level: NodeLevel;
  code: string;
  title: string;
  description: string;
  assumptions: string;
  position: number;
  /** Période au chronogramme (activités et sous-activités), dates AAAA-MM-JJ. */
  planned_start: string | null;
  planned_end: string | null;
  /** Activité répétée (mars, octobre, puis janvier…) : ses occurrences ; vide sinon. */
  periods?: { start: string; end: string }[];
  /** Membre qui porte l'activité et reçoit ses rappels. */
  responsible_id?: string | null;
  status?: TaskStatus;
  /** Date de fin réelle, posée quand l'activité passe à « terminé ». */
  actual_end?: string | null;
  /** Date de démarrage réel (passage à « en cours ») et heures déclarées à la fin. */
  actual_start?: string | null;
  hours_spent?: number | null;
  children: LogframeNode[];
}

export type TaskStatus = "todo" | "in_progress" | "done";

export interface TeamMember {
  user_id: string;
  full_name: string;
  role: Role;
  in_team: boolean;
}

/** Équipe du projet ; `defined` est faux tant qu'aucune n'est choisie (tous les membres comptent). */
export interface Team {
  defined: boolean;
  members: TeamMember[];
  /** Trasséo désigne seul un responsable 14 jours avant le début des activités qui n'en ont pas. */
  auto_assign: boolean;
}

/** Proposition de Trasséo pour une activité : dates et/ou responsable, avec les chiffres qui
 * justifient le choix du responsable (aucun score). */
export interface AutoPlanItem {
  node_id: string;
  code: string;
  title: string;
  level: string;
  planned_start: string | null;
  planned_end: string | null;
  dates_proposed: boolean;
  responsible_id: string | null;
  responsible_name: string;
  responsible_proposed: boolean;
  overlapping: number;
  overdue: number;
  same_output: number;
  executions: number;
}

export interface AutoPlan {
  items: AutoPlanItem[];
  can_plan_dates: boolean;
}

export interface LogframeCheck {
  nodes_without_indicator: LogframeNode[];
  indicators_without_source: Indicator[];
  activities_without_budget: LogframeNode[];
}

export interface BudgetLine {
  id: string;
  activity_id: string | null;
  label: string;
  category: string;
  donor_line_code: string;
  quantity: string;
  unit: string;
  unit_cost: string;
  frequency: string;
  is_estimate: boolean;
  planned: string;
  spent: string;
}

export interface BudgetSummary {
  currency: string;
  planned: string;
  spent: string;
  execution_rate: number | null;
  over_budget_lines: number;
  by_activity: {
    activity_id: string | null;
    code: string;
    title: string;
    planned: string;
    spent: string;
    execution_rate: number | null;
  }[];
}

/** sum : cumul ; latest : dernière valeur ; mean : moyenne ; percent : numérateurs / dénominateurs. */
export type Aggregation = "sum" | "latest" | "mean" | "percent";
export const AGGREGATIONS: Aggregation[] = ["sum", "latest", "mean", "percent"];
export type Direction = "increase" | "decrease";

export interface Indicator {
  id: string;
  node_id: string;
  code: string;
  name: string;
  definition: string;
  unit: string;
  baseline: string | null;
  target: string | null;
  aggregation: Aggregation;
  disaggregations: string[];
  source_of_verification: string;
  collection_method: string;
  frequency: string;
  owner_id: string | null;
  achieved: string | null;
  achievement_rate: number | null;
  period_targets: PeriodProgress[];
  expected_to_date: string | null;
  status: ProgressStatus;
  form_rule: FormRule | null;
  /** Indicateur commun de l'organisation : additionné au niveau du portefeuille. */
  common_code: string;
  /** Sens attendu : hausse ou baisse (ex. taux de malnutrition). */
  direction: Direction;
  /** Fiche de référence (PIRS). */
  calculation: string;
  target_justification: string;
  limitations: string;
  baseline_date: string | null;
  baseline_source: string;
}

export type FormRule = components["schemas"]["FormRule"];
export type FormProposal = components["schemas"]["FormProposal"];

/** État d'un indicateur par rapport à l'attendu à date (seuils 90 % et 70 %). */
export type ProgressStatus = "on_track" | "watch" | "late" | "no_data" | "not_due";

export type IttStep = "month" | "quarter" | "year";
export type Itt = components["schemas"]["IttOut"];
export type IttRow = components["schemas"]["IttRow"];

export interface PeriodTarget {
  period_start: string;
  period_end: string;
  target: string;
}

export interface PeriodProgress extends PeriodTarget {
  achieved: string | null;
  achievement_rate: number | null;
}

/** GET authentifié renvoyant le contenu brut (fichiers, images). */
export async function fetchBlob(path: string): Promise<Blob> {
  let response = await send(path, {}, tokenStore.get()?.access_token);
  if (response.status === 401 && tokenStore.get()) {
    const fresh = await refreshTokens();
    if (fresh) response = await send(path, {}, fresh.access_token);
  }
  if (!response.ok) throw new ApiError(response.status, await errorMessage(response));
  return response.blob();
}

type FileSaver = (content: Blob, filename: string) => Promise<void>;
let saveFile: FileSaver | null = null;

/** Application mobile : un téléphone n'enregistre pas un lien, il propose de partager le fichier. */
export function setFileSaver(saver: FileSaver) {
  saveFile = saver;
}

export async function download(path: string, filename: string): Promise<void> {
  const content = await fetchBlob(path);
  if (saveFile) return saveFile(content, filename);
  const url = URL.createObjectURL(content);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.click();
  URL.revokeObjectURL(url);
}

const project = (orgId: string, projectId: string) => `/orgs/${orgId}/projects/${projectId}`;

export const projectsApi = {
  list: (orgId: string) => request<Project[]>(`/orgs/${orgId}/projects`),
  listArchived: (orgId: string) => request<Project[]>(`/orgs/${orgId}/projects?archived=true`),
  archive: (orgId: string, projectId: string) =>
    request<Project>(`${project(orgId, projectId)}/archive`, { method: "POST" }),
  unarchive: (orgId: string, projectId: string) =>
    request<Project>(`${project(orgId, projectId)}/unarchive`, { method: "POST" }),
  create: (orgId: string, body: ProjectInput) =>
    request<Project>(`/orgs/${orgId}/projects`, json("POST", body)),
  get: (orgId: string, projectId: string) => request<Project>(project(orgId, projectId)),
  update: (orgId: string, projectId: string, body: Partial<ProjectInput>) =>
    request<Project>(project(orgId, projectId), json("PATCH", body)),
  logframe: (orgId: string, projectId: string) =>
    request<LogframeNode[]>(`${project(orgId, projectId)}/logframe`),
  check: (orgId: string, projectId: string) =>
    request<LogframeCheck>(`${project(orgId, projectId)}/logframe/check`),
  addNode: (
    orgId: string,
    projectId: string,
    body: { level: NodeLevel; title: string; code?: string; parent_id?: string | null },
  ) => request<LogframeNode>(`${project(orgId, projectId)}/logframe/nodes`, json("POST", body)),
  updateNode: (
    orgId: string,
    projectId: string,
    nodeId: string,
    body: Partial<
      Pick<
        LogframeNode,
        | "code"
        | "title"
        | "assumptions"
        | "planned_start"
        | "planned_end"
        | "periods"
        | "responsible_id"
        | "status"
        | "actual_end"
      >
    >,
  ) =>
    request<LogframeNode>(
      `${project(orgId, projectId)}/logframe/nodes/${nodeId}`,
      json("PATCH", body),
    ),
  updateProgress: (
    orgId: string,
    projectId: string,
    nodeId: string,
    status: TaskStatus,
    hoursSpent?: number | null,
  ) =>
    request<LogframeNode>(
      `${project(orgId, projectId)}/activities/${nodeId}/progress`,
      json("PATCH", hoursSpent ? { status, hours_spent: hoursSpent } : { status }),
    ),
  team: (orgId: string, projectId: string) => request<Team>(`${project(orgId, projectId)}/team`),
  setTeam: (orgId: string, projectId: string, userIds: string[], autoAssign?: boolean) =>
    request<Team>(
      `${project(orgId, projectId)}/team`,
      json("PUT", { user_ids: userIds, auto_assign: autoAssign }),
    ),
  autoPlan: (orgId: string, projectId: string) =>
    request<AutoPlan>(`${project(orgId, projectId)}/auto-plan`),
  applyAutoPlan: (
    orgId: string,
    projectId: string,
    items: (Pick<AutoPlanItem, "node_id" | "planned_start" | "planned_end" | "responsible_id"> & {
      periods?: SchedulePeriod[] | null;
      reasons?: string[];
    })[],
    source: "review" | "auto_plan" = "auto_plan",
  ) =>
    request<{ updated: number }>(
      `${project(orgId, projectId)}/auto-plan`,
      json("POST", { items, source }),
    ),
  scheduleHistory: (orgId: string, projectId: string, nodeId: string) =>
    request<ScheduleChange[]>(
      `${project(orgId, projectId)}/logframe/nodes/${nodeId}/schedule-history`,
    ),
  deleteNode: (orgId: string, projectId: string, nodeId: string) =>
    request<void>(`${project(orgId, projectId)}/logframe/nodes/${nodeId}`, { method: "DELETE" }),
  budgetLines: (orgId: string, projectId: string) =>
    request<BudgetLine[]>(`${project(orgId, projectId)}/budget/lines`),
  budgetSummary: (orgId: string, projectId: string) =>
    request<BudgetSummary>(`${project(orgId, projectId)}/budget/summary`),
  addBudgetLine: (
    orgId: string,
    projectId: string,
    body: {
      label: string;
      activity_id: string | null;
      quantity: string;
      unit: string;
      unit_cost: string;
      frequency: string;
      donor_line_code: string;
    },
  ) => request<BudgetLine>(`${project(orgId, projectId)}/budget/lines`, json("POST", body)),
  deleteBudgetLine: (orgId: string, projectId: string, lineId: string) =>
    request<void>(`${project(orgId, projectId)}/budget/lines/${lineId}`, { method: "DELETE" }),
  setExchangeRates: (orgId: string, projectId: string, rates: ExchangeRate[]) =>
    request<Project>(`${project(orgId, projectId)}/exchange-rates`, json("PUT", rates)),
  setReportingSchedule: (orgId: string, projectId: string, deadlines: ReportingDeadline[]) =>
    request<Project>(`${project(orgId, projectId)}/reporting-schedule`, json("PUT", deadlines)),
  documentPath: (orgId: string, projectId: string, format: "pdf" | "docx") =>
    `${project(orgId, projectId)}/export.${format}`,
  addExpense: (orgId: string, projectId: string, lineId: string, body: ExpenseInput) =>
    request<unknown>(
      `${project(orgId, projectId)}/budget/lines/${lineId}/expenses`,
      json("POST", body),
    ),
  indicators: (orgId: string, projectId: string) =>
    request<Indicator[]>(`${project(orgId, projectId)}/indicators`),
  updateIndicator: (
    orgId: string,
    projectId: string,
    indicatorId: string,
    body: {
      period_targets?: PeriodTarget[];
      source_of_verification?: string;
      disaggregations?: string[];
      form_rule?: FormRule | null;
      common_code?: string;
      direction?: Direction;
      calculation?: string;
      target_justification?: string;
      limitations?: string;
      baseline_date?: string | null;
      baseline_source?: string;
    },
  ) =>
    request<Indicator>(
      `${project(orgId, projectId)}/indicators/${indicatorId}`,
      json("PATCH", body),
    ),
  addIndicator: (
    orgId: string,
    projectId: string,
    body: {
      node_id: string;
      code: string;
      name: string;
      unit: string;
      baseline: string | null;
      target: string | null;
      aggregation: Aggregation;
      direction?: Direction;
      source_of_verification: string;
      disaggregations: string[];
      common_code?: string;
      definition?: string;
      calculation?: string;
      frequency?: string;
    },
  ) => request<Indicator>(`${project(orgId, projectId)}/indicators`, json("POST", body)),
  deleteIndicator: (orgId: string, projectId: string, indicatorId: string) =>
    request<void>(`${project(orgId, projectId)}/indicators/${indicatorId}`, { method: "DELETE" }),
  addValue: (
    orgId: string,
    projectId: string,
    indicatorId: string,
    body: { period_start: string; period_end: string; value: string; source: string },
  ) =>
    request<unknown>(
      `${project(orgId, projectId)}/indicators/${indicatorId}/values`,
      json("POST", body),
    ),
  /** Valeur totale d'une période et sa ventilation : {"Sexe": {"Femmes": "30"}}. */
  addEntry: (
    orgId: string,
    projectId: string,
    indicatorId: string,
    body: {
      period_start: string;
      period_end: string;
      value: string;
      source: string;
      breakdown: Record<string, Record<string, string>>;
      numerator?: string | null;
      denominator?: string | null;
      client_uuid?: string;
    },
  ) =>
    request<unknown>(
      `${project(orgId, projectId)}/indicators/${indicatorId}/entries`,
      json("POST", body),
    ),
  formProposal: (
    orgId: string,
    projectId: string,
    indicatorId: string,
    start: string,
    end: string,
  ) =>
    request<FormProposal>(
      `${project(orgId, projectId)}/indicators/${indicatorId}/form-proposal?period_start=${start}&period_end=${end}`,
    ),
  itt: (orgId: string, projectId: string, step: IttStep) =>
    request<Itt>(`${project(orgId, projectId)}/itt?step=${step}`),
  ittExportPath: (orgId: string, projectId: string, step: IttStep) =>
    `${project(orgId, projectId)}/itt.xlsx?step=${step}`,
  exportPath: (orgId: string, projectId: string) => `${project(orgId, projectId)}/export.xlsx`,
};

// --- Documents et IA (étape 3) -------------------------------------------------

export interface SourceDocument {
  id: string;
  filename: string;
  sha256: string;
  kind: string;
  size_bytes: number;
  status: "uploaded" | "ocr" | "extracted" | "failed";
  page_count: number;
  text_chars: number;
  error: string;
  created_at: string;
}

export interface SearchHit {
  document_id: string;
  filename: string;
  page: number;
  snippet: string;
  rank: number;
  // Trouvée par le sens, sans les mots de la recherche.
  semantic: boolean;
}

export interface Job {
  id: string;
  kind: string;
  status: "queued" | "running" | "succeeded" | "failed";
  result: Record<string, unknown>;
  error: string;
  created_at: string;
  started_at?: string | null;
  finished_at: string | null;
  /** Durée habituelle de ce type de tâche, en secondes (tant qu'elle n'est pas finie). */
  expected_seconds?: number | null;
}

interface Sourced {
  source_document: number | null;
  source_page: number | null;
  source_quote: string;
  verified: boolean;
}

export interface ProposedNode extends Sourced {
  ref: string;
  parent_ref: string | null;
  level: NodeLevel;
  code: string;
  title: string;
  assumptions: string;
  /** Mois prévus au chronogramme, comptés depuis le début du projet (1 = premier mois). */
  start_month?: number | null;
  end_month?: number | null;
  /** Activité répétée : une entrée par période séparée. */
  month_ranges?: { start_month: number; end_month: number }[];
}

export interface ProposedIndicator extends Sourced {
  node_ref: string;
  code: string;
  name: string;
  unit: string;
  baseline: number | null;
  target: number | null;
  aggregation: Aggregation;
  disaggregations: string[];
  source_of_verification: string;
}

export interface ProposedBudgetLine extends Sourced {
  activity_ref: string | null;
  donor_line_code: string;
  label: string;
  category: string;
  quantity: number;
  unit: string;
  unit_cost: number;
  frequency: number;
  is_estimate: boolean;
}

export interface ExtractedProject {
  donor: string;
  start_date: string | null;
  end_date: string | null;
  duration_months: number | null;
  zones: string[];
  target_groups: string[];
}

export interface LogframeProposal {
  summary: string;
  currency: string | null;
  project?: ExtractedProject | null;
  documents: string[];
  // Empreintes des documents lus (absentes des propositions plus anciennes).
  source_hashes?: string[];
  nodes: ProposedNode[];
  indicators: ProposedIndicator[];
  budget_lines: ProposedBudgetLine[];
  missing_information: string[];
  // Ce que l'équipe a gardé à l'enregistrement.
  retained?: {
    nodes: string[];
    titles: Record<string, string>;
    indicators: number[];
    budget_lines: number[];
  } | null;
}

export interface Proposal {
  id: string;
  kind: string;
  status: "pending" | "applied" | "rejected";
  payload: LogframeProposal;
  created_at: string;
  reviewed_at: string | null;
}

export interface ApplyLogframe {
  nodes: ProposedNode[];
  indicators: ProposedIndicator[];
  budget_lines: ProposedBudgetLine[];
}

export interface AiUsageRow {
  key: string;
  label: string;
  calls: number;
  errors: number;
  cost_usd: string;
  input_tokens: number;
  output_tokens: number;
}

export interface AiCallLog {
  id: string;
  created_at: string;
  purpose: string;
  model: string;
  status: string;
  error: string;
  cost_usd: string;
  duration_ms: number;
  input_tokens: number;
  output_tokens: number;
  project_code: string | null;
}

export interface AiUsage {
  month_cost_usd: string;
  monthly_budget_usd: string | null;
  calls_this_month: number;
  by_purpose: AiUsageRow[];
  by_project: AiUsageRow[];
  by_month: AiUsageRow[];
  recent: AiCallLog[];
}

export interface ProjectAnswer {
  answer: string;
  unknown: boolean;
  sources: {
    ref: string;
    kind: "data" | "document";
    label: string;
    document_id: string | null;
    page: number | null;
  }[];
}

export const aiApi = {
  usage: (orgId: string) => request<AiUsage>(`/orgs/${orgId}/ai/usage`),
  /** « Demander au projet » : réponse chiffrée avec ses sources. */
  ask: (orgId: string, projectId: string, question: string) =>
    request<ProjectAnswer>(`${project(orgId, projectId)}/ask`, json("POST", { question })),
  documents: (orgId: string, projectId: string) =>
    request<SourceDocument[]>(`${project(orgId, projectId)}/documents`),
  upload: (orgId: string, projectId: string, file: File) => {
    const body = new FormData();
    body.append("file", file);
    return request<SourceDocument>(`${project(orgId, projectId)}/documents`, {
      method: "POST",
      body,
    });
  },
  deleteDocument: (orgId: string, projectId: string, documentId: string) =>
    request<void>(`${project(orgId, projectId)}/documents/${documentId}`, { method: "DELETE" }),
  search: (orgId: string, projectId: string, q: string) =>
    request<SearchHit[]>(
      `${project(orgId, projectId)}/documents/search?q=${encodeURIComponent(q)}`,
    ),
  extract: (orgId: string, projectId: string) =>
    request<Job>(`${project(orgId, projectId)}/ai/logframe-extraction`, { method: "POST" }),
  job: (orgId: string, jobId: string) => request<Job>(`/orgs/${orgId}/jobs/${jobId}`),
  proposals: (orgId: string, projectId: string) =>
    request<Proposal[]>(`${project(orgId, projectId)}/proposals`),
  apply: (orgId: string, projectId: string, proposalId: string, body: ApplyLogframe) =>
    request<Proposal>(
      `${project(orgId, projectId)}/proposals/${proposalId}/apply`,
      json("POST", body),
    ),
  reject: (orgId: string, projectId: string, proposalId: string) =>
    request<Proposal>(`${project(orgId, projectId)}/proposals/${proposalId}/reject`, {
      method: "POST",
    }),
};

// --- Termes de référence (étape 4) --------------------------------------------

export type TorStatus = "draft" | "submitted" | "approved";

export interface TorSection {
  key: string;
  title: string;
  content: string;
}

export interface TorSummary {
  id: string;
  activity_id: string;
  title: string;
  status: TorStatus;
  version: number;
  updated_at: string;
}

export interface Tor extends TorSummary {
  project_id: string;
  sections: TorSection[];
  missing_information: string[];
  review_comment: string;
  submitted_at: string | null;
  approved_at: string | null;
  created_at: string;
}

export interface TorVersion {
  id: string;
  version: number;
  title: string;
  note: string;
  created_by: string | null;
  created_at: string;
}

// --- Plan de suivi-évaluation ---------------------------------------------------------

export type MealPlan = components["schemas"]["MealPlanOut"];
export type MealPlanIndicator = components["schemas"]["PlanIndicator"];
export type MealPlanMilestone = components["schemas"]["PlanMilestone"];
export type MealPlanSection = components["schemas"]["PlanSection"];
export type MilestoneKind = MealPlanMilestone["kind"];
export type ScheduleValidation = components["schemas"]["ScheduleValidationOut"];
export type ScheduleReview = components["schemas"]["ScheduleReviewOut"];
export type ScheduleChange = components["schemas"]["ScheduleChangeOut"];
export type SchedulePeriod = components["schemas"]["SchedulePeriod"];
export type ScheduleReviewItem = components["schemas"]["ScheduleReviewItem"];

export const mealPlanApi = {
  reviewSchedule: (orgId: string, projectId: string) =>
    request<ScheduleReview>(`${project(orgId, projectId)}/schedule/review`),
  validation: (orgId: string, projectId: string) =>
    request<ScheduleValidation>(`${project(orgId, projectId)}/schedule/validation`),
  validateSchedule: (orgId: string, projectId: string) =>
    request<ScheduleValidation>(`${project(orgId, projectId)}/schedule/validate`, {
      method: "POST",
    }),
  reopenSchedule: (orgId: string, projectId: string) =>
    request<ScheduleValidation>(`${project(orgId, projectId)}/schedule/validate`, {
      method: "DELETE",
    }),
  get: (orgId: string, projectId: string) =>
    request<MealPlan | null>(`${project(orgId, projectId)}/meal-plan`),
  propose: (orgId: string, projectId: string) =>
    request<MealPlan>(`${project(orgId, projectId)}/meal-plan/propose`, { method: "POST" }),
  update: (
    orgId: string,
    projectId: string,
    body: {
      indicators: MealPlanIndicator[];
      calendar: MealPlanMilestone[];
      sections: MealPlanSection[];
    },
  ) => request<MealPlan>(`${project(orgId, projectId)}/meal-plan`, json("PUT", body)),
  complete: (orgId: string, projectId: string, instructions: string) =>
    request<Job>(`${project(orgId, projectId)}/meal-plan/complete`, json("POST", { instructions })),
  approve: (orgId: string, projectId: string) =>
    request<components["schemas"]["ApproveOut"]>(`${project(orgId, projectId)}/meal-plan/approve`, {
      method: "POST",
    }),
  reopen: (orgId: string, projectId: string) =>
    request<MealPlan>(`${project(orgId, projectId)}/meal-plan/reopen`, { method: "POST" }),
  exportPath: (orgId: string, projectId: string, format: "xlsx" | "docx" | "pdf") =>
    `${project(orgId, projectId)}/meal-plan/export.${format}`,
};

export const torApi = {
  list: (orgId: string, projectId: string) =>
    request<TorSummary[]>(`${project(orgId, projectId)}/tors`),
  get: (orgId: string, projectId: string, torId: string) =>
    request<Tor>(`${project(orgId, projectId)}/tors/${torId}`),
  create: (orgId: string, projectId: string, activityId: string) =>
    request<Tor>(`${project(orgId, projectId)}/activities/${activityId}/tor`, { method: "POST" }),
  generate: (orgId: string, projectId: string, activityId: string, instructions: string) =>
    request<Job>(
      `${project(orgId, projectId)}/activities/${activityId}/tor/generate`,
      json("POST", { instructions }),
    ),
  update: (
    orgId: string,
    projectId: string,
    torId: string,
    body: { title: string; sections: TorSection[]; from_traceo?: string[] },
  ) => request<Tor>(`${project(orgId, projectId)}/tors/${torId}`, json("PUT", body)),
  /** « Élaborer plus » : Trasséo propose une version approfondie d'une section. */
  elaborate: (
    orgId: string,
    projectId: string,
    torId: string,
    sectionKey: string,
    instructions: string,
  ) =>
    request<Job>(
      `${project(orgId, projectId)}/tors/${torId}/elaborate`,
      json("POST", { section_key: sectionKey, instructions }),
    ),
  transition: (
    orgId: string,
    projectId: string,
    torId: string,
    action: "submit" | "approve" | "return" | "reopen",
    comment = "",
  ) =>
    request<Tor>(
      `${project(orgId, projectId)}/tors/${torId}/${action}`,
      action === "approve" || action === "return" ? json("POST", { comment }) : { method: "POST" },
    ),
  remove: (orgId: string, projectId: string, torId: string) =>
    request<void>(`${project(orgId, projectId)}/tors/${torId}`, { method: "DELETE" }),
  versions: (orgId: string, projectId: string, torId: string) =>
    request<TorVersion[]>(`${project(orgId, projectId)}/tors/${torId}/versions`),
  exportPath: (orgId: string, projectId: string, torId: string, format: "docx" | "pdf") =>
    `${project(orgId, projectId)}/tors/${torId}/export.${format}`,
};

// --- Apprentissage des TdR : ce que Trasséo retient pour l'organisation ------------

export type KnowledgeKind = "edit" | "approved" | "reference" | "note";
export type KnowledgeUse = "context" | "model";

export interface KnowledgeItem {
  id: string;
  kind: KnowledgeKind;
  use_as: KnowledgeUse;
  title: string;
  section_key: string;
  donor: string;
  active: boolean;
  validated: boolean;
  preview: string;
  chars: number;
  used_count: number;
  last_used_at: string | null;
  source_tor_id: string | null;
  source_project_id: string | null;
  template_id: string | null;
  created_at: string;
  updated_at: string;
}

export interface KnowledgeDetail extends KnowledgeItem {
  before: string;
  content: string;
}

export interface KnowledgeList {
  learning: boolean;
  items: KnowledgeItem[];
}

export interface KnowledgeUpload {
  item: KnowledgeItem;
  template: { id: string; name: string; sections: number; is_default: boolean } | null;
  template_note: "" | "no_sections" | "plan";
}

const knowledgePath = (orgId: string) => `/orgs/${orgId}/tor-knowledge`;

export const torKnowledgeApi = {
  list: (orgId: string) => request<KnowledgeList>(knowledgePath(orgId)),
  get: (orgId: string, id: string) => request<KnowledgeDetail>(`${knowledgePath(orgId)}/${id}`),
  setLearning: (orgId: string, enabled: boolean) =>
    request<{ enabled: boolean }>(`${knowledgePath(orgId)}/learning`, json("PUT", { enabled })),
  addNote: (orgId: string, content: string, donor = "") =>
    request<KnowledgeItem>(`${knowledgePath(orgId)}/notes`, json("POST", { content, donor })),
  upload: (orgId: string, file: File, useAs: KnowledgeUse, donor = "") => {
    const body = new FormData();
    body.append("file", file);
    body.append("use_as", useAs);
    body.append("donor", donor);
    return request<KnowledgeUpload>(`${knowledgePath(orgId)}/upload`, { method: "POST", body });
  },
  update: (
    orgId: string,
    id: string,
    body: Partial<Pick<KnowledgeDetail, "active" | "title" | "content" | "donor" | "use_as">>,
  ) => request<KnowledgeItem>(`${knowledgePath(orgId)}/${id}`, json("PATCH", body)),
  remove: (orgId: string, id: string) =>
    request<void>(`${knowledgePath(orgId)}/${id}`, { method: "DELETE" }),
};

// --- Exécution et collecte (étape 5) -------------------------------------------

export interface Participants {
  women: number;
  men: number;
  girls: number;
  boys: number;
  with_disability: number;
}

export type ExecutionStatus = "in_progress" | "completed";
export type EvidenceKind =
  "report" | "study" | "minutes" | "attendance" | "photo" | "audio" | "video" | "other";
export const EVIDENCE_KINDS: EvidenceKind[] = [
  "photo",
  "audio",
  "video",
  "report",
  "study",
  "minutes",
  "attendance",
  "other",
];

/** Documents attendus après une activité, dans l'ordre d'affichage. */
export const DOCUMENT_KEYS = [
  "activity_report",
  "study_report",
  "progress_report",
  "minutes",
  "attendance",
  "photos",
] as const;
export type DocumentKey = (typeof DOCUMENT_KEYS)[number];
export const DEFAULT_DOCUMENTS: DocumentKey[] = ["activity_report", "progress_report"];
export type DocumentState = "missing" | "to_validate" | "done";

export interface ExpectedDocument {
  key: DocumentKey;
  expected: boolean;
  state: DocumentState;
}

/** Activité réalisée dont il manque des documents, ou le rapport à valider. */
export interface PendingDocuments {
  /** Absente : activité marquée terminée sans exécution saisie. */
  execution_id: string | null;
  activity_id: string;
  label: string;
  done_on: string | null;
  responsible_id: string | null;
  responsible_name: string;
  missing: DocumentKey[];
  to_validate: boolean;
}

export interface ExecutionInput {
  activity_id: string;
  title: string;
  start_date: string;
  end_date: string | null;
  location: string;
  latitude: number | null;
  longitude: number | null;
  participants: Participants;
  notes: string;
  status: ExecutionStatus;
  client_uuid: string;
  /** Liens vers les sources de vérification hébergées ailleurs (Google Drive, Photos…). */
  links?: ExecutionLinkInput[];
  expected_documents?: DocumentKey[];
}

export const LINK_KINDS = [
  "google_drive",
  "google_photos",
  "onedrive",
  "dropbox",
  "youtube",
  "kobo",
  "other",
] as const;
export type LinkKind = (typeof LINK_KINDS)[number];

export interface ExecutionLinkInput {
  url: string;
  label?: string;
}

export interface ExecutionLink {
  id: string;
  url: string;
  label: string;
  kind: LinkKind;
  added_by: string | null;
  created_at: string;
}

export interface Execution extends Omit<
  ExecutionInput,
  "latitude" | "longitude" | "client_uuid" | "links" | "expected_documents"
> {
  id: string;
  latitude: string | null;
  longitude: string | null;
  client_uuid: string | null;
  participants_total: number;
  evidence_count: number;
  link_count: number;
  documents: ExpectedDocument[];
  spent: string;
  created_at: string;
}

export interface Evidence {
  id: string;
  execution_id: string;
  kind: EvidenceKind;
  filename: string;
  content_type: string;
  size_bytes: number;
  caption: string;
  taken_at: string | null;
  latitude: string | null;
  longitude: string | null;
  consent_given: boolean;
  consent_method: ConsentMethod | "";
  consent_recorded_at: string | null;
  has_thumbnail: boolean;
  page_count: number;
  faces: number;
  blur_faces: boolean;
  created_at: string;
}

export interface ExecutionExpense {
  id: string;
  budget_line_id: string;
  amount: string;
  spent_on: string;
  reference: string;
  description: string;
}

export interface ExecutionDetail extends Execution {
  evidence: Evidence[];
  links: ExecutionLink[];
  expenses: ExecutionExpense[];
  planned: string;
  report_validated_at: string | null;
  can_validate_report: boolean;
}

/** Façon dont le consentement a été recueilli (preuve en cas de contrôle). */
export type ConsentMethod = "oral" | "written" | "guardian" | "community";
export const CONSENT_METHODS: ConsentMethod[] = ["oral", "written", "guardian", "community"];

export interface EvidenceInput {
  kind: EvidenceKind;
  caption: string;
  consent_given: boolean;
  consent_method?: ConsentMethod;
  client_uuid: string;
  // Lus sur le téléphone avant compression (la photo envoyée n'a plus d'EXIF).
  taken_at?: string;
  latitude?: number;
  longitude?: number;
}

/** Une page d'une liste longue, la plus récente d'abord. */
export interface Page<T> {
  items: T[];
  total: number;
  limit: number;
  offset: number;
}

/** Taille des pages des listes longues (exécutions, plaintes). */
export const PAGE_SIZE = 50;

function searchParams(filters: Record<string, string | number | boolean | null | undefined>) {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(filters))
    if (value !== undefined && value !== null && value !== "" && value !== false)
      params.set(key, String(value));
  const text = params.toString();
  return text ? `?${text}` : "";
}

export interface ExecutionFilters {
  activity_id?: string;
  status?: ExecutionStatus;
  q?: string;
  limit?: number;
  offset?: number;
}

/** Bilan des exécutions d'une activité, calculé par le serveur. */
export interface ActivityRuns {
  activity_id: string;
  count: number;
  completed: number;
  last_start_date: string;
  /** Mois d'exécution (premier jour du mois, AAAA-MM-JJ). */
  months: string[];
  participants: Participants;
  approved_reports: number;
}

/** Au-delà, une preuve est envoyée par morceaux de `CHUNK_BYTES`. */
export const CHUNKED_FROM = 2 * 1024 * 1024;
export const CHUNK_BYTES = 512 * 1024;

async function sendInChunks(base: string, uploadId: string, file: Blob): Promise<void> {
  const url = `${base}/uploads/${uploadId}`;
  let { received } = await request<{ received: number }>(url);
  while (received < file.size) {
    const end = Math.min(received + CHUNK_BYTES, file.size);
    try {
      ({ received } = await request<{ received: number }>(url, {
        method: "PUT",
        headers: { "Content-Range": `bytes ${received}-${end - 1}/${file.size}` },
        body: file.slice(received, end),
      }));
    } catch (error) {
      // Morceau hors séquence (envoi repris ailleurs) : on relit la position et on reprend.
      if (!(error instanceof ApiError) || error.status !== 409) throw error;
      const before = received;
      ({ received } = await request<{ received: number }>(url));
      if (received === before) throw error;
    }
  }
}

export type ParticipantCategory = "women" | "men" | "girls" | "boys";

/** Ligne de liste de présence : un code pseudonymisé, jamais le nom. */
export interface AttendanceItem {
  code: string;
  category: ParticipantCategory;
  with_disability: boolean;
}

/** Notes de déroulement à mettre en forme, avec ce que la fiche dit déjà. */
export interface NarrativeRequest {
  notes: string;
  start_date: string | null;
  end_date: string | null;
  location: string;
  participants: Participants;
}

/** D'où vient une proposition tirée d'un document, et si le passage cité y a été retrouvé. */
interface EvidenceSource {
  source_document: number | null;
  source_page: number | null;
  source_quote: string;
  verified: boolean;
  /** Page lue en image (scan, photo) : la citation ne peut pas être contrôlée. */
  scanned: boolean;
}

export type EntryField =
  "title" | "start_date" | "end_date" | "location" | keyof Participants | "notes";

export interface ProposedEntryField extends EvidenceSource {
  field: EntryField;
  value: string;
}

export interface ProposedIndicatorValue extends EvidenceSource {
  indicator_id: string;
  code: string;
  name: string;
  unit: string;
  aggregation: Aggregation;
  value: string;
  numerator: string | null;
  denominator: string | null;
  breakdown: Record<string, Record<string, string>>;
  period_start: string;
  period_end: string;
  comment: string;
  /** Valeurs déjà saisies sur la même période. */
  recorded: { period_start: string; period_end: string; value: string }[];
}

/** Saisie proposée à partir des documents de preuve, dans l'ordre des fichiers envoyés. */
export interface EvidenceProposal {
  summary: string;
  documents: { filename: string; kind: EvidenceKind; caption: string }[];
  fields: ProposedEntryField[];
  indicators: ProposedIndicatorValue[];
  warnings: string[];
}

export const executionsApi = {
  attendance: (orgId: string, projectId: string, executionId: string) =>
    request<{ items: AttendanceItem[]; participants: Participants }>(
      `${project(orgId, projectId)}/executions/${executionId}/attendance`,
    ),
  setAttendance: (
    orgId: string,
    projectId: string,
    executionId: string,
    items: AttendanceItem[],
    updateCounts = true,
  ) =>
    request<{ items: AttendanceItem[]; participants: Participants }>(
      `${project(orgId, projectId)}/executions/${executionId}/attendance`,
      json("PUT", { items, update_counts: updateCounts }),
    ),
  list: (orgId: string, projectId: string, filters: ExecutionFilters = {}) =>
    request<Page<Execution>>(
      `${project(orgId, projectId)}/executions${searchParams({ limit: PAGE_SIZE, ...filters })}`,
    ),
  summary: (orgId: string, projectId: string) =>
    request<ActivityRuns[]>(`${project(orgId, projectId)}/executions/summary`),
  get: (orgId: string, projectId: string, executionId: string) =>
    request<ExecutionDetail>(`${project(orgId, projectId)}/executions/${executionId}`),
  create: (orgId: string, projectId: string, body: ExecutionInput) =>
    request<ExecutionDetail>(`${project(orgId, projectId)}/executions`, json("POST", body)),
  pendingDocuments: (orgId: string, projectId: string) =>
    request<PendingDocuments[]>(`${project(orgId, projectId)}/pending-documents`),
  /** Le responsable valide le rapport d'activité transmis, ou revient sur sa validation. */
  validateReport: (orgId: string, projectId: string, executionId: string, validated: boolean) =>
    request<ExecutionDetail>(
      `${project(orgId, projectId)}/executions/${executionId}/report-validation`,
      json("PUT", { validated }),
    ),
  /** Rapport de déroulement proposé à partir des notes : la tâche rend `content`. */
  draftNarrative: (orgId: string, projectId: string, activityId: string, body: NarrativeRequest) =>
    request<Job>(
      `${project(orgId, projectId)}/activities/${activityId}/narrative`,
      json("POST", body),
    ),
  /** Lecture de documents de preuve : la tâche rend une EvidenceProposal (1 crédit). */
  analyzeEvidence: (
    orgId: string,
    projectId: string,
    activityId: string,
    files: { file: Blob; filename: string }[],
  ) => {
    const body = new FormData();
    for (const { file, filename } of files) body.append("files", file, filename);
    return request<Job>(`${project(orgId, projectId)}/activities/${activityId}/evidence-analysis`, {
      method: "POST",
      body,
    });
  },
  update: (
    orgId: string,
    projectId: string,
    executionId: string,
    body: Partial<Omit<ExecutionInput, "activity_id" | "client_uuid">>,
  ) =>
    request<ExecutionDetail>(
      `${project(orgId, projectId)}/executions/${executionId}`,
      json("PATCH", body),
    ),
  remove: (orgId: string, projectId: string, executionId: string) =>
    request<void>(`${project(orgId, projectId)}/executions/${executionId}`, {
      method: "DELETE",
    }),
  upload: async (
    orgId: string,
    projectId: string,
    executionId: string,
    file: Blob,
    filename: string,
    meta: EvidenceInput,
  ) => {
    const body = new FormData();
    const base = project(orgId, projectId);
    if (file.size > CHUNKED_FROM) {
      // Fichier lourd : envoyé par morceaux, l'envoi reprend où il s'était arrêté après une
      // coupure (l'identifiant de l'envoi est celui de la preuve dans la file d'attente).
      await sendInChunks(base, meta.client_uuid, file);
      body.append("upload_id", meta.client_uuid);
      body.append("upload_filename", filename);
      body.append("upload_content_type", file.type);
    } else body.append("file", file, filename);
    body.append("kind", meta.kind);
    body.append("caption", meta.caption);
    body.append("consent_given", String(meta.consent_given));
    if (meta.consent_given && meta.consent_method)
      body.append("consent_method", meta.consent_method);
    body.append("client_uuid", meta.client_uuid);
    if (meta.taken_at) body.append("taken_at", meta.taken_at);
    if (meta.latitude !== undefined && meta.longitude !== undefined) {
      body.append("latitude", String(meta.latitude));
      body.append("longitude", String(meta.longitude));
    }
    return request<Evidence>(`${base}/executions/${executionId}/evidence`, {
      method: "POST",
      body,
    });
  },
  updateEvidence: (
    orgId: string,
    projectId: string,
    evidenceId: string,
    body: Partial<Pick<EvidenceInput, "kind" | "caption" | "consent_given" | "consent_method">> & {
      blur_faces?: boolean;
    },
  ) =>
    request<Evidence>(`${project(orgId, projectId)}/evidence/${evidenceId}`, json("PATCH", body)),
  addLink: (orgId: string, projectId: string, executionId: string, body: ExecutionLinkInput) =>
    request<ExecutionLink>(
      `${project(orgId, projectId)}/executions/${executionId}/links`,
      json("POST", body),
    ),
  removeLink: (orgId: string, projectId: string, linkId: string) =>
    request<void>(`${project(orgId, projectId)}/execution-links/${linkId}`, { method: "DELETE" }),
  removeEvidence: (orgId: string, projectId: string, evidenceId: string) =>
    request<void>(`${project(orgId, projectId)}/evidence/${evidenceId}`, { method: "DELETE" }),
  evidencePath: (
    orgId: string,
    projectId: string,
    evidenceId: string,
    variant: "file" | "thumbnail",
  ) => `${project(orgId, projectId)}/evidence/${evidenceId}/${variant}`,
  addExpense: (
    orgId: string,
    projectId: string,
    executionId: string,
    body: ExpenseInput & { budget_line_id: string },
  ) =>
    request<ExecutionExpense>(
      `${project(orgId, projectId)}/executions/${executionId}/expenses`,
      json("POST", body),
    ),
};

// --- Rapports narratifs (étape 6) ----------------------------------------------

export interface ReportSummary {
  id: string;
  execution_id: string;
  title: string;
  status: TorStatus;
  version: number;
  updated_at: string;
}

export interface ReportSource {
  ref: string;
  label: string;
  evidence_id: string | null;
}

export interface IndicatorSuggestion {
  indicator_id: string;
  code: string;
  name: string;
  unit: string;
  value: string;
  justification: string;
  source_ref: string;
  applied_value_id: string | null;
}

export interface Report extends ReportSummary {
  project_id: string;
  sections: TorSection[];
  sources: ReportSource[];
  missing_information: string[];
  indicator_suggestions: IndicatorSuggestion[];
  review_comment: string;
  submitted_at: string | null;
  approved_at: string | null;
  created_at: string;
}

export const reportsApi = {
  list: (orgId: string, projectId: string, executionId?: string) =>
    request<ReportSummary[]>(
      `${project(orgId, projectId)}/reports${executionId ? `?execution_id=${executionId}` : ""}`,
    ),
  get: (orgId: string, projectId: string, reportId: string) =>
    request<Report>(`${project(orgId, projectId)}/reports/${reportId}`),
  generate: (orgId: string, projectId: string, executionId: string) =>
    request<Job>(`${project(orgId, projectId)}/executions/${executionId}/report/generate`, {
      method: "POST",
    }),
  update: (
    orgId: string,
    projectId: string,
    reportId: string,
    body: { title: string; sections: TorSection[] },
  ) => request<Report>(`${project(orgId, projectId)}/reports/${reportId}`, json("PUT", body)),
  transition: (
    orgId: string,
    projectId: string,
    reportId: string,
    action: "submit" | "approve" | "return" | "reopen",
    comment = "",
  ) =>
    request<Report>(
      `${project(orgId, projectId)}/reports/${reportId}/${action}`,
      action === "approve" || action === "return" ? json("POST", { comment }) : { method: "POST" },
    ),
  applySuggestion: (
    orgId: string,
    projectId: string,
    reportId: string,
    index: number,
    value: string,
  ) =>
    request<Report>(
      `${project(orgId, projectId)}/reports/${reportId}/suggestions/${index}/apply`,
      json("POST", { value }),
    ),
  remove: (orgId: string, projectId: string, reportId: string) =>
    request<void>(`${project(orgId, projectId)}/reports/${reportId}`, { method: "DELETE" }),
  versions: (orgId: string, projectId: string, reportId: string) =>
    request<TorVersion[]>(`${project(orgId, projectId)}/reports/${reportId}/versions`),
  exportPath: (orgId: string, projectId: string, reportId: string, format: "docx" | "pdf") =>
    `${project(orgId, projectId)}/reports/${reportId}/export.${format}`,
};

// --- Rapports périodiques (étape 7) ---------------------------------------------

export type PeriodicKind = "monthly" | "quarterly" | "annual" | "donor";
export const PERIODIC_KINDS: PeriodicKind[] = ["monthly", "quarterly", "annual", "donor"];

export interface PeriodicSummary {
  id: string;
  kind: PeriodicKind;
  period_start: string;
  period_end: string;
  title: string;
  status: TorStatus;
  version: number;
  updated_at: string;
  /** Revue technique du chargé MEAL faite (chiffres, indicateurs, preuves). */
  reviewed_at?: string | null;
  /** Envoyé au bailleur. */
  sent_at?: string | null;
}

export interface Periodic extends PeriodicSummary {
  project_id: string;
  sections: TorSection[];
  sources: ReportSource[];
  missing_information: string[];
  instructions: string;
  review_comment: string;
  submitted_at: string | null;
  approved_at: string | null;
  created_at: string;
  sent_version?: number | null;
  sent_to?: string;
  sent_note?: string;
  donor_feedback?: string;
  donor_feedback_at?: string | null;
}

const periodicPath = (orgId: string, projectId: string, reportId = "") =>
  `${project(orgId, projectId)}/periodic-reports${reportId ? `/${reportId}` : ""}`;

export const periodicApi = {
  list: (orgId: string, projectId: string) =>
    request<PeriodicSummary[]>(periodicPath(orgId, projectId)),
  get: (orgId: string, projectId: string, reportId: string) =>
    request<Periodic>(periodicPath(orgId, projectId, reportId)),
  create: (
    orgId: string,
    projectId: string,
    body: {
      kind: PeriodicKind;
      period_start: string;
      period_end: string;
      instructions: string;
      template_id?: string | null;
    },
  ) => request<Periodic>(periodicPath(orgId, projectId), json("POST", body)),
  generate: (orgId: string, projectId: string, reportId: string) =>
    request<Job>(`${periodicPath(orgId, projectId, reportId)}/generate`, { method: "POST" }),
  refresh: (orgId: string, projectId: string, reportId: string) =>
    request<Periodic>(`${periodicPath(orgId, projectId, reportId)}/refresh`, { method: "POST" }),
  update: (
    orgId: string,
    projectId: string,
    reportId: string,
    body: { title: string; sections: TorSection[] },
  ) => request<Periodic>(periodicPath(orgId, projectId, reportId), json("PUT", body)),
  transition: (
    orgId: string,
    projectId: string,
    reportId: string,
    action: "submit" | "approve" | "return" | "reopen",
    comment = "",
  ) =>
    request<Periodic>(
      `${periodicPath(orgId, projectId, reportId)}/${action}`,
      action === "approve" || action === "return" ? json("POST", { comment }) : { method: "POST" },
    ),
  /** Revue technique MEAL (chargé MEAL ou administrateur, pas l'auteur). */
  check: (orgId: string, projectId: string, reportId: string) =>
    request<Periodic>(`${periodicPath(orgId, projectId, reportId)}/check`, { method: "POST" }),
  send: (orgId: string, projectId: string, reportId: string, body: { to: string; note: string }) =>
    request<Periodic>(`${periodicPath(orgId, projectId, reportId)}/send`, json("POST", body)),
  feedback: (orgId: string, projectId: string, reportId: string, comment: string) =>
    request<Periodic>(
      `${periodicPath(orgId, projectId, reportId)}/feedback`,
      json("POST", { comment }),
    ),
  remove: (orgId: string, projectId: string, reportId: string) =>
    request<void>(periodicPath(orgId, projectId, reportId), { method: "DELETE" }),
  versions: (orgId: string, projectId: string, reportId: string) =>
    request<TorVersion[]>(`${periodicPath(orgId, projectId, reportId)}/versions`),
  exportPath: (orgId: string, projectId: string, reportId: string, format: "docx" | "pdf") =>
    `${periodicPath(orgId, projectId, reportId)}/export.${format}`,
  evidencePath: (orgId: string, projectId: string, reportId: string) =>
    `${periodicPath(orgId, projectId, reportId)}/evidence.zip`,
};

// --- Plaintes et retours, leçons apprises (étape 7) -----------------------------------

export type FeedbackChannel =
  "hotline" | "suggestion_box" | "community_meeting" | "field_visit" | "sms" | "email" | "other";
export const FEEDBACK_CHANNELS: FeedbackChannel[] = [
  "community_meeting",
  "field_visit",
  "hotline",
  "suggestion_box",
  "sms",
  "email",
  "other",
];
export type FeedbackCategory =
  | "information"
  | "suggestion"
  | "appreciation"
  | "complaint"
  | "fraud"
  | "sexual_exploitation"
  | "safety"
  | "other";
export const FEEDBACK_CATEGORIES: FeedbackCategory[] = [
  "complaint",
  "information",
  "suggestion",
  "appreciation",
  "fraud",
  "sexual_exploitation",
  "safety",
  "other",
];
export const SENSITIVE_CATEGORIES: FeedbackCategory[] = ["fraud", "sexual_exploitation", "safety"];
export type FeedbackStatus = "received" | "in_progress" | "responded" | "closed";
export const FEEDBACK_STATUSES: FeedbackStatus[] = [
  "received",
  "in_progress",
  "responded",
  "closed",
];

export interface FeedbackEntry {
  id: string;
  project_id: string;
  reference: string;
  received_on: string;
  channel: FeedbackChannel;
  category: FeedbackCategory;
  sensitive: boolean;
  description: string;
  location: string;
  activity_id: string | null;
  anonymous: boolean;
  /** Vide dans la liste : le contact se lit sur la fiche (`feedbackEntry`), journalisée. */
  contact: string;
  /** Un contact existe et la personne connectée peut le lire. */
  has_contact: boolean;
  /** Accord pour être contacté sur WhatsApp : "yes", "no" (STOP) ou "" (pas demandé). */
  whatsapp_consent?: WhatsAppConsent;
  status: FeedbackStatus;
  assigned_to: string | null;
  response: string;
  responded_on: string | null;
  closed_on: string | null;
  created_by: string | null;
  created_at: string;
  due_on: string;
  overdue: boolean;
  response_days: number | null;
  sms_count: number;
  // Le dernier SMS de l'échange vient de la personne : elle attend une réponse.
  sms_awaiting_reply: boolean;
  /** Tri automatique d'un retour reçu par SMS ou WhatsApp : une proposition à valider. */
  ai_triage?: (FeedbackSuggestion & { at: string; prompt_version: string }) | null;
}

export interface FeedbackFilters {
  status?: FeedbackStatus;
  /** Retours pas encore répondus (reçus ou en cours). */
  open?: boolean;
  category?: FeedbackCategory;
  q?: string;
  limit?: number;
  offset?: number;
}

export type WhatsAppConsent = "" | "yes" | "no";
export type MessageChannel = "sms" | "whatsapp";
/** « auto » : canal par défaut de la plateforme (WhatsApp), repli SMS. */
export type SendChannel = "auto" | MessageChannel;
export const SEND_CHANNELS: SendChannel[] = ["auto", "whatsapp", "sms"];

export interface SmsMessage {
  id: string;
  feedback_id: string | null;
  channel: MessageChannel;
  direction: "inbound" | "outbound";
  phone: string;
  body: string;
  status: string;
  provider: string;
  error: string;
  /** Modèle WhatsApp approuvé utilisé (invitation à répondre hors fenêtre de 24 h). */
  template: string;
  status_at?: string | null;
  sent_by: string | null;
  created_at: string;
}

export interface ChannelConfig {
  channel: MessageChannel;
  provider: string;
  simulated: boolean;
  error: string;
}

export interface SmsConfig {
  channels: ChannelConfig[];
  sender: string;
  inbound_enabled: boolean;
  /** Canal par défaut choisi dans le back-office. */
  default_channel: MessageChannel;
}

export interface FeedbackIn {
  received_on: string;
  channel: FeedbackChannel;
  category: FeedbackCategory;
  // Absent : déduit de la catégorie par l'API.
  sensitive?: boolean | null;
  description: string;
  location: string;
  activity_id: string | null;
  anonymous: boolean;
  contact: string;
  whatsapp_consent?: WhatsAppConsent;
  client_uuid: string;
}

export interface FeedbackSuggestion {
  category: FeedbackCategory;
  sensitive: boolean;
  urgency: "low" | "normal" | "high";
  summary: string;
  justification: string;
  /** Le modèle a refusé de lire le retour : à traiter comme sensible et à classer à la main. */
  refused?: boolean;
}

export interface FeedbackStats {
  total: number;
  open: number;
  overdue: number;
  response_rate: number | null;
  average_response_days: number | null;
  by_status: Partial<Record<FeedbackStatus, number>>;
  by_category: Partial<Record<FeedbackCategory, number>>;
  by_channel: Partial<Record<FeedbackChannel, number>>;
  hidden_sensitive: number;
}

export interface Lesson {
  id: string;
  project_id: string;
  project_code: string;
  title: string;
  description: string;
  recommendation: string;
  tags: string[];
  activity_id: string | null;
  source_report_id: string | null;
  created_by: string | null;
  created_at: string;
}

export type LessonIn = Pick<
  Lesson,
  "title" | "description" | "recommendation" | "tags" | "activity_id" | "source_report_id"
>;

export interface FeedbackTrends {
  job_id: string;
  generated_at: string | null;
  period_start: string;
  period_end: string;
  analysed: number;
  sensitive: number;
  overview: string;
  themes: {
    title: string;
    summary: string;
    references: string[];
    locations: string[];
    weak_signal: boolean;
  }[];
  lessons: { title: string; description: string; recommendation: string }[];
}

export const accountabilityApi = {
  feedback: (orgId: string, projectId: string, filters: FeedbackFilters = {}) =>
    request<Page<FeedbackEntry>>(
      `${project(orgId, projectId)}/feedback${searchParams({ limit: PAGE_SIZE, ...filters })}`,
    ),
  feedbackEntry: (orgId: string, projectId: string, feedbackId: string) =>
    request<FeedbackEntry>(`${project(orgId, projectId)}/feedback/${feedbackId}`),
  feedbackStats: (orgId: string, projectId: string) =>
    request<FeedbackStats>(`${project(orgId, projectId)}/feedback/stats`),
  classifyFeedback: (
    orgId: string,
    projectId: string,
    body: { description: string; channel: FeedbackChannel },
  ) =>
    request<FeedbackSuggestion>(
      `${project(orgId, projectId)}/feedback/classify`,
      json("POST", body),
    ),
  addFeedback: (orgId: string, projectId: string, body: FeedbackIn) =>
    request<FeedbackEntry>(`${project(orgId, projectId)}/feedback`, json("POST", body)),
  updateFeedback: (
    orgId: string,
    projectId: string,
    feedbackId: string,
    body: Partial<
      Pick<
        FeedbackEntry,
        | "status"
        | "assigned_to"
        | "response"
        | "responded_on"
        | "category"
        | "sensitive"
        | "whatsapp_consent"
      >
    >,
  ) =>
    request<FeedbackEntry>(
      `${project(orgId, projectId)}/feedback/${feedbackId}`,
      json("PATCH", body),
    ),
  deleteFeedback: (orgId: string, projectId: string, feedbackId: string) =>
    request<void>(`${project(orgId, projectId)}/feedback/${feedbackId}`, { method: "DELETE" }),
  smsConfig: (orgId: string) => request<SmsConfig>(`/orgs/${orgId}/sms/config`),
  feedbackSms: (orgId: string, projectId: string, feedbackId: string) =>
    request<SmsMessage[]>(`${project(orgId, projectId)}/feedback/${feedbackId}/sms`),
  sendSms: (
    orgId: string,
    projectId: string,
    feedbackId: string,
    body: string,
    channel: SendChannel,
  ) =>
    request<SmsMessage>(
      `${project(orgId, projectId)}/feedback/${feedbackId}/sms`,
      json("POST", { body, channel }),
    ),
  simulateSmsReply: (
    orgId: string,
    projectId: string,
    feedbackId: string,
    body: string,
    channel: MessageChannel,
  ) =>
    request<SmsMessage>(
      `${project(orgId, projectId)}/feedback/${feedbackId}/sms/simulate`,
      json("POST", { body, channel }),
    ),
  lessons: (orgId: string, projectId: string | null, q = "", tag = "") => {
    const params = new URLSearchParams();
    if (q) params.set("q", q);
    if (tag) params.set("tag", tag);
    const base = projectId ? `${project(orgId, projectId)}/lessons` : `/orgs/${orgId}/lessons`;
    return request<Lesson[]>(`${base}${params.size ? `?${params}` : ""}`);
  },
  /** Dernière analyse des tendances des retours (null si aucune). */
  feedbackTrends: (orgId: string, projectId: string) =>
    request<FeedbackTrends | null>(`${project(orgId, projectId)}/feedback/trends`),
  startFeedbackTrends: (
    orgId: string,
    projectId: string,
    body: { period_start?: string; period_end?: string } = {},
  ) => request<Job>(`${project(orgId, projectId)}/feedback/trends`, json("POST", body)),
  addLesson: (orgId: string, projectId: string, body: LessonIn) =>
    request<Lesson>(`${project(orgId, projectId)}/lessons`, json("POST", body)),
  updateLesson: (orgId: string, projectId: string, lessonId: string, body: Partial<LessonIn>) =>
    request<Lesson>(`${project(orgId, projectId)}/lessons/${lessonId}`, json("PATCH", body)),
  deleteLesson: (orgId: string, projectId: string, lessonId: string) =>
    request<void>(`${project(orgId, projectId)}/lessons/${lessonId}`, { method: "DELETE" }),
};

// --- Modèles de documents ---------------------------------------------------------------

export const TEMPLATE_KINDS = ["tor", "report", "periodic"] as const;
export type TemplateKind = (typeof TEMPLATE_KINDS)[number];

export interface TemplateSection {
  key: string;
  title: string;
  guidance: string;
}

export interface TemplateLayout {
  header: string;
  footer: string;
  color: string;
}

export interface DocumentTemplate {
  id: string;
  kind: TemplateKind;
  name: string;
  donor: string;
  is_default: boolean;
  sections: TemplateSection[];
  layout: TemplateLayout;
  /** Document modèle téléversé : Trasséo en reprend la structure et le fond. */
  source_name: string;
  /** Taille de son texte (le texte lui-même n'est pas renvoyé). */
  source_chars: number;
  created_at: string;
}

export type TemplateIn = Omit<DocumentTemplate, "id" | "created_at" | "source_chars"> & {
  /** Texte du document modèle : envoyé à la création, ou vide pour le retirer. */
  source_text?: string;
};

export interface BuiltinSection {
  key: string;
  title: string;
  computed: boolean;
}

export type BuiltinTemplates = Record<TemplateKind, BuiltinSection[]>;

/** Format de rapport d'un bailleur livré par Trasséo, à relire avant de l'enregistrer. */
export interface DonorFormat {
  id: string;
  name: string;
  description: string;
  template: TemplateIn;
}

export const templatesApi = {
  list: (orgId: string) => request<DocumentTemplate[]>(`/orgs/${orgId}/templates`),
  donorFormats: (orgId: string) => request<DonorFormat[]>(`/orgs/${orgId}/templates/donor-formats`),
  builtin: (orgId: string) => request<BuiltinTemplates>(`/orgs/${orgId}/templates/builtin`),
  create: (orgId: string, body: TemplateIn) =>
    request<DocumentTemplate>(`/orgs/${orgId}/templates`, json("POST", body)),
  update: (orgId: string, id: string, body: Partial<TemplateIn>) =>
    request<DocumentTemplate>(`/orgs/${orgId}/templates/${id}`, json("PATCH", body)),
  remove: (orgId: string, id: string) =>
    request<void>(`/orgs/${orgId}/templates/${id}`, { method: "DELETE" }),
  /** Modèle proposé à partir d'un document téléversé ; rien n'est enregistré. */
  importFile: (orgId: string, kind: TemplateKind, file: File) => {
    const body = new FormData();
    body.append("file", file);
    body.append("kind", kind);
    return request<TemplateIn>(`/orgs/${orgId}/templates/import`, { method: "POST", body });
  },
};

// --- Formulaires de collecte -------------------------------------------------------------

export const FIELD_TYPES = [
  "text",
  "number",
  "integer",
  "select",
  "multiselect",
  "yesno",
  "date",
  "time",
  "geopoint",
  "note",
  "photo",
  "repeat",
] as const;
export type FieldType = (typeof FIELD_TYPES)[number];
export type FormStatus = "draft" | "published" | "closed";
export type GeoPoint = { latitude: number; longitude: number };
/** Photo déposée (photo_id) ou encore dans la file d'envoi (photo_client_uuid). */
export type PhotoAnswer = { photo_id: string } | { photo_client_uuid: string };
export type AnswerValue =
  string | number | boolean | string[] | GeoPoint | PhotoAnswer | Record<string, AnswerValue>[];
export type ConditionOp = "equals" | "not_equals" | "includes" | "gt" | "lt" | "answered";
export interface Condition {
  key: string;
  op: ConditionOp;
  value: string | number | boolean | null;
}
export type ReviewStatus = "pending" | "validated" | "rejected";

export interface FormField {
  key: string;
  label: string;
  type: FieldType;
  required: boolean;
  options: string[];
  hint: string;
  /** Identifie une personne ou la concerne de près : hors synthèse et hors export par défaut. */
  personal: boolean;
  /** Bornes : valeur d'un nombre, nombre de caractères d'un texte. */
  min?: number | null;
  max?: number | null;
  /** La question ne s'affiche que si toutes ces conditions sont remplies. */
  show_if?: Condition[];
  /** Groupe répété : questions posées pour chaque entrée (min / max comptent les entrées). */
  fields?: FormField[];
  /** Libellé, aide et choix dans d'autres langues ; les réponses gardent les choix d'origine. */
  translations?: Partial<Record<FormLanguage, FieldTranslation>>;
}

export type FormLanguage = "fr" | "en" | "sw" | "ln" | "pt";
export interface FieldTranslation {
  label: string;
  hint: string;
  /** Dans l'ordre des choix d'origine ; "" = choix d'origine affiché. */
  options: string[];
}

export interface CollectionForm {
  id: string;
  project_id: string;
  title: string;
  description: string;
  status: FormStatus;
  fields: FormField[];
  activity_id: string | null;
  created_at: string;
  submissions: number;
  /** Version des questions : augmente quand elles changent après les premières réponses. */
  version: number;
  /** Formulaire KoboToolbox d'origine (vide sinon) et dernière récupération de ses réponses. */
  kobo_asset_uid: string;
  kobo_pulled_at: string | null;
}

export type FormInput = Pick<CollectionForm, "title" | "description" | "activity_id" | "fields"> & {
  kobo_asset_uid?: string;
};

/** Formulaire converti depuis un XLSForm ou KoboToolbox, avec ce qui n'a pas pu être repris. */
export interface FormImport {
  form: FormInput;
  warnings: string[];
}

export interface KoboAsset {
  uid: string;
  name: string;
  deployed: boolean;
  submissions: number;
}

export interface KoboPull {
  added: number;
  already: number;
  rejected: number;
  errors: string[];
  pulled_at: string;
}

export interface KoboSettings {
  server: string;
  token_set: boolean;
}

export const KOBO_SERVERS = ["https://kf.kobotoolbox.org", "https://eu.kobotoolbox.org"] as const;

export const koboApi = {
  settings: (orgId: string) => request<KoboSettings>(`/orgs/${orgId}/kobo`),
  connect: (orgId: string, body: { server: string; token: string }) =>
    request<KoboSettings>(`/orgs/${orgId}/kobo`, json("PUT", body)),
  disconnect: (orgId: string) => request<void>(`/orgs/${orgId}/kobo`, { method: "DELETE" }),
  assets: (orgId: string, projectId: string) =>
    request<KoboAsset[]>(`${project(orgId, projectId)}/forms/kobo/assets`),
  importForm: (orgId: string, projectId: string, assetUid: string) =>
    request<FormImport>(
      `${project(orgId, projectId)}/forms/import/kobo`,
      json("POST", { asset_uid: assetUid }),
    ),
  importXlsForm: (orgId: string, projectId: string, file: File) => {
    const body = new FormData();
    body.append("file", file);
    return request<FormImport>(`${project(orgId, projectId)}/forms/import/xlsform`, {
      method: "POST",
      body,
    });
  },
  pull: (orgId: string, projectId: string, formId: string) =>
    request<KoboPull>(`${project(orgId, projectId)}/forms/${formId}/kobo/pull`, {
      method: "POST",
    }),
};

export interface SubmissionInput {
  answers: Record<string, AnswerValue>;
  location: string;
  latitude: number | null;
  longitude: number | null;
  collected_at: string;
  client_uuid: string;
  /** Version du formulaire remplie (hors ligne, elle peut être ancienne). */
  form_version?: number;
}

export interface Submission extends Omit<SubmissionInput, "client_uuid"> {
  id: string;
  form_version: number;
  form_id: string;
  submitted_by: string | null;
  submitter_name: string;
  review_status: ReviewStatus;
  review_comment: string;
  reviewed_at: string | null;
  possible_duplicate: boolean;
}

export interface SubmissionFilters {
  review?: ReviewStatus | "";
  duplicates?: boolean;
  limit?: number;
  /** Afficher les réponses personnelles (consultation journalisée). */
  personal?: boolean;
}

export interface FieldSummary {
  key: string;
  label: string;
  type: FieldType;
  answered: number;
  personal: boolean;
  /** Groupe répété : nombre total d'entrées. */
  entries?: number | null;
  counts: Record<string, number>;
  total: number | null;
  mean: number | null;
  min: number | null;
  max: number | null;
  samples: string[];
}

export interface FormSummary {
  submissions: number;
  fields: FieldSummary[];
}

export const formExportPath = (
  orgId: string,
  projectId: string,
  formId: string,
  personal = false,
) => `${project(orgId, projectId)}/forms/${formId}/export.xlsx${personal ? "?personal=true" : ""}`;

// --- Tableau de bord de l'organisation ------------------------------------------------

export const BENEFICIARIES = ["women", "men", "girls", "boys", "with_disability"] as const;
export type Beneficiary = (typeof BENEFICIARIES)[number];

export interface DashboardFilters {
  year?: string;
  month?: string;
  zone?: string;
  location?: string;
  project_id?: string;
  beneficiary?: Beneficiary;
}

export interface DashboardBreakdown {
  key: string;
  label: string;
  executions: number;
  people: number;
  /** Effectif de 1 à 4 caché dans une vue restreinte (people vaut alors 0). */
  masked: boolean;
}

export interface OrgDashboard {
  options: {
    years: number[];
    zones: string[];
    locations: string[];
    projects: { id: string; code: string; title: string }[];
  };
  projects: number;
  active_projects: number;
  executions: number;
  completed_executions: number;
  people: Record<Beneficiary | "total", number> & { masked: (Beneficiary | "total")[] };
  spending: { currency: string; amount: string }[];
  by_month: DashboardBreakdown[];
  by_location: DashboardBreakdown[];
  by_zone: DashboardBreakdown[];
  by_project: DashboardBreakdown[];
  /** Codes distincts des listes de présence ; null sans liste. */
  unique_people: number | null;
  unique_masked: boolean;
  listed_participations: number;
  indicators: ProjectIndicatorStatus[];
  late_indicators: LateIndicator[];
  common_indicators: CommonIndicator[];
  points: MapPoint[];
}

export interface ProjectIndicatorStatus {
  project_id: string;
  code: string;
  title: string;
  on_track: number;
  watch: number;
  late: number;
  no_data: number;
  not_due: number;
}

export interface LateIndicator {
  project_id: string;
  project_code: string;
  indicator_id: string;
  code: string;
  name: string;
  unit: string;
  achieved: string | null;
  expected: string | null;
  target: string | null;
  status: string;
}

export interface CommonIndicator {
  common_code: string;
  name: string;
  unit: string;
  projects: string[];
  target: string | null;
  achieved: string | null;
  achievement_rate: number | null;
  additive: boolean;
  /** sum : somme convertie ; pooled : pourcentage recalculé ; none : sans total. */
  mode: "sum" | "pooled" | "none";
  converted: boolean;
  members: CommonMember[];
  breakdown: { dimension: string; category: string; value: string }[];
}

/** Part d'un projet dans un indicateur commun, dans l'unité commune. */
export interface CommonMember {
  project_id: string;
  project_code: string;
  indicator_id: string;
  unit: string;
  target: string | null;
  achieved: string | null;
  achievement_rate: number | null;
  status: string;
}

/** Lieu arrondi à environ 1 km : nombre d'exécutions ou de réponses. */
export interface MapPoint {
  latitude: number;
  longitude: number;
  kind: "execution" | "response";
  count: number;
  label: string;
}

export interface DashboardSummary {
  highlights: string[];
  concerns: string[];
}

function dashboardQuery(filters: DashboardFilters): string {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(filters)) if (value) params.set(key, value);
  return params.size ? `?${params}` : "";
}

export type TranslatableDocument = "tor" | "report" | "periodic";

export const translationsApi = {
  start: (
    orgId: string,
    projectId: string,
    document: TranslatableDocument,
    documentId: string,
    target: "fr" | "en",
  ) =>
    request<Job>(
      `${project(orgId, projectId)}/translations`,
      json("POST", { document, document_id: documentId, target }),
    ),
  exportPath: (orgId: string, projectId: string, jobId: string, format: "docx" | "pdf") =>
    `${project(orgId, projectId)}/translations/${jobId}/export.${format}`,
};

export const dashboardApi = {
  org: (orgId: string, filters: DashboardFilters) =>
    request<OrgDashboard>(`/orgs/${orgId}/dashboard${dashboardQuery(filters)}`),
  /** Quelques phrases tirées des chiffres affichés (IA, modèle léger). */
  exportPath: (orgId: string, filters: DashboardFilters) =>
    `/orgs/${orgId}/dashboard.xlsx${dashboardQuery(filters)}`,
  /** Tableau 5W des clusters (année et projet du filtre). */
  fiveWPath: (orgId: string, filters: DashboardFilters) =>
    `/orgs/${orgId}/exports/5w.xlsx?${new URLSearchParams(
      Object.entries({ year: filters.year, project_id: filters.project_id }).filter(
        ([, v]) => v,
      ) as [string, string][],
    )}`,
  /** Activités au format IATI 2.03, sous l'identifiant IATI de l'organisation. */
  iatiPath: (orgId: string, orgRef: string, projectId?: string) =>
    `/orgs/${orgId}/exports/iati.xml?${new URLSearchParams({
      org_ref: orgRef,
      ...(projectId ? { project_id: projectId } : {}),
    })}`,
  summary: (orgId: string, filters: DashboardFilters) =>
    request<DashboardSummary>(`/orgs/${orgId}/dashboard/summary${dashboardQuery(filters)}`, {
      method: "POST",
    }),
};

export type DayItemKind =
  | "activity_start"
  | "activity_finish"
  | "activity_overdue"
  | "assign_responsible"
  | "indicator_value"
  | "feedback_answer"
  | "review_tor"
  | "review_report"
  | "review_periodic"
  | "periodic_report"
  | "activity_documents";

/** Proposition de « Ma journée ». */
export interface DayItem {
  key: string;
  kind: DayItemKind;
  urgency: "overdue" | "today" | "soon";
  project_id: string;
  project_code: string;
  project_title: string;
  tab: string;
  label: string;
  due: string | null;
  entity_id: string | null;
  /** activity_documents : documents qui manquent (vide : rapport transmis, à valider). */
  missing: DocumentKey[];
  activity_id: string | null;
  can_snooze: boolean;
}

export interface MyDay {
  today: string;
  items: DayItem[];
  snoozed: number;
}

/** Engagements tenus par un membre sur la période : ni note ni classement. */
export interface MemberCommitments {
  user_id: string;
  full_name: string;
  role: Role;
  activities: {
    on_time: number;
    late: number;
    overdue: number;
    ongoing: number;
    average_delay_days: number;
  };
  indicators: { due: number; entered: number };
  feedback: { on_time: number; late: number; overdue: number };
  produced: { executions: number; tors: number; reports: number };
}

export interface Commitments {
  enabled: boolean;
  period_start: string;
  period_end: string;
  members: MemberCommitments[];
}

export const myDayApi = {
  commitments: (orgId: string, days = 90) =>
    request<Commitments>(`/orgs/${orgId}/commitments?days=${days}`),
  get: (orgId: string) => request<MyDay>(`/orgs/${orgId}/my-day`),
  snooze: (orgId: string, key: string) =>
    request<void>(`/orgs/${orgId}/my-day/snooze`, json("POST", { key })),
  /** Projets de l'équipe et leurs activités non terminées, pour se donner une tâche. */
  activities: (orgId: string) => request<ProjectActivities[]>(`/orgs/${orgId}/my-day/activities`),
  /** Tâches confiées à la personne et pas encore terminées. */
  tasks: (orgId: string) => request<MyTask[]>(`/orgs/${orgId}/my-day/tasks`),
  addTask: (orgId: string, body: MyTaskInput) =>
    request<MyTask>(`/orgs/${orgId}/my-day/tasks`, json("POST", body)),
};

export interface ActivityChoice {
  id: string;
  code: string;
  title: string;
  level: string;
  planned_start: string | null;
  planned_end: string | null;
  status: string;
  /** La personne connectée est responsable de l'activité. */
  mine: boolean;
}

export interface ProjectActivities {
  id: string;
  code: string;
  title: string;
  activities: ActivityChoice[];
}

/** Tâche de « Ma journée » : une tâche de projet, avec le projet. */
export interface MyTask extends ProjectTask {
  project_id: string;
  project_code: string;
  project_title: string;
}

export interface MyTaskInput {
  project_id: string;
  activity_id: string;
  title: string;
  due_on?: string | null;
}

/** Timesheet mensuel : tâches et activités terminées dans le mois et temps passé. */
export interface TimesheetEntry {
  kind: "task" | "activity";
  project_id: string;
  project_code: string;
  project_title: string;
  title: string;
  activity_label: string | null;
  started_on: string | null;
  closed_on: string | null;
  due_on: string | null;
  /** Jours ouvrés entre le moment où la tâche a été confiée (ou démarrée) et sa clôture. */
  working_days: number | null;
  /** Heures déclarées par la personne ; null si non déclarées. */
  hours: number | null;
  result: string;
}

export interface Timesheet {
  user_id: string;
  full_name: string;
  role: Role;
  job_title: string;
  hours_declared: number;
  missing_hours: number;
  working_days: number;
  closed: TimesheetEntry[];
  still_open: TimesheetEntry[];
}

export interface Timesheets {
  month: string;
  period_start: string;
  period_end: string;
  month_working_days: number;
  people: { user_id: string; full_name: string }[];
  sheets: Timesheet[];
}

export interface TimesheetFilter {
  month: string;
  userId?: string;
  projectId?: string;
}

const timesheetQuery = (f: TimesheetFilter) => {
  const params = new URLSearchParams({ month: f.month });
  if (f.userId) params.set("user_id", f.userId);
  if (f.projectId) params.set("project_id", f.projectId);
  return params;
};

/** Logo du bailleur ou d'un partenaire technique et financier, en tête du timesheet PDF. */
export interface ProjectLogo {
  id: string;
  name: string;
  kind: "donor" | "partner";
  position: number;
}

export const projectLogosApi = {
  list: (orgId: string, projectId: string) =>
    request<ProjectLogo[]>(`${project(orgId, projectId)}/logos`),
  imagePath: (orgId: string, projectId: string, logoId: string) =>
    `${project(orgId, projectId)}/logos/${logoId}`,
  add: (orgId: string, projectId: string, name: string, kind: string, file: File) => {
    const body = new FormData();
    body.append("name", name);
    body.append("kind", kind);
    body.append("file", file);
    return request<ProjectLogo>(`${project(orgId, projectId)}/logos`, { method: "POST", body });
  },
  remove: (orgId: string, projectId: string, logoId: string) =>
    request<void>(`${project(orgId, projectId)}/logos/${logoId}`, { method: "DELETE" }),
};

export const timesheetApi = {
  get: (orgId: string, filter: TimesheetFilter) =>
    request<Timesheets>(`/orgs/${orgId}/timesheets?${timesheetQuery(filter)}`),
  exportPath: (orgId: string, filter: TimesheetFilter, format: "xlsx" | "pdf") => {
    const params = timesheetQuery(filter);
    params.set("format", format);
    return `/orgs/${orgId}/timesheets/export?${params}`;
  },
};

/** Profil de l'organisation, visible de tous ses membres ; modifié par l'administrateur. */
export interface OrgProfile {
  id: string;
  name: string;
  acronym: string;
  description: string;
  country: string;
  city: string;
  address: string;
  phone: string;
  email: string;
  website: string;
  created_at: string;
  logo_version: string | null;
  members: number;
  projects_active: number;
  projects_total: number;
  zones: string[];
}

export type OrgProfileInput = Partial<
  Pick<
    OrgProfile,
    | "name"
    | "acronym"
    | "description"
    | "country"
    | "city"
    | "address"
    | "phone"
    | "email"
    | "website"
  >
>;

/** Profil professionnel d'un membre : l'e-mail n'est donné qu'à la personne et à l'administrateur. */
export interface PersonProfile {
  user_id: string;
  full_name: string;
  email: string | null;
  role: Role;
  job_title: string;
  duty_station: string;
  skills: string[];
  member_since: string;
  can_edit: boolean;
  /** Fonction et lieu d'affectation : administrateur seulement. */
  can_edit_position: boolean;
  projects: { id: string; code: string; title: string; status: ProjectStatus }[];
  activities: {
    id: string;
    project_id: string;
    project_code: string;
    code: string;
    title: string;
    planned_start: string | null;
    planned_end: string | null;
    status: TaskStatus;
  }[];
  activities_done: number;
}

export type PersonProfileInput = Partial<
  Pick<PersonProfile, "job_title" | "duty_station" | "skills">
>;

export type SmtpSecurity = "auto" | "starttls" | "ssl" | "none";

/** Messagerie de l'organisation ; le mot de passe SMTP n'est jamais renvoyé. */
export interface MailSettings {
  sender_name: string;
  reply_to: string;
  smtp_enabled: boolean;
  smtp_host: string;
  smtp_port: number;
  smtp_security: SmtpSecurity;
  smtp_user: string;
  smtp_from: string;
  smtp_password_set: boolean;
  own_smtp_available: boolean;
  platform_smtp: boolean;
  route: "organization" | "platform" | "none";
  updated_at: string | null;
  /** « oauth » : envoi par le compte Microsoft 365 ou Google Workspace connecté. */
  smtp_auth: "password" | "oauth";
  oauth_provider: string;
  oauth_email: string;
  oauth_connected_at: string | null;
  /** Fournisseurs configurés sur ce serveur (« google », « microsoft »). */
  oauth_providers: string[];
}

export type MailSettingsInput = Partial<
  Omit<
    MailSettings,
    | "smtp_password_set"
    | "own_smtp_available"
    | "platform_smtp"
    | "route"
    | "updated_at"
    | "oauth_provider"
    | "oauth_email"
    | "oauth_connected_at"
    | "oauth_providers"
  >
> & { smtp_password?: string };

export interface MailTest {
  ok: boolean;
  to: string;
  route: MailSettings["route"];
  detail: string;
}

/** Réglages de l'espace : langue par défaut et délais des rappels (en jours). */
export interface OrgSettings {
  default_language: "fr" | "en";
  reminder_upcoming_days: number;
  reminder_escalation_days: number;
  auto_assign_days: number;
  /** Agent de terrain, lecteur et finance limités aux projets de leur équipe. */
  project_scoping: boolean;
  /** Rapports périodiques : revue technique MEAL obligatoire avant l'approbation. */
  report_review_required: boolean;
}

export interface ImportRow {
  line: number;
  email: string;
  full_name: string;
  role: string;
  job_title: string;
  status: "ok" | "added" | "error";
  detail: string;
  invite_emailed: boolean;
}

export interface ImportResult {
  dry_run: boolean;
  rows: ImportRow[];
  added: number;
  errors: number;
}

export const orgSettingsApi = {
  get: (orgId: string) => request<OrgSettings>(`/orgs/${orgId}/settings`),
  update: (orgId: string, body: Partial<OrgSettings>) =>
    request<OrgSettings>(`/orgs/${orgId}/settings`, json("PATCH", body)),
  logoPath: (orgId: string, version: string) => `/orgs/${orgId}/logo?v=${version}`,
  uploadLogo: (orgId: string, file: File) => {
    const body = new FormData();
    body.append("file", file);
    return request<void>(`/orgs/${orgId}/logo`, { method: "PUT", body });
  },
  deleteLogo: (orgId: string) => request<void>(`/orgs/${orgId}/logo`, { method: "DELETE" }),
  importMembers: (orgId: string, file: File, dryRun: boolean) => {
    const body = new FormData();
    body.append("file", file);
    return request<ImportResult>(`/orgs/${orgId}/members/import?dry_run=${dryRun}`, {
      method: "POST",
      body,
    });
  },
};

export const mailApi = {
  get: (orgId: string) => request<MailSettings>(`/orgs/${orgId}/mail-settings`),
  update: (orgId: string, body: MailSettingsInput) =>
    request<MailSettings>(`/orgs/${orgId}/mail-settings`, json("PATCH", body)),
  test: (orgId: string) =>
    request<MailTest>(`/orgs/${orgId}/mail-settings/test`, { method: "POST" }),
  /** Adresse de la page Microsoft ou Google où connecter le compte d'envoi. */
  oauthStart: (orgId: string, provider: string, loginHint = "") =>
    request<{ url: string }>(
      `/orgs/${orgId}/mail-settings/oauth/${provider}/start?login_hint=${encodeURIComponent(loginHint)}`,
      { method: "POST" },
    ),
  oauthDisconnect: (orgId: string) =>
    request<MailSettings>(`/orgs/${orgId}/mail-settings/oauth`, { method: "DELETE" }),
};

export const profilesApi = {
  organization: (orgId: string) => request<OrgProfile>(`/orgs/${orgId}/profile`),
  updateOrganization: (orgId: string, body: OrgProfileInput) =>
    request<OrgProfile>(`/orgs/${orgId}/profile`, json("PATCH", body)),
  person: (orgId: string, userId: string) =>
    request<PersonProfile>(`/orgs/${orgId}/people/${userId}`),
  updatePerson: (orgId: string, userId: string, body: PersonProfileInput) =>
    request<PersonProfile>(`/orgs/${orgId}/people/${userId}`, json("PATCH", body)),
};

export const notificationsApi = {
  list: (orgId: string, unread = false, offset = 0) =>
    request<NotificationPage>(
      `/orgs/${orgId}/notifications?limit=30&offset=${offset}${unread ? "&unread=true" : ""}`,
    ),
  count: (orgId: string) => request<{ unread: number }>(`/orgs/${orgId}/notifications/count`),
  read: (orgId: string, id: string) =>
    request<void>(`/orgs/${orgId}/notifications/${id}/read`, { method: "POST" }),
  readAll: (orgId: string) =>
    request<void>(`/orgs/${orgId}/notifications/read-all`, { method: "POST" }),
  run: (orgId: string) =>
    request<{ created: number }>(`/orgs/${orgId}/notifications/run`, { method: "POST" }),
};

// --- Discussion de groupe de l'organisation ---------------------------------------------------

export type ChatMessage = components["schemas"]["ChatMessageOut"];
export type ChatPage = components["schemas"]["ChatPage"];

export const REPORT_REASONS = ["abuse", "personal_data", "spam", "other"] as const;
export type ReportReason = (typeof REPORT_REASONS)[number];

/** Message signalé, à examiner par un administrateur. */
export interface ChatReport {
  message: ChatMessage;
  reasons: ReportReason[];
  reported_at: string;
}

export const chatApi = {
  /** Les derniers messages, ou ceux qui précèdent `before`. */
  messages: (orgId: string, before: string | null) =>
    request<ChatPage>(`/orgs/${orgId}/chat/messages${before ? `?before=${before}` : ""}`),
  people: (orgId: string) => request<ProjectPerson[]>(`/orgs/${orgId}/chat/people`),
  unread: (orgId: string) => request<{ unread: number }>(`/orgs/${orgId}/chat/unread`),
  post: (orgId: string, body: string, mentionIds: string[]) =>
    request<ChatMessage>(
      `/orgs/${orgId}/chat/messages`,
      json("POST", { body, mention_ids: mentionIds }),
    ),
  read: (orgId: string, messageId: string) =>
    request<void>(`/orgs/${orgId}/chat/read`, json("POST", { message_id: messageId })),
  remove: (orgId: string, messageId: string) =>
    request<void>(`/orgs/${orgId}/chat/messages/${messageId}`, { method: "DELETE" }),
  report: (orgId: string, messageId: string, reason: ReportReason) =>
    request<void>(`/orgs/${orgId}/chat/messages/${messageId}/report`, json("POST", { reason })),
  reports: (orgId: string) => request<ChatReport[]>(`/orgs/${orgId}/chat/reports`),
  dismissReports: (orgId: string, messageId: string) =>
    request<void>(`/orgs/${orgId}/chat/messages/${messageId}/reports/dismiss`, { method: "POST" }),
  blocks: (orgId: string) =>
    request<{ user_id: string; full_name: string }[]>(`/orgs/${orgId}/chat/blocks`),
  block: (orgId: string, userId: string) =>
    request<void>(`/orgs/${orgId}/chat/blocks/${userId}`, { method: "PUT" }),
  unblock: (orgId: string, userId: string) =>
    request<void>(`/orgs/${orgId}/chat/blocks/${userId}`, { method: "DELETE" }),
};

// --- Tâches du projet et commentaires --------------------------------------------------------

/** Personne que l'on peut citer avec « @ » dans un projet. */
export interface ProjectPerson {
  user_id: string;
  full_name: string;
  role: Role;
}

export interface TaskFile {
  id: string;
  filename: string;
  content_type: string;
  size_bytes: number;
  is_photo: boolean;
  consent_given: boolean;
}

export interface ProjectTask {
  id: string;
  project_id?: string;
  title: string;
  assignee_id: string | null;
  assignee_name: string | null;
  created_by_id: string | null;
  created_by_name: string | null;
  due_on: string | null;
  activity_id: string | null;
  activity_label: string | null;
  done_at: string | null;
  done_by_name: string | null;
  /** Résultat atteint, décrit en terminant la tâche. */
  result: string;
  /** Tâche confiée le (début du décompte) et heures déclarées à la clôture (timesheet). */
  assigned_at?: string | null;
  hours_spent?: number | null;
  files: TaskFile[];
  created_at: string;
  comments: number;
  can_edit: boolean;
  can_delete: boolean;
}

export interface ProjectTaskInput {
  title: string;
  assignee_id?: string | null;
  due_on?: string | null;
  activity_id?: string | null;
}

/** Cible d'un fil de commentaires : une activité du chronogramme ou une tâche. */
export type CommentTarget = { activity_id: string } | { task_id: string };

export interface TaskComment {
  id: string;
  author_id: string | null;
  author_name: string | null;
  body: string;
  created_at: string;
  can_delete: boolean;
  notified: number;
}

const targetQuery = (target: CommentTarget) =>
  "activity_id" in target ? `activity_id=${target.activity_id}` : `task_id=${target.task_id}`;

export const tasksApi = {
  people: (orgId: string, projectId: string) =>
    request<ProjectPerson[]>(`${project(orgId, projectId)}/people`),
  list: (orgId: string, projectId: string) =>
    request<ProjectTask[]>(`${project(orgId, projectId)}/tasks`),
  create: (orgId: string, projectId: string, body: ProjectTaskInput) =>
    request<ProjectTask>(`${project(orgId, projectId)}/tasks`, json("POST", body)),
  update: (
    orgId: string,
    projectId: string,
    taskId: string,
    body: Partial<ProjectTaskInput> & {
      done?: boolean;
      result?: string;
      hours_spent?: number | null;
    },
  ) => request<ProjectTask>(`${project(orgId, projectId)}/tasks/${taskId}`, json("PATCH", body)),
  remove: (orgId: string, projectId: string, taskId: string) =>
    request<void>(`${project(orgId, projectId)}/tasks/${taskId}`, { method: "DELETE" }),
  /** Terminer : résultat atteint (obligatoire) et pièces justificatives (facultatives). */
  complete: (
    orgId: string,
    projectId: string,
    taskId: string,
    result: string,
    files: File[],
    consentGiven: boolean,
    hoursSpent?: number | null,
    clientUuid?: string,
  ) => {
    const body = new FormData();
    body.append("result", result);
    if (clientUuid) body.append("client_uuid", clientUuid);
    body.append("consent_given", String(consentGiven));
    if (hoursSpent) body.append("hours_spent", String(hoursSpent));
    for (const file of files) body.append("files", file);
    return request<ProjectTask>(`${project(orgId, projectId)}/tasks/${taskId}/complete`, {
      method: "POST",
      body,
    });
  },
  filePath: (orgId: string, projectId: string, taskId: string, fileId: string) =>
    `${project(orgId, projectId)}/tasks/${taskId}/files/${fileId}`,
  removeFile: (orgId: string, projectId: string, taskId: string, fileId: string) =>
    request<void>(`${project(orgId, projectId)}/tasks/${taskId}/files/${fileId}`, {
      method: "DELETE",
    }),
  comments: (orgId: string, projectId: string, target: CommentTarget) =>
    request<TaskComment[]>(`${project(orgId, projectId)}/comments?${targetQuery(target)}`),
  comment: (
    orgId: string,
    projectId: string,
    target: CommentTarget,
    body: string,
    mentionIds: string[],
    clientUuid?: string,
  ) =>
    request<TaskComment>(
      `${project(orgId, projectId)}/comments`,
      json("POST", { ...target, body, mention_ids: mentionIds, client_uuid: clientUuid }),
    ),
  removeComment: (orgId: string, projectId: string, commentId: string) =>
    request<void>(`${project(orgId, projectId)}/comments/${commentId}`, { method: "DELETE" }),
};

// --- Bibliothèque d'indicateurs (standards et organisation) ------------------------------------

export type LibraryIndicator = components["schemas"]["LibraryIndicator"];
export type LibraryOut = components["schemas"]["LibraryOut"];
export type OrgIndicatorInput = components["schemas"]["OrgIndicatorIn"];

export const indicatorLibraryApi = {
  list: (orgId: string, params: { q?: string; sector?: string; lang?: string }) => {
    const search = new URLSearchParams(
      Object.entries(params).filter(([, v]) => v) as [string, string][],
    );
    return request<LibraryOut>(`/orgs/${orgId}/indicator-library?${search}`);
  },
  add: (orgId: string, body: OrgIndicatorInput) =>
    request<LibraryIndicator>(`/orgs/${orgId}/indicator-library`, json("POST", body)),
  remove: (orgId: string, id: string) =>
    request<void>(`/orgs/${orgId}/indicator-library/${id}`, { method: "DELETE" }),
};

// --- Accès API en lecture (Power BI, Excel) ----------------------------------------------------

export type ApiToken = components["schemas"]["ApiTokenOut"];
export type ApiTokenCreated = components["schemas"]["ApiTokenCreated"];
export type ApiTokenInput = components["schemas"]["ApiTokenCreate"];

export const apiTokensApi = {
  list: (orgId: string) => request<ApiToken[]>(`/orgs/${orgId}/api-tokens`),
  create: (orgId: string, body: ApiTokenInput) =>
    request<ApiTokenCreated>(`/orgs/${orgId}/api-tokens`, json("POST", body)),
  revoke: (orgId: string, tokenId: string) =>
    request<void>(`/orgs/${orgId}/api-tokens/${tokenId}`, { method: "DELETE" }),
};

// --- Connexion unique par l'annuaire de l'organisation (OpenID Connect) -----------------------

export type OrgSso = components["schemas"]["OrgSsoOut"];
export type OrgSsoInput = components["schemas"]["OrgSsoIn"];
export type SsoTest = components["schemas"]["SsoTestOut"];

export const orgSsoApi = {
  get: (orgId: string) => request<OrgSso>(`/orgs/${orgId}/sso`),
  save: (orgId: string, body: OrgSsoInput) =>
    request<OrgSso>(`/orgs/${orgId}/sso`, json("PUT", body)),
  verify: (orgId: string) => request<OrgSso>(`/orgs/${orgId}/sso/verify`, { method: "POST" }),
  test: (orgId: string) => request<SsoTest>(`/orgs/${orgId}/sso/test`, { method: "POST" }),
  remove: (orgId: string) => request<void>(`/orgs/${orgId}/sso`, { method: "DELETE" }),
};

// --- Liens de consultation pour bailleurs et partenaires ---------------------------------------

export type ShareLink = components["schemas"]["ShareLinkOut"];
export type ShareLinkCreated = components["schemas"]["ShareLinkCreated"];
export type ShareLinkInput = components["schemas"]["ShareLinkCreate"];
export type SharedView = components["schemas"]["SharedView"];

export const shareLinksApi = {
  list: (orgId: string, projectId: string) =>
    request<ShareLink[]>(`${project(orgId, projectId)}/share-links`),
  create: (orgId: string, projectId: string, body: ShareLinkInput) =>
    request<ShareLinkCreated>(`${project(orgId, projectId)}/share-links`, json("POST", body)),
  revoke: (orgId: string, projectId: string, linkId: string) =>
    request<void>(`${project(orgId, projectId)}/share-links/${linkId}`, { method: "DELETE" }),
};

/** Consultation sans compte, par le jeton du lien. */
export const sharedApi = {
  view: (token: string, step: IttStep) =>
    request<SharedView>(`/public/share/${encodeURIComponent(token)}?step=${step}`),
  ittPath: (token: string, step: IttStep) =>
    `/public/share/${encodeURIComponent(token)}/itt.xlsx?step=${step}`,
  reportPath: (token: string, reportId: string) =>
    `/public/share/${encodeURIComponent(token)}/reports/${reportId}.pdf`,
};

// --- Enregistrements audio des activités (transcrits sur le serveur, analysés par Trasséo) ------

export type ActivityRecording = components["schemas"]["RecordingOut"];
export type RecordingAnalysis = components["schemas"]["RecordingAnalysis"];
export type RecordingUpdate = components["schemas"]["RecordingUpdate"];

export interface RecordingInput {
  file: Blob;
  filename: string;
  title: string;
  recorded_on: string;
  language: string;
  consent_given: boolean;
  analyze_after: boolean;
  /** Durée mesurée pendant l'enregistrement dans la fiche (le fichier ne la porte pas toujours). */
  duration_seconds?: number;
  /** Donné à la mise en file : un renvoi après une coupure ne crée pas de doublon. */
  client_uuid: string;
}

export const recordingsApi = {
  list: (orgId: string, projectId: string, activityId: string) =>
    request<ActivityRecording[]>(
      `${project(orgId, projectId)}/activities/${activityId}/recordings`,
    ),
  add: async (orgId: string, projectId: string, activityId: string, input: RecordingInput) => {
    const body = new FormData();
    if (input.file.size > CHUNKED_FROM) {
      // Par morceaux : après une coupure, l'envoi reprend où il s'était arrêté.
      await sendInChunks(project(orgId, projectId), input.client_uuid, input.file);
      body.append("upload_id", input.client_uuid);
      body.append("upload_filename", input.filename);
      body.append("upload_content_type", input.file.type);
    } else body.append("file", input.file, input.filename);
    body.append("client_uuid", input.client_uuid);
    body.append("title", input.title);
    body.append("recorded_on", input.recorded_on);
    body.append("language", input.language);
    body.append("consent_given", String(input.consent_given));
    body.append("analyze_after", String(input.analyze_after));
    if (input.duration_seconds !== undefined)
      body.append("duration_seconds", String(Math.round(input.duration_seconds)));
    return request<ActivityRecording>(
      `${project(orgId, projectId)}/activities/${activityId}/recordings`,
      { method: "POST", body },
    );
  },
  filePath: (orgId: string, projectId: string, recordingId: string) =>
    `${project(orgId, projectId)}/recordings/${recordingId}/file`,
  update: (orgId: string, projectId: string, recordingId: string, body: RecordingUpdate) =>
    request<ActivityRecording>(
      `${project(orgId, projectId)}/recordings/${recordingId}`,
      json("PATCH", body),
    ),
  /** Compte rendu relu et validé ; `deleteAudio` efface l'audio pour de bon. */
  validate: (orgId: string, projectId: string, recordingId: string, deleteAudio: boolean) =>
    request<ActivityRecording>(
      `${project(orgId, projectId)}/recordings/${recordingId}/validate`,
      json("POST", { delete_audio: deleteAudio }),
    ),
  transcribe: (orgId: string, projectId: string, recordingId: string) =>
    request<Job>(`${project(orgId, projectId)}/recordings/${recordingId}/transcribe`, {
      method: "POST",
    }),
  analyze: (orgId: string, projectId: string, recordingId: string) =>
    request<Job>(`${project(orgId, projectId)}/recordings/${recordingId}/analyze`, {
      method: "POST",
    }),
  remove: (orgId: string, projectId: string, recordingId: string) =>
    request<void>(`${project(orgId, projectId)}/recordings/${recordingId}`, { method: "DELETE" }),
};
