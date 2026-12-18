/**
 * Client for the Mine Yara API (backend/routes/router.py). The types mirror
 * backend/models/models.py; money arrives as strings because the backend uses Decimal.
 */

import Constants from 'expo-constants';
import { fetch as expoFetch } from 'expo/fetch';
import { File } from 'expo-file-system';

export type GoalType = 'debt' | 'purchase' | 'income' | 'saving';
export type AnalysisStatus = 'pending' | 'processing' | 'completed' | 'failed';
export type DebtLevel = 'low' | 'moderate' | 'high' | 'critical';
export type PlanStatus = 'pending' | 'in_progress' | 'completed';
/** ISO 4217 codes the API accepts (`Currency` in the backend models). */
export type Currency = 'COP' | 'USD' | 'EUR' | 'MXN' | 'ARS' | 'CLP' | 'PEN' | 'BRL';

export type Account = {
  id: number;
  full_name: string;
  email: string;
  location: string;
};

export type AccountCreate = {
  full_name: string;
  email: string;
  password: string;
  location: string;
};

/** A new `password` needs `current_password`, and signs out every session (log in again). */
export type AccountUpdate = Partial<Pick<AccountCreate, 'full_name' | 'password' | 'location'>> & {
  current_password?: string;
};

export type DebtInfo = {
  name: string;
  amount: string;
  interest_rate: string;
  /** ISO date, YYYY-MM-DD. */
  due_date: string;
};

export type Debt = DebtInfo & { id: number };

export type SavingInfo = {
  name: string;
  amount: string;
};

export type AnalysisCreate = {
  /** Every amount of the analysis, and of the plans built from it, is in this currency. */
  currency: Currency;
  monthly_income: string;
  monthly_expenses: string;
  monthly_debt_payments: string;
  description: string;
  debts: DebtInfo[];
  savings: SavingInfo[];
};

export type Analysis = Omit<AnalysisCreate, 'debts'> & {
  id: number;
  status: AnalysisStatus;
  created_at: string;
  debts: Debt[];
  score: number | null;
  summary: string | null;
  recommendations: string[];
  total_debt: string;
  monthly_balance: string;
  deficit: string;
  debt_to_income_ratio: string | null;
  debt_level: DebtLevel;
};

export type PlanCreate = {
  analysis_id: number;
  goal: GoalType;
  target_debt_id?: number | null;
  purchase?: { name: string; price: string; timeframe_months: number } | null;
  saving_goal?: { name: string; target_amount: string; target_date?: string | null } | null;
};

export type Plan = PlanCreate & {
  id: number;
  /** The currency of the plan's analysis. */
  currency: Currency;
  status: PlanStatus;
  created_at: string;
  name: string;
  description: string;
  recommendations: string[];
  steps: string[];
  started_at: string | null;
  completed_at: string | null;
};

export type StatementItem = { name: string; monthly_amount: string };

/** A bank statement read by Yara: monthly figures to prefill a new analysis. Nothing is stored. */
export type Statement = {
  currency: Currency | null;
  period_start: string | null;
  period_end: string | null;
  monthly_income: string;
  monthly_expenses: string;
  monthly_debt_payments: string;
  expense_categories: StatementItem[];
  debt_payments: StatementItem[];
  findings: string[];
  description: string;
};

/** A file picked on the phone (expo-document-picker asset). */
export type PickedFile = { uri: string; name: string };

/**
 * Where the API lives. `EXPO_PUBLIC_API_URL` wins when set. Otherwise, in development, the
 * phone already knows the computer's address because it loaded the app from it, so the API
 * is assumed to run on that same computer on port 8000.
 */
function resolveBaseUrl(): string {
  const fromEnv = process.env.EXPO_PUBLIC_API_URL;
  if (fromEnv) {
    return fromEnv.replace(/\/+$/, '');
  }
  const devHost = Constants.expoConfig?.hostUri?.split(':')[0];
  return `http://${devHost || 'localhost'}:8000`;
}

export const API_URL = resolveBaseUrl();

export class ApiError extends Error {
  constructor(
    message: string,
    /** HTTP status, or 0 when the server could not be reached at all. */
    readonly status: number,
  ) {
    super(message);
  }
}

