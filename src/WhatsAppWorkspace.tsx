'use client';

import { useCallback, useEffect, useMemo, useState } from 'react';
import { AlertCircle, CheckCheck, Inbox, MessageSquareText, RefreshCw, ShieldCheck } from 'lucide-react';
import { api, Config, formatDate, orgPath, rows } from './api';

type Item = Record<string, any>;

const statusLabel: Record<string, string> = {
  queued: 'En cola', processing: 'Procesando', sent: 'Enviado',
  delivered: 'Entregado', read: 'Leído', failed: 'Fallido',
  suppressed: 'Bloqueado por política', received: 'Recibido'
};

export default function WhatsAppWorkspace({ config, connected }: { config: Config; connected: boolean }) {
  const [conversations, setConversations] = useState<Item[]>([]);
  const [outbound, setOutbound] = useState<Item[]>([]);
  const [consents, setConsents] = useState<Item[]>([]);
  const [messages, setMessages] = useState<Item[]>([]);
  const [selected, setSelected] = useState<string>('');
  const [loading, setLoading] = useState(false);
  const [messageLoading, setMessageLoading] = useState(false);
  const [error, setError] = useState('');
  const [query, setQuery] = useState('');
  const [tab, setTab] = useState<'inbox' | 'outbound' | 'consents'>('inbox');

  const load = useCallback(async () => {
    if (!connected || !config.token || !config.tenantId) {
      setConversations([]); setOutbound([]); setConsents([]); setMessages([]); setSelected('');
      return;
    }
    setLoading(true); setError('');
    try {
      const [inbox, queue, consent] = await Promise.all([
        api<any>(config, orgPath(config.tenantId, '/whatsapp/conversations?status=open&limit=100')),
        api<any>(config, orgPath(config.tenantId, '/whatsapp/outbound?limit=100')),
        api<any>(config, orgPath(config.tenantId, '/whatsapp/consents?limit=200'))
      ]);
      const nextConversations = rows<Item>(inbox);
      setConversations(nextConversations);
      setOutbound(rows<Item>(queue));
      setConsents(rows<Item>(consent));
      setSelected(current => nextConversations.some(item => String(item.id) === current) ? current : String(nextConversations[0]?.id || ''));
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'No se pudo cargar el canal de WhatsApp.');
    } finally {
      setLoading(false);
    }
  }, [connected, config.baseUrl, config.token, config.tenantId]);

  useEffect(() => { void load(); }, [load]);

  useEffect(() => {
    if (!connected || !selected || !config.token || !config.tenantId) { setMessages([]); return; }
    const controller = new AbortController();
    setMessageLoading(true);
    api<any>(config, orgPath(config.tenantId, '/whatsapp/conversations/' + encodeURIComponent(selected) + '/messages?limit=200'), { signal: controller.signal })
      .then(result => setMessages(rows<Item>(result)))
      .catch(cause => { if (!controller.signal.aborted) setError(cause instanceof Error ? cause.message : 'No se pudo cargar la conversación.'); })
      .finally(() => { if (!controller.signal.aborted) setMessageLoading(false); });
    return () => controller.abort();
  }, [connected, config.baseUrl, config.token, config.tenantId, selected]);

  const filtered = useMemo(() => conversations.filter(item => {
    const value = [item.customer_wa_id, item.contact?.display_name, item.contact?.phone, item.contact_name, item.phone, item.last_message_preview].filter(Boolean).join(' ').toLowerCase();
    return value.includes(query.toLowerCase());
  }), [conversations, query]);

  const selectedConversation = conversations.find(item => String(item.id) === selected);
  const pending = outbound.filter(item => ['queued', 'processing'].includes(String(item.status))).length;

  return <section className="wa-workspace">
    <div className="wa-heading">
      <div>
        <span className="eyebrow">CANALES / MENSAJERÍA</span>
        <h1>WhatsApp Business</h1>
        <p>Conversaciones, historial y control de los mensajes salientes de tu empresa.</p>
      </div>
      <button type="button" className="wa-refresh" onClick={() => void load()} disabled={!connected || loading}>
        <RefreshCw size={15} className={loading ? 'wa-spin' : ''}/> Actualizar
      </button>
    </div>

    <div className="wa-readiness" role="status">
      <div className="wa-readiness-icon"><ShieldCheck size={18}/></div>
      <div><b>Canal en preparación</b><p>El almacenamiento y la cola están preparados. Falta conectar y verificar Meta, configurar credenciales seguras y activar el worker. Esta pantalla no envía mensajes.</p></div>
      <span className="wa-readiness-state">SIN ACTIVAR</span>
    </div>

    {!connected ? <div className="wa-empty"><Inbox size={25}/><b>Conecta tu espacio de trabajo</b><p>Accede con tu cuenta y selecciona una empresa para consultar su bandeja real.</p></div> : <>
      {error && <div className="wa-error"><AlertCircle size={16}/>{error}</div>}
      <div className="wa-metrics">
        <div><span>Conversaciones abiertas</span><b>{conversations.length}</b></div>
        <div><span>Mensajes en cola</span><b>{pending}</b></div>
        <div><span>Últimos registros</span><b>{outbound.length}</b></div>
      </div>
      <div className="wa-tabs" role="tablist" aria-label="Secciones de WhatsApp">
        <button type="button" role="tab" aria-selected={tab === 'inbox'} className={tab === 'inbox' ? 'active' : ''} onClick={() => setTab('inbox')}>Bandeja de entrada</button>
        <button type="button" role="tab" aria-selected={tab === 'outbound'} className={tab === 'outbound' ? 'active' : ''} onClick={() => setTab('outbound')}>Cola de salida <span>{pending}</span></button>
        <button type="button" role="tab" aria-selected={tab === 'consents'} className={tab === 'consents' ? 'active' : ''} onClick={() => setTab('consents')}>Consentimientos <span>{consents.length}</span></button>
      </div>
      {tab === 'inbox' ? <div className="wa-inbox">
        <aside className="wa-conversation-list">
          <label className="wa-search"><span>Buscar conversación</span><input value={query} onChange={event => setQuery(event.target.value)} placeholder="Teléfono o contacto…"/></label>
          {filtered.map(item => <button type="button" key={item.id} className={'wa-conversation ' + (selected === String(item.id) ? 'active' : '')} onClick={() => setSelected(String(item.id))}>
            <span className="wa-avatar">{String(item.contact?.display_name || item.contact_name || item.customer_wa_id || 'C').slice(0, 1).toUpperCase()}</span>
            <span className="wa-conversation-copy"><b>{item.contact_name || item.customer_wa_id}</b><small>{item.last_message_preview || item.contact?.phone || item.customer_wa_id}</small><em>{formatDate(item.last_message_at)}</em></span>
          </button>)}
          {!filtered.length && <div className="wa-list-empty">{loading ? 'Cargando conversaciones…' : 'Todavía no hay conversaciones.'}</div>}
        </aside>
        <section className="wa-thread">
          {selectedConversation ? <>
            <header><div><b>{selectedConversation.contact_name || selectedConversation.customer_wa_id}</b><small>{selectedConversation.customer_wa_id}</small></div><span className="wa-open-state">Abierta</span></header>
            <div className="wa-thread-messages">
              {messageLoading ? <div className="wa-list-empty">Cargando mensajes…</div> : messages.map(item => <div key={item.id} className={'wa-message ' + (item.direction === 'outbound' ? 'outbound' : 'inbound')}>
                <div>{item.text_body || (item.message_type === 'template' ? 'Mensaje de plantilla' : 'Contenido multimedia o interactivo')}</div>
                <small>{formatDate(item.created_at || (item.provider_timestamp ? new Date(Number(item.provider_timestamp) * 1000).toISOString() : undefined))} · {statusLabel[item.delivery_status] || item.delivery_status}</small>
              </div>)}
              {!messageLoading && !messages.length && <div className="wa-list-empty">Esta conversación todavía no contiene mensajes almacenados.</div>}
            </div>
            <div className="wa-thread-footer"><ShieldCheck size={15}/> El envío se habilitará cuando Meta y el worker estén configurados.</div>
          </> : <div className="wa-empty"><MessageSquareText size={24}/><b>Selecciona una conversación</b><p>El historial aparecerá aquí.</p></div>}
        </section>
      </div> : tab === 'outbound' ? <div className="wa-outbound-list">
        {outbound.map(item => <article key={item.id} className="wa-outbound-row">
          <div className="wa-outbound-icon"><MessageSquareText size={17}/></div>
          <div className="wa-outbound-copy"><b>{item.text_body || item.template_name || 'Mensaje de plantilla'}</b><small>{item.send_mode === 'service' ? 'Respuesta de servicio' : 'Plantilla · ' + (item.purpose || '—')} · {formatDate(item.created_at)}</small>{item.last_error_code && <em>{item.last_error_code}</em>}</div>
          <span className={'wa-status wa-status-' + item.status}>{statusLabel[item.status] || item.status}</span>
        </article>)}
        {!outbound.length && <div className="wa-empty"><CheckCheck size={24}/><b>La cola está vacía</b><p>Los mensajes salientes aparecerán aquí cuando se habilite el flujo de envío.</p></div>}
      </div> : <div className="wa-consent-list">
        <div className="wa-consent-intro"><ShieldCheck size={17}/><p>Registro efectivo de las últimas decisiones de consentimiento por destinatario y finalidad. Un consentimiento no abre por sí solo la ventana de servicio.</p></div>
        {consents.map(item => <article key={item.consent_event_id} className="wa-consent-row">
          <div className={'wa-consent-decision ' + (item.decision === 'opt_in' ? 'allowed' : 'blocked')}>{item.decision === 'opt_in' ? 'OPT-IN' : 'OPT-OUT'}</div>
          <div className="wa-consent-copy"><b>{item.customer_wa_id}</b><small>{item.purpose === 'marketing' ? 'Marketing' : 'Utilidad'} · {item.source} · {formatDate(item.occurred_at)}</small><em>Evidencia: {item.evidence_ref}</em></div>
          <span className="wa-consent-phone">{item.phone_number_id}</span>
        </article>)}
        {!consents.length && <div className="wa-empty"><ShieldCheck size={24}/><b>No hay consentimientos registrados</b><p>Cuando se registren decisiones verificables, aparecerán aquí. La ausencia de registro nunca se interpreta como consentimiento.</p></div>}
      </div>}
    </>}
  </section>;
}
