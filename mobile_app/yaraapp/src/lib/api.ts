/**
 * Client for the Mine Yara API (backend/routes/router.py). The types mirror
 * backend/models/models.py; money arrives as strings because the backend uses Decimal.
 */

import Constants from 'expo-constants';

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

export type AccountUpdate = Partial<Pick<AccountCreate, 'full_name' | 'password' | 'location'>>;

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
// Creating an analysis or a plan waits for the AI agent inside the request.
const AGENT_TIMEOUT_MS = 120_000;

const MESSAGES_BY_STATUS: Record<number, string> = {
  404: 'No encontramos lo que buscabas. Puede que ya no exista.',
  422: 'Revisa los datos: hay algún campo con un valor que no es válido.',
  502: 'Yara no pudo responder en este momento. Inténtalo de nuevo en unos minutos.',
};

type RequestOptions = {
  method?: 'GET' | 'POST' | 'PATCH' | 'DELETE';
  body?: unknown;
  auth?: boolean;
  timeoutMs?: number;
  /** Overrides the default message for specific HTTP statuses. */
  messages?: Record<number, string>;
};

async function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const { method = 'GET', body, auth = true, timeoutMs = DEFAULT_TIMEOUT_MS, messages } = options;

  const headers: Record<string, string> = { Accept: 'application/json' };
  if (body !== undefined) {
    headers['Content-Type'] = 'application/json';
  }
  if (auth && authToken) {
    headers.Authorization = `Bearer ${authToken}`;
  }

  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  let response: Response;
  try {
    response = await fetch(`${API_URL}${path}`, {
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
      },
    }),

  getAccount: () => request<Account>('/api/account'),
  updateAccount: (changes: AccountUpdate) =>
    request<Account>('/api/account', { method: 'PATCH', body: changes }),
  deleteAccount: () => request<void>('/api/account', { method: 'DELETE' }),

  listAnalyses: () => request<Analysis[]>('/api/analyses'),
  getAnalysis: (id: number) => request<Analysis>(`/api/analyses/${id}`),
  createAnalysis: (data: AnalysisCreate) =>
    request<Analysis>('/api/analyses', { method: 'POST', body: data, timeoutMs: AGENT_TIMEOUT_MS }),
  deleteAnalysis: (id: number) => request<void>(`/api/analyses/${id}`, { method: 'DELETE' }),
  listAnalysisPlans: (id: number) => request<Plan[]>(`/api/analyses/${id}/plans`),

  listPlans: () => request<Plan[]>('/api/plans'),
  getPlan: (id: number) => request<Plan>(`/api/plans/${id}`),
  createPlan: (data: PlanCreate) =>
    request<Plan>('/api/plans', {
      method: 'POST',
      body: data,
      timeoutMs: AGENT_TIMEOUT_MS,
      messages: { 409: 'Ese análisis no está completo, así que todavía no admite planes.' },
    }),
  updatePlanStatus: (id: number, status: PlanStatus) =>
    request<Plan>(`/api/plans/${id}/status`, { method: 'PATCH', body: { status } }),
  deletePlan: (id: number) => request<void>(`/api/plans/${id}`, { method: 'DELETE' }),
};
