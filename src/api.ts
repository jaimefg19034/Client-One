export type Config = { baseUrl: string; token: string; tenantId: string };
const clean = (value: string) => value.replace(/\/+$/, '');

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) { super(message); this.status = status; }
}

export async function api<T>(config: Config, path: string, init: RequestInit = {}): Promise<T> {
  if (!config.baseUrl.trim()) throw new ApiError('Indica la URL pública de Client One API antes de conectar.', 0);
  const headers = new Headers(init.headers);
  headers.set('Accept', 'application/json');
  if (init.body) headers.set('Content-Type', 'application/json');
  if (config.token) headers.set('Authorization', 'Bearer ' + config.token);
  const response = await fetch(clean(config.baseUrl) + path, { ...init, headers });
  if (response.status === 204) return undefined as T;
  const raw = await response.text();
  let payload: any = null;
  try { payload = raw ? JSON.parse(raw) : null; } catch { payload = raw; }
  if (!response.ok) {
    const detail = payload?.detail;
    const message = typeof detail === 'string' ? detail : detail?.message || response.statusText || 'Error de conexión';
    throw new ApiError(message, response.status);
  }
  return payload as T;
}

export const orgPath = (tenantId: string, suffix: string) =>
  '/api/v1/organizations/' + encodeURIComponent(tenantId) + suffix;

export function rows<T>(value: any): T[] {
  if (Array.isArray(value)) return value;
  if (!value || typeof value !== 'object') return [];
  for (const key of ['items', 'results', 'data', 'requests', 'contacts', 'calls', 'appointments', 'services']) {
    if (Array.isArray(value[key])) return value[key];
  }
  return [];
}

export function formatDate(value?: string) {
  if (!value) return '—';
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : new Intl.DateTimeFormat('es-ES', { dateStyle: 'medium', timeStyle: 'short' }).format(date);
}