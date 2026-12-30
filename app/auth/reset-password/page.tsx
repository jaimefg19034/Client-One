'use client';

import { FormEvent, useEffect, useState } from 'react';
import { ArrowRight, KeyRound, LoaderCircle, ShieldCheck } from 'lucide-react';

export default function ResetPasswordPage() {
  const [apiUrl, setApiUrl] = useState('');
  const [accessToken, setAccessToken] = useState('');
  const [refreshToken, setRefreshToken] = useState('');
  const [password, setPassword] = useState('');
  const [confirm, setConfirm] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState(false);

  useEffect(() => {
    const localApi = localStorage.getItem('co_api') || process.env.NEXT_PUBLIC_API_URL ||
      ((window.location.hostname === 'localhost' || window.location.hostname === '127.0.0.1') ? 'http://127.0.0.1:8000' : '');
    setApiUrl(localApi);
    const hash = new URLSearchParams(window.location.hash.replace(/^#/, ''));
    setAccessToken(hash.get('access_token') || '');
    setRefreshToken(hash.get('refresh_token') || '');
    const providerError = hash.get('error_description') || new URLSearchParams(window.location.search).get('error_description');
    if (providerError) setError('El enlace de recuperación no es válido o ha caducado. Solicita uno nuevo.');
  }, []);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (busy) return;
    setError('');
    if (!accessToken) { setError('No se ha encontrado un enlace de recuperación válido. Solicita uno nuevo desde el inicio de sesión.'); return; }
    if (password.length < 12 || password !== confirm) { setError('La contraseña debe tener al menos 12 caracteres y ambas deben coincidir.'); return; }
    setBusy(true);
    try {
      const base = new URL(apiUrl.trim());
      const localHttp = base.protocol === 'http:' && ['localhost', '127.0.0.1', '[::1]'].includes(base.hostname);
      if (base.protocol !== 'https:' && !localHttp) throw new Error('La API debe utilizar HTTPS.');
      localStorage.setItem('co_api', base.toString().replace(/\/+$/, ''));
      const response = await fetch(base.toString().replace(/\/+$/, '') + '/api/v2/auth/password/recovery', {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json', 'Accept': 'application/json', 'Authorization': 'Bearer ' + accessToken },
        body: JSON.stringify({ new_password: password }),
      });
      const result = await response.json().catch(() => null);
      if (!response.ok) throw new Error(result?.detail || 'No se ha podido actualizar la contraseña.');
      if (refreshToken) sessionStorage.setItem('co_refresh', refreshToken);
      sessionStorage.setItem('co_token', accessToken);
      setSuccess(true);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'No se ha podido actualizar la contraseña.');
    } finally { setBusy(false); }
  }

  return <main className="auth-shell"><div className="auth-card auth-result-card"><div className="auth-card-icon"><KeyRound size={20}/></div><span className="auth-card-label">CLIENT ONE / SEGURIDAD</span><h1>{success ? 'Contraseña actualizada' : 'Crea una nueva contraseña'}</h1>
    {success ? <><p>Tu contraseña se ha actualizado. Ya puedes volver a tu espacio de Client One.</p><a className="auth-submit auth-result-link" href="../">Continuar <ArrowRight size={16}/></a></> : <form onSubmit={submit} className="auth-form">
      <p className="auth-subtitle">Elige una contraseña segura de al menos 12 caracteres.</p>
      <label>Nueva contraseña<input type="password" autoComplete="new-password" minLength={12} maxLength={1024} required value={password} onChange={e => setPassword(e.target.value)}/></label>
      <label>Repite la contraseña<input type="password" autoComplete="new-password" minLength={12} maxLength={1024} required value={confirm} onChange={e => setConfirm(e.target.value)}/></label>
      <label>URL de Client One API<input value={apiUrl} onChange={e => setApiUrl(e.target.value)} placeholder="https://api.tu-dominio.com" required/></label>
      <button className="auth-submit" disabled={busy || !accessToken || !apiUrl.trim() || password.length < 12 || password !== confirm}>{busy ? <LoaderCircle className="auth-spin" size={17}/> : null} Actualizar contraseña <ArrowRight size={16}/></button>
    </form>}
    {error && <div className="auth-alert auth-alert-error" role="alert">{error}</div>}
    <div className="auth-card-footer"><ShieldCheck size={13}/> El enlace es temporal y de un solo uso</div>
  </div></main>;
}
