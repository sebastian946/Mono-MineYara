/** Display helpers and the Spanish labels for the API's enums. */

import type { FillColor } from '@/constants/theme';
import type { AnalysisStatus, Currency, DebtLevel, GoalType, PlanStatus } from '@/lib/api';

const LOCALE = 'es';

/** The currencies the user can choose, in the order they are offered. Mirrors the backend's `Currency`. */
export const CURRENCIES: { code: Currency; name: string; symbol: string }[] = [
  { code: 'COP', name: 'Peso colombiano', symbol: '$' },
  { code: 'USD', name: 'Dólar estadounidense', symbol: '$' },
  { code: 'EUR', name: 'Euro', symbol: '€' },
  { code: 'MXN', name: 'Peso mexicano', symbol: '$' },
  { code: 'ARS', name: 'Peso argentino', symbol: '$' },
  { code: 'CLP', name: 'Peso chileno', symbol: '$' },
  { code: 'PEN', name: 'Sol peruano', symbol: 'S/' },
  { code: 'BRL', name: 'Real brasileño', symbol: 'R$' },
];

export const DEFAULT_CURRENCY: Currency = 'COP';

export function isCurrency(value: string | null): value is Currency {
  return CURRENCIES.some((currency) => currency.code === value);
}

/** "$ 1.200 COP", "€ 1.200". The code follows the amount when several currencies share the symbol. */
export function formatMoney(value: string | number, currency: Currency): string {
  const symbol = CURRENCIES.find((item) => item.code === currency)?.symbol ?? currency;
  const amount = Number(value);
  const safe = Number.isFinite(amount) ? amount : 0;
  const formatted = Math.abs(safe).toLocaleString(LOCALE, { maximumFractionDigits: 2 });
  return `${safe < 0 ? '−' : ''}${symbol} ${formatted}${symbol === '$' ? ` ${currency}` : ''}`;
}

/** "0.3215" -> "32 %". */
export function formatRatio(ratio: string | null): string {
  if (ratio === null) {
    return '—';
  }
  return `${Math.round(Number(ratio) * 100)} %`;
}

/** Accepts an ISO date ("2026-03-01") or datetime; shows "1 mar 2026". */
export function formatDate(iso: string): string {
  const [year, month, day] = iso.slice(0, 10).split('-').map(Number);
  // Built from the parts so a date-only value is not shifted by the time zone.
  return new Date(year, month - 1, day).toLocaleDateString(LOCALE, {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
  });
}

/** Keeps only digits and one decimal separator, as the user types an amount. */
export function sanitizeAmount(text: string): string {
  const cleaned = text.replace(',', '.').replace(/[^0-9.]/g, '');
  const [whole, ...rest] = cleaned.split('.');
  return rest.length > 0 ? `${whole}.${rest.join('').slice(0, 2)}` : whole;
}

/** Adds the slashes while the user types a date as DD/MM/AAAA. */
export function maskDate(text: string): string {
  const digits = text.replace(/\D/g, '').slice(0, 8);
  return [digits.slice(0, 2), digits.slice(2, 4), digits.slice(4)].filter(Boolean).join('/');
}

/** "31/12/2026" -> "2026-12-31", or null when it is not a real date. */
export function parseDate(text: string): string | null {
  const match = /^(\d{2})\/(\d{2})\/(\d{4})$/.exec(text);
  if (!match) {
    return null;
  }
  const [day, month, year] = [Number(match[1]), Number(match[2]), Number(match[3])];
  const date = new Date(year, month - 1, day);
  const isReal =
    date.getFullYear() === year && date.getMonth() === month - 1 && date.getDate() === day;
  return isReal ? `${match[3]}-${match[2]}-${match[1]}` : null;
}

export const DEBT_LEVEL: Record<DebtLevel, { label: string; color: FillColor }> = {
  low: { label: 'Deuda baja', color: 'success' },
  moderate: { label: 'Deuda moderada', color: 'caution' },
  high: { label: 'Deuda alta', color: 'warning' },
  critical: { label: 'Deuda crítica', color: 'danger' },
};

// No color means a neutral, outlined badge.
export const PLAN_STATUS: Record<PlanStatus, { label: string; color?: FillColor }> = {
  pending: { label: 'Pendiente' },
  in_progress: { label: 'En curso', color: 'warning' },
  completed: { label: 'Completado', color: 'success' },
};

export const ANALYSIS_STATUS: Record<AnalysisStatus, { label: string; color?: FillColor }> = {
  pending: { label: 'Pendiente' },
  processing: { label: 'En proceso', color: 'warning' },
  completed: { label: 'Listo', color: 'success' },
  failed: { label: 'Sin diagnóstico', color: 'danger' },
};

export const GOALS: Record<GoalType, { label: string; hint: string }> = {
  debt: { label: 'Salir de deudas', hint: 'Un orden de pago para liberarte más rápido.' },
  purchase: { label: 'Comprar algo', hint: 'Cuánto apartar cada mes para llegar a la compra.' },
  saving: { label: 'Ahorrar', hint: 'Una meta de ahorro con pasos realistas.' },
  income: { label: 'Mejorar ingresos', hint: 'Ideas concretas para ganar más.' },
};

export function scoreColor(score: number): FillColor {
  if (score < 40) return 'danger';
  if (score < 70) return 'warning';
  return 'success';
}

export function scoreLabel(score: number): string {
  if (score < 40) return 'Necesita atención';
  if (score < 70) return 'Estable, con cosas por mejorar';
  return 'Saludable';
}
