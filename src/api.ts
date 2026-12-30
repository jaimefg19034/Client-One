export type Config = { baseUrl: string; token: string; tenantId: string };
function clean(value: string): string {
  let parsed: URL;
  try {
    parsed = new URL(value.trim());
  } catch {
    throw new ApiError('Introduce una URL válida para Client One API.', 0);
  }
  const localHosts = new Set(['localhost', '127.0.0.1', '[::1]']);
  const isLocalHttp = parsed.protocol === 'http:' && localHosts.has(parsed.hostname.toLowerCase());
  if (parsed.protocol !== 'https:' && !isLocalHttp) {
    throw new ApiError('La API debe usar HTTPS. HTTP solo se permite en localhost para desarrollo.', 0);
  }
  if (parsed.username || parsed.password || parsed.search || parsed.hash) {
    throw new ApiError('La URL de la API no puede incluir credenciales, parámetros ni fragmentos.', 0);
  }
  return parsed.toString().replace(/\/+$/, '');
}

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) { super(message); this.status = status; }
}

let refreshInFlight: { key: string; promise: Promise<string | null> } | null = null;

function refreshSupabaseSession(base: string, refreshToken: string): Promise<string | null> {
  // Share only refreshes for the same backend and rotating refresh token.
  // A stale request for another account/API must never be reused.
  const key = base + "\n" + refreshToken;
  if (refreshInFlight?.key === key) return refreshInFlight.promise;
  let promise!: Promise<string | null>;
  promise = (async () => {
    const controller = new AbortController();
    const timeout = window.setTimeout(() => controller.abort(), 10000);
    try {
      const response = await fetch(base + '/api/v2/auth/refresh', {
        method: 'POST',
        headers: { Accept: 'application/json', 'Content-Type': 'application/json' },
        body: JSON.stringify({ refresh_token: refreshToken }),
        signal: controller.signal,
      });
      if (!response.ok) {
        if (refreshInFlight?.promise !== promise) return null;
        sessionStorage.removeItem('co_token');
        sessionStorage.removeItem('co_refresh');
        sessionStorage.removeItem('co_expires_at');
        sessionStorage.removeItem('co_tenant');
        window.dispatchEvent(new Event('client-one-session-expired'));
        return null;
      }
      const session = await response.json();
      if (!session?.access_token || !session?.refresh_token) {
        throw new ApiError('La API devolvió una sesión incompleta.', 502);
      }
      // Ignore a late response if a newer account/backend refresh superseded it.
      if (refreshInFlight?.promise !== promise) return null;
      sessionStorage.setItem('co_token', session.access_token);
      sessionStorage.setItem('co_refresh', session.refresh_token);
      if (session.expires_in) sessionStorage.setItem('co_expires_at', String(Date.now() + session.expires_in * 1000));
      window.dispatchEvent(new CustomEvent('client-one-token-refreshed', { detail: { access_token: session.access_token } }));
      return session.access_token as string;
    } finally {
      window.clearTimeout(timeout);
    }
  })().finally(() => {
    if (refreshInFlight?.promise === promise) refreshInFlight = null;
  });
  refreshInFlight = { key, promise };
  return promise;
}

export async function api<T>(config: Config, path: string, init: RequestInit = {}): Promise<T> {
  if (!config.baseUrl.trim()) throw new ApiError('Indica una URL pública de Client One API antes de conectar.', 0);
  const base = clean(config.baseUrl);
  const headers = new Headers(init.headers);
  headers.set('Accept', 'application/json');
  if (init.body) headers.set('Content-Type', 'application/json');
  const controller = new AbortController();
  const timeoutId = window.setTimeout(() => controller.abort(), 20000);
  const externalSignal = init.signal;
  const abortFromCaller = () => controller.abort();
  if (externalSignal?.aborted) controller.abort();
  else externalSignal?.addEventListener('abort', abortFromCaller, { once: true });

  const send = (token: string) => {
    const requestHeaders = new Headers(headers);
    if (token) requestHeaders.set('Authorization', 'Bearer ' + token);
    else requestHeaders.delete('Authorization');
    return fetch(base + path, { ...init, headers: requestHeaders, signal: controller.signal });
  };

  try {
    let response = await send(config.token);
    const refreshToken = sessionStorage.getItem('co_refresh') || '';
    const authEndpoint = path.includes('/auth/login') || path.includes('/auth/refresh') || path.includes('/auth/logout') || path.includes('/auth/recover') || path.includes('/auth/recovery/complete');
    if (response.status === 401 && refreshToken && !authEndpoint) {
      const refreshedToken = await refreshSupabaseSession(base, refreshToken);
      if (refreshedToken) response = await send(refreshedToken);
    }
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
  } catch (cause) {
    if (externalSignal?.aborted) throw cause;
    if (controller.signal.aborted) throw new ApiError('La API ha tardado demasiado en responder. Comprueba la conexión e inténtalo de nuevo.', 408);
    if (cause instanceof ApiError) throw cause;
    throw new ApiError('No se ha podido contactar con la API. Comprueba la URL, la conexión y que el servidor esté activo.', 0);
  } finally {
    window.clearTimeout(timeoutId);
    externalSignal?.removeEventListener('abort', abortFromCaller);
  }
}

export const orgPath = (tenantId: string, suffix: string) =>
  '/api/v2/organizations/' + encodeURIComponent(tenantId) + suffix;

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