'use client';

import { FormEvent, useEffect, useMemo, useState } from 'react';
import { ArrowLeft, ArrowRight, Building2, CheckCircle2, KeyRound, LoaderCircle, LockKeyhole, Mail, ShieldCheck } from 'lucide-react';

type Organization = { id: string; name: string; slug: string; role: string };
type Session = { access_token: string; refresh_token: string; expires_in?: number };

function defaultApiUrl() {
  if (typeof window === 'undefined') return process.env.NEXT_PUBLIC_API_URL || '';
  return localStorage.getItem('co_api') || process.env.NEXT_PUBLIC_API_URL ||
    ((window.location.hostname === 'localhost' || window.location.hostname === '127.0.0.1') ? 'http://127.0.0.1:8000' : '');
}

function normalizeApiUrl(value: string) {
  let parsed: URL;
  try { parsed = new URL(value.trim()); } catch { throw new Error('Introduce una URL válida para Client One API.'); }
  const localHttp = parsed.protocol === 'http:' && ['localhost', '127.0.0.1', '[::1]'].includes(parsed.hostname.toLowerCase());
  if (parsed.protocol !== 'https:' && !localHttp) throw new Error('La API debe usar HTTPS. HTTP solo se permite en localhost.');
  if (parsed.username || parsed.password || parsed.search || parsed.hash) throw new Error('La URL no puede incluir credenciales, parámetros ni fragmentos.');
  return parsed.toString().replace(/\/+$/, '');
}

async function requestJson<T>(base: string, path: string, body?: unknown, token?: string, method: 'POST' | 'PUT' = 'POST'): Promise<T> {
  const headers = new Headers({ Accept: 'application/json' });
  if (body !== undefined) headers.set('Content-Type', 'application/json');
  if (token) headers.set('Authorization', 'Bearer ' + token);
  const controller = new AbortController();
  const timeout = window.setTimeout(() => controller.abort(), 12000);
  try {
    const response = await fetch(normalizeApiUrl(base) + path, {
      method: body === undefined ? 'GET' : method,
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
      signal: controller.signal,
    });
    const raw = await response.text();
    let data: any = null;
    try { data = raw ? JSON.parse(raw) : null; } catch { data = null; }
    if (!response.ok) throw new Error(typeof data?.detail === 'string' ? data.detail : data?.message || 'No se ha podido completar la operación.');
    return data as T;
  } catch (error) {
    if (error instanceof Error && error.name === 'AbortError') throw new Error('La API ha tardado demasiado en responder.');
    throw error;
  } finally { window.clearTimeout(timeout); }
}

function dashboardUrl() {
  const prefix = window.location.pathname.startsWith('/Client-One') ? '/Client-One' : '';
  return prefix + '/dashboard/';
}

function slugFromName(value: string) {
  return value.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase()
    .replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '').slice(0, 80);
}

