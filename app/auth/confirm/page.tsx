'use client';

import { useEffect, useState } from 'react';
import { CheckCircle2, LoaderCircle, ShieldCheck } from 'lucide-react';

export default function ConfirmPage() {
  const [message, setMessage] = useState('Verificando el enlace de confirmación…');
  useEffect(() => {
    const hash = new URLSearchParams(window.location.hash.replace(/^#/, ''));
    const access = hash.get('access_token');
    const refresh = hash.get('refresh_token');
    if (access) {
      sessionStorage.setItem('co_token', access);
      if (refresh) sessionStorage.setItem('co_refresh', refresh);
      setMessage('Correo confirmado. Preparando tu espacio seguro…');
      const prefix = window.location.pathname.startsWith('/Client-One') ? '/Client-One' : '';
      window.setTimeout(() => window.location.replace(prefix + '/auth/'), 500);
      return;
    }
    const error = hash.get('error_description') || new URLSearchParams(window.location.search).get('error_description');
    setMessage(error ? 'No se ha podido confirmar el correo. Solicita un nuevo enlace o vuelve a iniciar sesión.' : 'Si acabas de confirmar tu correo, ya puedes iniciar sesión en Client One.');
  }, []);
  return <main className="auth-shell"><div className="auth-card auth-result-card"><div className="auth-card-icon"><CheckCircle2 size={20}/></div><span className="auth-card-label">CLIENT ONE / CONFIRMACIÓN</span><h1>Confirmación de cuenta</h1><p>{message}</p><a className="auth-submit auth-result-link" href="../">Ir a iniciar sesión</a><div className="auth-card-footer"><ShieldCheck size={13}/> Verificación gestionada por Supabase Auth</div></div></main>;
}