/** The message to show the user for any thrown value. */
export function errorMessage(error: unknown): string {
  return error instanceof ApiError ? error.message : 'Algo salió mal. Inténtalo de nuevo.';
}

let authToken: string | null = null;
let onUnauthorized: (() => void) | null = null;

export function setAuthToken(token: string | null) {
  authToken = token;
}

/** Called when the API rejects the stored token, so the session can be closed. */
export function setUnauthorizedHandler(handler: (() => void) | null) {
  onUnauthorized = handler;
}

const DEFAULT_TIMEOUT_MS = 15_000;
// Creating an analysis or a plan, or reading a statement, waits for the AI agent inside the
// request. Keep it above the backend's LLM_TIMEOUT_SECONDS x (LLM_MAX_RETRIES + 1).
const AGENT_TIMEOUT_MS = 180_000;

const MESSAGES_BY_STATUS: Record<number, string> = {
  404: 'No encontramos lo que buscabas. Puede que ya no exista.',
  422: 'Revisa los datos: hay algún campo con un valor que no es válido.',
  429: 'Hiciste muchas solicitudes seguidas. Espera un momento e inténtalo de nuevo.',
  413: 'Lo que enviaste es demasiado grande.',
  502: 'Yara no pudo responder en este momento. Inténtalo de nuevo en unos minutos.',
  503: 'Yara está muy ocupada en este momento. Inténtalo de nuevo en unos minutos.',
};

// Calls that run the agent count toward a daily limit per account, and only one runs at a time.
const AGENT_MESSAGES: Record<number, string> = {
  429: 'Yara ya está atendiendo otra consulta tuya, o llegaste al límite diario. Espera un momento e inténtalo de nuevo.',
};

type RequestOptions = {
  method?: 'GET' | 'POST' | 'PATCH' | 'DELETE';
  /** JSON-serializable data, or FormData for a file upload. */
  body?: unknown;
  auth?: boolean;
  timeoutMs?: number;
  /** Overrides the default message for specific HTTP statuses. */
  messages?: Record<number, string>;
};

async function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const { method = 'GET', body, auth = true, timeoutMs = DEFAULT_TIMEOUT_MS, messages } = options;

  const isUpload = body instanceof FormData;
  const headers: Record<string, string> = { Accept: 'application/json' };
  if (body !== undefined && !isUpload) {
    headers['Content-Type'] = 'application/json';
  }
  if (auth && authToken) {
    headers.Authorization = `Bearer ${authToken}`;
  }

  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  let response: { ok: boolean; status: number; json: () => Promise<unknown> };
  try {
    // Uploads go through expo/fetch, which sends expo-file-system Files as multipart parts
    // (it sets the multipart Content-Type with its boundary itself).
    response = isUpload
      ? await expoFetch(`${API_URL}${path}`, { method, headers, body, signal: controller.signal })
      : await fetch(`${API_URL}${path}`, {
          method,
          headers,
          body: body === undefined ? undefined : JSON.stringify(body),
          signal: controller.signal,
        });
  } catch {
    throw new ApiError(
      controller.signal.aborted
        ? 'El servidor tardó demasiado en responder. Inténtalo de nuevo.'
        : 'No pudimos conectar con el servidor. Revisa tu conexión e inténtalo de nuevo.',
      0,
    );
  } finally {
    clearTimeout(timer);
  }

  if (response.ok) {
    return (response.status === 204 ? undefined : await response.json()) as T;
  }

  if (response.status === 401 && auth) {
    onUnauthorized?.();
    throw new ApiError('Tu sesión terminó. Inicia sesión de nuevo.', 401);
  }
  const message =
    messages?.[response.status] ??
    MESSAGES_BY_STATUS[response.status] ??
    'Algo salió mal en el servidor. Inténtalo de nuevo.';
  throw new ApiError(message, response.status);
}