export default function AuthPage() {
  const [mode, setMode] = useState<'login' | 'signup' | 'recover' | 'organization' | 'choose' | 'complete-recovery'>('login');
  const [apiUrl, setApiUrl] = useState('');
  const [apiCheck, setApiCheck] = useState<'idle' | 'checking' | 'ready' | 'error'>('idle');
  const [apiCheckMessage, setApiCheckMessage] = useState('');
  const [publicSignupEnabled, setPublicSignupEnabled] = useState<boolean | null>(null);
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [recoveryToken, setRecoveryToken] = useState('');
  const [company, setCompany] = useState('');
  const [slug, setSlug] = useState('');
  const [sector, setSector] = useState('servicios');
  const [organizations, setOrganizations] = useState<Organization[]>([]);
  const [session, setSession] = useState<Session | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [booting, setBooting] = useState(true);

  useEffect(() => {
    const requestedMode = new URLSearchParams(window.location.search).get('mode');
    if (requestedMode === 'signup') setMode('signup');
    const hash = new URLSearchParams(window.location.hash.replace(/^#/, ''));
    const resetToken = hash.get('access_token') || '';
    if (hash.get('type') === 'recovery' && resetToken) {
      setRecoveryToken(resetToken);
      setMode('complete-recovery');
      sessionStorage.removeItem('co_token');
      sessionStorage.removeItem('co_refresh');
      sessionStorage.removeItem('co_expires_at');
      sessionStorage.removeItem('co_tenant');
      window.history.replaceState(null, '', window.location.pathname + window.location.search);
      setApiUrl(defaultApiUrl());
      setBooting(false);
      return;
    }
    const base = defaultApiUrl();
    setApiUrl(base);
    const storedToken = sessionStorage.getItem('co_token');
    const storedRefresh = sessionStorage.getItem('co_refresh');
    if (!storedToken || !base) { setBooting(false); return; }
    let cancelled = false;
    (async () => {
      let token = storedToken;
      let refresh = storedRefresh || '';
      const expiresAt = Number(sessionStorage.getItem('co_expires_at') || 0);
      // Refresh before the first protected request when expiry is near, or when
      // an older session has no recorded expiry. Supabase rotates refresh tokens.
      if (refresh && (!expiresAt || expiresAt <= Date.now() + 60_000)) {
        const renewed = await requestJson<Session & { expires_in?: number }>(
          base, '/api/v2/auth/refresh', { refresh_token: refresh },
        );
        if (!renewed?.access_token || !renewed?.refresh_token) {
          throw new Error('La sesión ha caducado. Inicia sesión de nuevo.');
        }
        token = renewed.access_token;
        refresh = renewed.refresh_token;
        sessionStorage.setItem('co_token', token);
        sessionStorage.setItem('co_refresh', refresh);
        if (renewed.expires_in) sessionStorage.setItem('co_expires_at', String(Date.now() + renewed.expires_in * 1000));
      }
      const data = await requestJson<any>(base, '/api/v2/me', undefined, token);
      if (cancelled) return;
      const orgs = Array.isArray(data?.organizations) ? data.organizations : [];
      setOrganizations(orgs);
      setSession({ access_token: token, refresh_token: refresh });
      if (orgs.length === 1) chooseOrganization(orgs[0], token, base);
      else setMode(orgs.length ? 'choose' : 'organization');
    })().catch(cause => {
      if (cancelled) return;
      const message = cause instanceof Error ? cause.message : '';
      // Keep credentials during transient network/provider failures. Clear them
      // only when the server explicitly reports an invalid/expired session.
      if (/caducad|incorrect|expired|invalid.*auth|authentication required/i.test(message)) {
        sessionStorage.removeItem('co_token');
        sessionStorage.removeItem('co_refresh');
        sessionStorage.removeItem('co_expires_at');
        sessionStorage.removeItem('co_tenant');
      } else {
        setNotice('No hemos podido verificar tu sesión ahora mismo. Comprueba la conexión e inténtalo de nuevo; no hemos borrado tus credenciales.');
      }
    }).finally(() => { if (!cancelled) setBooting(false); });
    return () => { cancelled = true; };
  }, []);

  const canSubmit = useMemo(() => !busy && apiUrl.trim().length > 0, [busy, apiUrl]);

  async function checkApiConnection() {
    if (apiCheck === 'checking') return;
    setApiCheck('checking');
    setApiCheckMessage('');
    const controller = new AbortController();
    const timeout = window.setTimeout(() => controller.abort(), 9000);
    try {
      const base = normalizeApiUrl(apiUrl);
      const response = await fetch(base + '/health/ready', {
        method: 'GET',
        headers: { Accept: 'application/json' },
        cache: 'no-store',
        signal: controller.signal,
      });
      const payload = await response.json().catch(() => null);
      if (response.ok && payload?.status === 'ready') {
        setPublicSignupEnabled(payload.public_signup_enabled === true);
        setApiCheck('ready');
        setApiCheckMessage(payload?.database_provider === 'supabase'
          ? 'Conexión correcta. La API y Supabase están disponibles.'
          : 'La API responde con almacenamiento local de desarrollo. Supabase todavía no está conectado; no utilices este entorno para datos reales.');
      } else if (response.status === 503) {
        setApiCheck('error');
        setApiCheckMessage('La API responde, pero todavía no está preparada. Revisa la conexión con la base de datos.');
      } else {
        setApiCheck('error');
        setApiCheckMessage('La dirección responde, pero no es una API Client One lista para utilizar.');
      }
    } catch (cause) {
      setApiCheck('error');
      setApiCheckMessage(cause instanceof Error && cause.name === 'AbortError'
        ? 'La comprobación ha agotado el tiempo de espera.'
        : cause instanceof Error && cause.message.includes('URL válida')
          ? cause.message
          : 'No se pudo acceder. Comprueba la URL, que el backend esté activo y que CORS permita este sitio.');
    } finally {
      window.clearTimeout(timeout);
    }
  }

  function chooseOrganization(org: Organization, token = session?.access_token || '', base = apiUrl) {
    if (!token || !org?.id) return;
    localStorage.setItem('co_api', normalizeApiUrl(base));
    sessionStorage.removeItem('co_session_expired');
    sessionStorage.setItem('co_token', token);
    sessionStorage.setItem('co_tenant', org.id);
    window.location.assign(dashboardUrl());
  }

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    if (busy) return;
    setBusy(true); setError(''); setNotice('');
    try {
      const base = normalizeApiUrl(apiUrl);
      localStorage.setItem('co_api', base);
      if (mode === 'signup') {
        const readiness = await requestJson<{ status: string; public_signup_enabled?: boolean }>(base, '/health/ready');
        if (readiness.status !== 'ready' || readiness.public_signup_enabled !== true) {
          setPublicSignupEnabled(false);
          throw new Error('El registro público está temporalmente cerrado. Client One todavía está preparando el acceso para nuevas empresas; inténtalo más adelante.');
        }
        setPublicSignupEnabled(true);
        const result = await requestJson<{ message: string }>(base, '/api/v2/auth/signup', { email, password });
        setNotice(result.message || 'Revisa tu correo para confirmar la cuenta.');
        setMode('login');
      } else if (mode === 'recover') {
        const result = await requestJson<{ message: string }>(base, '/api/v2/auth/recover', { email });
        setNotice(result.message || 'Si la cuenta existe, recibirás instrucciones.');
      } else if (mode === 'complete-recovery') {
        if (!recoveryToken || password.length < 12 || password !== confirmPassword) {
          throw new Error('Comprueba el enlace y asegúrate de que ambas contraseñas coinciden y tienen al menos 12 caracteres.');
        }
        const result = await requestJson<{ message: string }>(
          base, '/api/v2/auth/recovery/complete', { new_password: password }, recoveryToken, 'PUT',
        );
        sessionStorage.removeItem('co_token');
        sessionStorage.removeItem('co_refresh');
        sessionStorage.removeItem('co_expires_at');
        sessionStorage.removeItem('co_tenant');
        setRecoveryToken('');
        setPassword('');
        setConfirmPassword('');
        setMode('login');
        setNotice(result.message || 'Contraseña actualizada. Inicia sesión de nuevo.');
      } else if (mode === 'login') {
        const result = await requestJson<Session>(base, '/api/v2/auth/login', { email, password });
        sessionStorage.setItem('co_token', result.access_token);
        sessionStorage.setItem('co_refresh', result.refresh_token);
        if (result.expires_in) sessionStorage.setItem('co_expires_at', String(Date.now() + result.expires_in * 1000));
        setSession(result);
        const me = await requestJson<any>(base, '/api/v2/me', undefined, result.access_token);
        const orgs = Array.isArray(me?.organizations) ? me.organizations : [];
        setOrganizations(orgs);
        if (orgs.length === 1) chooseOrganization(orgs[0], result.access_token, base);
        else setMode(orgs.length ? 'choose' : 'organization');
      } else if (mode === 'organization') {
        if (!session?.access_token) throw new Error('Tu sesión ha caducado. Inicia sesión de nuevo.');
        const created = await requestJson<{ organization: Organization }>(base, '/api/v2/organizations', {
          name: company, slug: slug || slugFromName(company), sector, timezone: 'Europe/Madrid',
        }, session.access_token);
        chooseOrganization(created.organization, session.access_token, base);
      }
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'No se ha podido completar la operación.');
    } finally { setBusy(false); }
  }

  function switchMode(next: 'login' | 'signup' | 'recover') {
    setMode(next); setError(''); setNotice(''); setPassword('');
  }

  if (booting) return <main className="auth-shell"><div className="auth-loading"><LoaderCircle className="auth-spin" size={22}/> Comprobando tu sesión segura…</div></main>;

  return <main className="auth-shell">
    <div className="auth-backdrop auth-backdrop-one"/><div className="auth-backdrop auth-backdrop-two"/>
    <a className="auth-brand" href="../"><span className="auth-brand-mark"><Building2 size={17}/></span><span>CLIENT ONE<small>INTELLIGENT FRONT DESK</small></span></a>
    <div className="auth-layout">
      <section className="auth-story">
        <span className="auth-eyebrow"><span/> OPERACIONES CONECTADAS</span>
        <h1>Tu empresa.<br/><em>Todo bajo control.</em></h1>
        <p>Un único espacio para llamadas, solicitudes, agenda y el trabajo diario de tu equipo.</p>
        <div className="auth-trust"><span><ShieldCheck size={15}/> Acceso protegido</span><span><LockKeyhole size={15}/> Datos aislados por empresa</span></div>
      </section>
      <section className="auth-card" aria-labelledby="auth-title">
        <div className="auth-card-top"><div className="auth-card-icon">{mode === 'recover' || mode === 'complete-recovery' ? <KeyRound size={19}/> : mode === 'organization' ? <Building2 size={19}/> : <ShieldCheck size={19}/>}</div><span className="auth-card-label">CLIENT ONE / WORKSPACE</span></div>
        {mode === 'choose' ? <>
          <h2 id="auth-title">Elige tu empresa</h2><p className="auth-subtitle">Tu cuenta tiene acceso a varios espacios de trabajo.</p>
          <div className="auth-org-list">{organizations.map(org => <button key={org.id} className="auth-org-option" onClick={() => chooseOrganization(org)}><span><b>{org.name}</b><small>{org.role === 'owner' ? 'Propietario' : org.role}</small></span><ArrowRight size={17}/></button>)}</div>
          <button className="auth-text-button" onClick={() => { sessionStorage.removeItem('co_token'); sessionStorage.removeItem('co_refresh'); sessionStorage.removeItem('co_expires_at'); sessionStorage.removeItem('co_tenant'); setSession(null); setMode('login'); }}>Cerrar sesión</button>
        </> : mode === 'organization' ? <>
          <h2 id="auth-title">Crea tu espacio</h2><p className="auth-subtitle">Tu cuenta está lista. Ahora configura la empresa que utilizará Client One.</p>
          <form onSubmit={handleSubmit} className="auth-form">
            <label>Nombre de empresa<input required maxLength={160} value={company} onChange={e => { setCompany(e.target.value); if (!slug || slug === slugFromName(company)) setSlug(slugFromName(e.target.value)); }} placeholder="Ej. ClimaNova"/></label>
            <label>Identificador del espacio<input required maxLength={80} pattern="[a-z0-9]+(-[a-z0-9]+)*" value={slug} onChange={e => setSlug(e.target.value.toLowerCase())} placeholder="climanova"/></label>
            <label>Sector<select value={sector} onChange={e => setSector(e.target.value)}><option value="servicios">Servicios profesionales</option><option value="climatizacion">Climatización y mantenimiento</option><option value="salud">Salud y bienestar</option><option value="automocion">Automoción</option><option value="hosteleria">Hostelería</option><option value="inmobiliario">Inmobiliario</option><option value="general">Otro sector</option></select></label>
            <button className="auth-submit" disabled={!canSubmit || !company.trim() || !slug.trim()}>{busy ? <LoaderCircle className="auth-spin" size={17}/> : null} Crear espacio <ArrowRight size={16}/></button>
          </form>
        </> : mode === 'complete-recovery' ? <>
          <h2 id="auth-title">Define una nueva contraseña</h2><p className="auth-subtitle">El enlace de recuperación se utiliza una sola vez. Después tendrás que iniciar sesión de nuevo.</p>
          <form onSubmit={handleSubmit} className="auth-form">
            <label>Nueva contraseña<span className="auth-input-wrap"><LockKeyhole size={16}/><input required type="password" autoComplete="new-password" minLength={12} maxLength={1024} value={password} onChange={e=>setPassword(e.target.value)} placeholder="Mínimo 12 caracteres"/></span></label>
            <label>Repite la nueva contraseña<span className="auth-input-wrap"><LockKeyhole size={16}/><input required type="password" autoComplete="new-password" minLength={12} maxLength={1024} value={confirmPassword} onChange={e=>setConfirmPassword(e.target.value)} placeholder="Repite la contraseña"/></span></label>
            <button className="auth-submit" disabled={!canSubmit || password.length<12 || password!==confirmPassword}>{busy?<LoaderCircle className="auth-spin" size={17}/>:null} Actualizar contraseña <ArrowRight size={16}/></button>
          </form>
          <button type="button" className="auth-text-button" onClick={()=>{setRecoveryToken('');setPassword('');setConfirmPassword('');setMode('login');setError('');}}>Volver al inicio de sesión</button>
        </> : <>
          <h2 id="auth-title">{mode === 'signup' ? 'Crea tu cuenta' : mode === 'recover' ? 'Recupera el acceso' : 'Bienvenido de nuevo'}</h2>
          <p className="auth-subtitle">{mode === 'signup' ? 'El alta de nuevas cuentas se habilitará cuando la plataforma esté preparada para recibir empresas.' : mode === 'recover' ? 'Te enviaremos instrucciones si existe una cuenta con ese correo.' : 'Accede al espacio de trabajo de tu empresa.'}</p>
          {mode === 'signup' && <div className="auth-alert" role="status">{publicSignupEnabled === true ? 'El registro está habilitado. Completa el formulario para crear tu cuenta.' : 'El registro público aún no está habilitado. No se creará ninguna cuenta hasta que Client One complete la configuración de seguridad y correo.'}</div>}
          <form onSubmit={handleSubmit} className="auth-form">
            <label>Correo electrónico<span className="auth-input-wrap"><Mail size={16}/><input required type="email" autoComplete="email" maxLength={320} value={email} onChange={e => setEmail(e.target.value)} placeholder="nombre@empresa.com"/></span></label>
            {mode !== 'recover' && <label>Contraseña<span className="auth-input-wrap"><LockKeyhole size={16}/><input required type="password" autoComplete={mode === 'signup' ? 'new-password' : 'current-password'} minLength={mode === 'signup' ? 12 : 1} maxLength={1024} value={password} onChange={e => setPassword(e.target.value)} placeholder={mode === 'signup' ? 'Mínimo 12 caracteres' : 'Tu contraseña'}/></span>{mode === 'signup' && <small className="auth-field-hint">Utiliza al menos 12 caracteres.</small>}</label>}
            {mode === 'login' && <button type="button" className="auth-forgot" onClick={() => switchMode('recover')}>¿Has olvidado tu contraseña?</button>}
            <button className="auth-submit" disabled={!canSubmit || !email.trim() || (mode !== 'recover' && !password)}>{busy ? <LoaderCircle className="auth-spin" size={17}/> : null}{mode === 'signup' ? 'Crear cuenta' : mode === 'recover' ? 'Enviar instrucciones' : 'Entrar en Client One'} <ArrowRight size={16}/></button>
          </form>
          <div className="auth-switch">{mode === 'login' ? <>¿Todavía no tienes cuenta? <button onClick={() => switchMode('signup')}>Crear cuenta</button></> : <>¿Ya tienes cuenta? <button onClick={() => switchMode('login')}>Iniciar sesión</button></>}</div>
          {mode === 'recover' && <button className="auth-text-button" onClick={() => switchMode('login')}><ArrowLeft size={14}/> Volver al inicio de sesión</button>}
        </>}
        {error && <div className="auth-alert auth-alert-error" role="alert">{error}</div>}
        {notice && <div className="auth-alert auth-alert-success" role="status"><CheckCircle2 size={16}/>{notice}</div>}
        <div className="auth-api-config"><label htmlFor="auth-api">Conexión segura con Client One API</label><input id="auth-api" value={apiUrl} onChange={e => { setApiUrl(e.target.value); setApiCheck('idle'); setApiCheckMessage(''); setPublicSignupEnabled(null); }} placeholder="https://api.tu-dominio.com" inputMode="url" autoCapitalize="none" spellCheck={false}/><small>Introduce la URL pública del backend, no la de Supabase ni la de esta web. El backend de Client One aún no está desplegado públicamente, así que todavía no existe una URL real para iniciar sesión desde GitHub Pages. Se guarda solo en este dispositivo.</small><button type="button" className="auth-text-button auth-api-check" onClick={checkApiConnection} disabled={!apiUrl.trim() || apiCheck === 'checking'}>{apiCheck === 'checking' ? <LoaderCircle className="auth-spin" size={14}/> : <ShieldCheck size={14}/>} {apiCheck === 'checking' ? 'Comprobando conexión…' : 'Comprobar API y base de datos'}</button>{apiCheckMessage && <small className={apiCheck === 'ready' ? 'auth-api-status is-ready' : 'auth-api-status is-error'} role="status" aria-live="polite">{apiCheckMessage}</small>}</div>
        <div className="auth-card-footer"><ShieldCheck size={13}/> Sesiones verificadas por Supabase Auth</div>
      </section>
    </div>
    <footer className="auth-footer"><span>© {new Date().getFullYear()} Client One</span><span>Privacidad · Seguridad · Control</span></footer>
  </main>;
}