export const api = {
  register: (data: AccountCreate) =>
    request<Account>('/api/register', {
      method: 'POST',
      body: data,
      auth: false,
      messages: {
        409: 'Ya existe una cuenta con ese correo. Inicia sesión.',
        429: 'Se crearon muchas cuentas desde esta red. Inténtalo más tarde.',
        422: 'Revisa los datos: el correo debe ser válido y la contraseña de al menos 8 caracteres.',
      },
    }),

  login: (email: string, password: string) =>
    request<{ access_token: string }>('/api/login', {
      method: 'POST',
      body: { email, password },
      auth: false,
      messages: {
        401: 'Correo o contraseña incorrectos.',
        422: 'Escribe un correo válido.',
        429: 'Demasiados intentos fallidos. Espera unos minutos e inténtalo de nuevo.',
      },
    }),

  /** Emails a 6-digit code. Same answer whether or not the email has an account. */
  requestPasswordReset: (email: string) =>
    request<{ detail: string }>('/api/password-reset/request', {
      method: 'POST',
      body: { email },
      auth: false,
      messages: {
        422: 'Escribe un correo válido.',
        429: 'Ya pediste varios códigos. Espera un rato antes de pedir otro.',
      },
    }),

  /** Sets the new password with the emailed code and returns a fresh login token. */
  confirmPasswordReset: (email: string, code: string, password: string) =>
    request<{ access_token: string }>('/api/password-reset/confirm', {
      method: 'POST',
      body: { email, code, password },
      auth: false,
      messages: {
        400: 'El código no es correcto o ya venció. Revísalo o pide uno nuevo.',
        422: 'Revisa los datos: el código tiene 6 dígitos y la contraseña al menos 8 caracteres.',
        429: 'Demasiados intentos con códigos incorrectos. Espera unos minutos.',
      },
    }),

  getAccount: () => request<Account>('/api/account'),
  updateAccount: (changes: AccountUpdate) =>
    request<Account>('/api/account', {
      method: 'PATCH',
      body: changes,
      messages: { 403: 'Tu contraseña actual no es correcta.' },
    }),
  deleteAccount: () => request<void>('/api/account', { method: 'DELETE' }),

  listAnalyses: () => request<Analysis[]>('/api/analyses'),
  getAnalysis: (id: number) => request<Analysis>(`/api/analyses/${id}`),
  createAnalysis: (data: AnalysisCreate) =>
    request<Analysis>('/api/analyses', {
      method: 'POST',
      body: data,
      timeoutMs: AGENT_TIMEOUT_MS,
      messages: AGENT_MESSAGES,
    }),
  /** Ask Yara again for an analysis whose status is `failed`. */
  retryAnalysis: (id: number) =>
    request<Analysis>(`/api/analyses/${id}/retry`, {
      method: 'POST',
      timeoutMs: AGENT_TIMEOUT_MS,
      messages: { ...AGENT_MESSAGES, 409: 'Este análisis ya no está fallido; recarga la pantalla.' },
    }),
  deleteAnalysis: (id: number) => request<void>(`/api/analyses/${id}`, { method: 'DELETE' }),
  listAnalysisPlans: (id: number) => request<Plan[]>(`/api/analyses/${id}/plans`),

  listPlans: () => request<Plan[]>('/api/plans'),
  getPlan: (id: number) => request<Plan>(`/api/plans/${id}`),
  createPlan: (data: PlanCreate) =>
    request<Plan>('/api/plans', {
      method: 'POST',
      body: data,
      timeoutMs: AGENT_TIMEOUT_MS,
      messages: {
        ...AGENT_MESSAGES,
        409: 'Ese análisis no está completo, así que todavía no admite planes.',
      },
    }),
  updatePlanStatus: (id: number, status: PlanStatus) =>
    request<Plan>(`/api/plans/${id}/status`, { method: 'PATCH', body: { status } }),
  deletePlan: (id: number) => request<void>(`/api/plans/${id}`, { method: 'DELETE' }),

  /** Upload a bank statement (PDF or CSV) for Yara to read. `currency` is only a hint. */
  readStatement: (file: PickedFile, currency?: Currency) => {
    const form = new FormData();
    form.append('file', new File(file.uri));
    if (currency) {
      form.append('currency', currency);
    }
    return request<Statement>('/api/statements', {
      method: 'POST',
      body: form,
      timeoutMs: AGENT_TIMEOUT_MS,
      messages: {
        ...AGENT_MESSAGES,
        413: 'El archivo es muy grande: un PDF puede pesar hasta 10 MB y un CSV hasta 300 KB.',
        415: 'Sube tu extracto en PDF o en CSV.',
        422: 'El archivo está vacío.',
      },
    });
  },
};
