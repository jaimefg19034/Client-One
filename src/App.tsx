'use client';

import { Fragment, useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  ArrowDownRight, ArrowUpRight, AudioLines, CalendarDays, Check,
  CheckCircle2, ChevronDown, ChevronLeft, ChevronRight, Clock3, Download,
  ContactRound, LayoutDashboard, LogOut, Menu, MessageSquareText, MoreHorizontal,
  Phone, Plus, Search, Send, Settings2, ShieldCheck, Sparkles, Users, Workflow,
  Wrench, X, Zap, Building2, RefreshCw, CalendarCheck,
  AlertCircle, LoaderCircle, Radio, PanelLeftClose, PanelLeftOpen
} from 'lucide-react';
import { api, ApiError, Config, formatDate, orgPath, rows } from './api';
import VoiceTest from './VoiceTest';
import WhatsAppWorkspace from './WhatsAppWorkspace';

type Page = 'overview' | 'calls' | 'requests' | 'whatsapp' | 'calendar' | 'contacts' | 'assistant' | 'services' | 'team' | 'automations' | 'settings';
type RecordItem = Record<string, any>;
type OrganizationOption = { id: string; name: string; slug?: string; role: string };
const navigation: { group: string; items: { id: Page; label: string; icon: any; hint?: string }[] }[] = [
  { group: 'OPERACIONES', items: [
    { id: 'overview', label: 'Centro de mando', icon: LayoutDashboard },
    { id: 'calls', label: 'Llamadas', icon: Phone },
    { id: 'requests', label: 'Solicitudes', icon: MessageSquareText },
    { id: 'whatsapp', label: 'WhatsApp Business', icon: MessageSquareText, hint: 'CANAL' },
    { id: 'calendar', label: 'Agenda', icon: CalendarDays },
    { id: 'contacts', label: 'Contactos', icon: ContactRound }
  ]},
  { group: 'INTELIGENCIA', items: [
    { id: 'assistant', label: 'Recepcionista IA', icon: AudioLines, hint: 'ALEX' },
    { id: 'services', label: 'Servicios', icon: Wrench },
    { id: 'team', label: 'Equipo y recursos', icon: Users },
    { id: 'automations', label: 'Automatizaciones', icon: Workflow }
  ]},
  { group: 'EMPRESA', items: [{ id: 'settings', label: 'Configuración', icon: Settings2 }] }
];

const demoCalls: RecordItem[] = [
  { id: 'CL-2048', caller_name: 'Laura Martín', phone: '+34 612 458 920', outcome: 'completed', summary: 'Solicita revisión de aire acondicionado. Prefiere visita por la mañana.', created_at: new Date(Date.now() - 1000 * 60 * 18).toISOString(), duration_seconds: 184 },
  { id: 'CL-2047', caller_name: 'Carlos Ruiz', phone: '+34 677 201 334', outcome: 'completed', summary: 'Consulta disponibilidad para instalación de equipo.', created_at: new Date(Date.now() - 1000 * 60 * 56).toISOString(), duration_seconds: 246 },
  { id: 'CL-2046', caller_name: 'María López', phone: '+34 633 109 582', outcome: 'missed', summary: 'Llamada no atendida. Pendiente de devolución.', created_at: new Date(Date.now() - 1000 * 60 * 132).toISOString(), duration_seconds: 0 },
  { id: 'CL-2045', caller_name: 'Pedro Sánchez', phone: '+34 610 782 119', outcome: 'completed', summary: 'Solicita presupuesto para mantenimiento anual.', created_at: new Date(Date.now() - 1000 * 60 * 220).toISOString(), duration_seconds: 132 }
];
const demoRequests: RecordItem[] = [
  { id: 'SR-0182', category: 'Reparación', description: 'El equipo de climatización pierde agua en la unidad interior.', urgency: 'high', status: 'in_progress', created_at: new Date(Date.now() - 1000 * 60 * 25).toISOString(), contact_name: 'Laura Martín' },
  { id: 'SR-0181', category: 'Instalación', description: 'Instalación de equipo split en vivienda.', urgency: 'normal', status: 'waiting', created_at: new Date(Date.now() - 1000 * 60 * 90).toISOString(), contact_name: 'Carlos Ruiz' },
  { id: 'SR-0180', category: 'Mantenimiento', description: 'Presupuesto para mantenimiento anual de dos equipos.', urgency: 'low', status: 'resolved', created_at: new Date(Date.now() - 1000 * 60 * 190).toISOString(), contact_name: 'Pedro Sánchez' }
];
const demoContacts: RecordItem[] = [
  { id: 'CT-01', display_name: 'Laura Martín', phone: '+34 612 458 920', email: 'laura.martin@email.com' },
  { id: 'CT-02', display_name: 'Carlos Ruiz', phone: '+34 677 201 334', email: 'carlos.ruiz@email.com' },
  { id: 'CT-03', display_name: 'María López', phone: '+34 633 109 582', email: 'maria.lopez@email.com' },
  { id: 'CT-04', display_name: 'Pedro Sánchez', phone: '+34 610 782 119', email: 'pedro.s@email.com' }
];
const demoServices: RecordItem[] = [
  { id: 'SV-01', name: 'Diagnóstico y reparación', description: 'Revisión y reparación de equipos de climatización.', duration_minutes: 90, buffer_before_minutes: 10, buffer_after_minutes: 15, active: true },
  { id: 'SV-02', name: 'Instalación', description: 'Instalación y puesta en marcha de equipos.', duration_minutes: 180, buffer_before_minutes: 15, buffer_after_minutes: 20, active: true },
  { id: 'SV-03', name: 'Mantenimiento preventivo', description: 'Limpieza, revisión y mantenimiento periódico.', duration_minutes: 60, buffer_before_minutes: 0, buffer_after_minutes: 10, active: true }
];
const weekdays: [string, string][] = [
  ['monday', 'Lunes'], ['tuesday', 'Martes'], ['wednesday', 'Miércoles'],
  ['thursday', 'Jueves'], ['friday', 'Viernes'], ['saturday', 'Sábado'], ['sunday', 'Domingo']
];
type OpeningInterval = { start: string; end: string };
const normalizeOpeningHours = (value: any): Record<string, OpeningInterval[]> =>
  Object.fromEntries(weekdays.map(([day]) => [day, Array.isArray(value?.[day]) ? value[day].map((slot: any) => ({ start: String(slot.start || ''), end: String(slot.end || '') })) : []]));

const demoAppointments: RecordItem[] = [
  { id: 'AP-301', service_name: 'Diagnóstico y reparación', starts_at: new Date(Date.now() + 1000 * 60 * 60 * 2).toISOString(), ends_at: new Date(Date.now() + 1000 * 60 * 60 * 3.5).toISOString(), status: 'scheduled', contact_name: 'Laura Martín' },
  { id: 'AP-302', service_name: 'Mantenimiento preventivo', starts_at: new Date(Date.now() + 1000 * 60 * 60 * 5).toISOString(), ends_at: new Date(Date.now() + 1000 * 60 * 60 * 6).toISOString(), status: 'scheduled', contact_name: 'Pedro Sánchez' }
];

const titleMap: Record<Page, string> = {
  overview: 'Centro de mando', calls: 'Llamadas', requests: 'Solicitudes', whatsapp: 'WhatsApp Business', calendar: 'Agenda',
  contacts: 'Contactos', assistant: 'Recepcionista IA', services: 'Servicios',
  team: 'Equipo y recursos', automations: 'Automatizaciones', settings: 'Configuración'
};
const getId = (x: RecordItem) => String(x.id ?? x.request_id ?? x.call_id ?? x.contact_id ?? Math.random());
const getStatus = (x: RecordItem) => String(x.status ?? x.outcome ?? 'unknown').toLowerCase();
const getName = (x: RecordItem) => String(
  x.display_name ?? x.caller_name ?? x.contact_name ?? x.name ?? x.customer_name ??
  x.agent_results?.caller?.name ?? x.agent_results?.customer?.name ??
  x.agent_results?.caller_name ?? x.agent_results?.customer_name ?? 'Cliente'
);
const getPhone = (x: RecordItem) => String(
  x.phone ?? x.contact_phone ?? x.agent_results?.caller?.phone ?? x.agent_results?.customer?.phone ??
  x.agent_results?.callback_phone ?? ''
);
const getAgentJobStatusLabel = (x: RecordItem): string | null => {
  if (!x.agent_job_id) return null;
  if (x.agent_job_status === 'pending') return 'Agente en cola';
  if (x.agent_job_status === 'running') return 'Agente conectado';
  if (x.agent_job_status === 'ended') return 'Sesión del agente finalizada';
  return 'Estado del agente no recibido';
};
const formatAgentResultValue = (value: any): string => {
  if (value === null || value === undefined || value === '') return '—';
  if (typeof value === 'boolean') return value ? 'Sí' : 'No';
  if (typeof value === 'object') {
    if (Array.isArray(value)) return value.map(formatAgentResultValue).join(', ');
    return Object.entries(value).map(([key, item]) => `${key}: ${formatAgentResultValue(item)}`).join(' · ');
  }
  return String(value);
};
const formatAgentResultLabel = (value: string) => ({
  caller: 'Datos del contacto',
  customer: 'Datos del cliente',
  intent: 'Motivo',
  requested_time: 'Horario solicitado',
  callback_phone: 'Teléfono de contacto',
  name: 'Nombre',
  phone: 'Teléfono',
  email: 'Correo electrónico',
  business_name: 'Empresa',
  public_phone: 'Teléfono público',
  public_address: 'Dirección pública',
  public_email: 'Correo público',
  website: 'Web corporativa',
  service_area: 'Zona de servicio',
  sector: 'Sector',
  language: 'Idioma',
  timezone: 'Zona horaria',
  tone: 'Estilo de comunicación',
  assistant_name: 'Nombre del recepcionista',
  greeting: 'Saludo inicial',
  special_instructions: 'Instrucciones de empresa',
  after_hours_message: 'Mensaje fuera de horario',
  opening_hours: 'Horario semanal',
  business_status: 'Estado del negocio',
  services: 'Catálogo de servicios',
  configuration_safety_note: 'Límites de seguridad',
  business_context: 'Consulta de contexto de empresa',
  contact_lookup: 'Búsqueda de contacto',
  contact_confirmation: 'Confirmación de identidad',
  contact_capture: 'Registro de contacto',
  availability_lookup: 'Consulta de disponibilidad',
  service_request_create: 'Registro de solicitud',
  appointment_create: 'Creación de cita'
} as Record<string,string>)[value] || value.replace(/_/g, ' ').replace(/^./, char => char.toUpperCase());
const formatActivityStatus = (value: unknown) => ({
  success: 'Correcto',
  not_found: 'Sin coincidencias',
  ambiguous: 'Coincidencia ambigua',
  no_availability: 'Sin huecos disponibles',
  error: 'Error de herramienta',
  conflict: 'Operación en conflicto',
  invalid_input: 'Datos no válidos',
  already_exists: 'Ya estaba registrada',
  created: 'Registrado',
  scheduled: 'Programada',
  confirmed: 'Confirmada',
  cancelled: 'Cancelada',
  completed: 'Completada',
  in_progress: 'En curso',
  waiting: 'Pendiente',
  resolved: 'Resuelta'
} as Record<string,string>)[String(value || '')] || String(value || '').replace(/_/g,' ');
const getDurationSeconds = (x: RecordItem): number | null => {
  if (typeof x.duration_seconds === 'number' && Number.isFinite(x.duration_seconds)) return Math.max(0, Math.floor(x.duration_seconds));
  if (!x.started_at || !x.ended_at) return null;
  const start = new Date(x.started_at).getTime();
  const end = new Date(x.ended_at).getTime();
  return Number.isFinite(start) && Number.isFinite(end) && end >= start ? Math.floor((end - start) / 1000) : null;
};
const getDate = (x: RecordItem) => x.created_at ?? x.started_at ?? x.starts_at ?? x.createdAt;

function App() {
  const [page, setPage] = useState<Page>('overview');
  const [mobileOpen, setMobileOpen] = useState(false);
  const [collapsed, setCollapsed] = useState(false);
  const [config, setConfig] = useState<Config>(() => ({
    baseUrl: localStorage.getItem('co_api') || process.env.NEXT_PUBLIC_API_URL || ((window.location.hostname === 'localhost' || window.location.hostname === '127.0.0.1') ? 'http://127.0.0.1:8000' : ''),
    token: sessionStorage.getItem('co_token') || '',
    tenantId: sessionStorage.getItem('co_tenant') || ''
  }));
  const [connected, setConnected] = useState(false);
  const [sessionExpired, setSessionExpired] = useState(() => sessionStorage.getItem('co_session_expired') === '1');
  const [organizations, setOrganizations] = useState<OrganizationOption[]>([]);
  const [workspaceMenuOpen, setWorkspaceMenuOpen] = useState(false);
  const [profile, setProfile] = useState<RecordItem>({});
  const [livekitStatus, setLivekitStatus] = useState<RecordItem>({});
  const [calls, setCalls] = useState<RecordItem[]>(demoCalls);
  const [requests, setRequests] = useState<RecordItem[]>(demoRequests);
  const [contacts, setContacts] = useState<RecordItem[]>(demoContacts);
  const [services, setServices] = useState<RecordItem[]>(demoServices);
  const [appointments, setAppointments] = useState<RecordItem[]>(demoAppointments);
  const [calendarExceptions, setCalendarExceptions] = useState<RecordItem[]>([]);
  const [resources, setResources] = useState<RecordItem[]>([]);
  const [serviceEligibility, setServiceEligibility] = useState<Record<string,string[]>>({});
  const [currentRole, setCurrentRole] = useState('viewer');
  const [accountEmail, setAccountEmail] = useState('');
  const [automationEvents, setAutomationEvents] = useState<RecordItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [query, setQuery] = useState('');
  const [modal, setModal] = useState<'connect' | 'request' | 'contact' | 'service' | 'appointment' | 'resource' | 'service-resources' | null>(null);
  const [toast, setToast] = useState('');
  const [toastKind, setToastKind] = useState<'success'|'error'>('success');
  const [requestFilter, setRequestFilter] = useState('all');
  const [draft, setDraft] = useState<RecordItem>({});
  const [saving, setSaving] = useState(false);
  const activeLoadController = useRef<AbortController | null>(null);
  const workspaceMenuRef = useRef<HTMLDivElement | null>(null);
  const toastTimer = useRef<number | null>(null);
  // Demo controls are enabled only when no authenticated workspace is configured.
  // During connection attempts or outages, fail closed instead of silently editing demo state.
  const hasSessionCredentials = Boolean(config.token.trim() || config.tenantId.trim());
  const demoMode = !hasSessionCredentials && !sessionExpired;
  const canOperate = demoMode || (!sessionExpired && connected && ['owner', 'admin', 'operator'].includes(currentRole));
  const canManage = demoMode || (!sessionExpired && connected && ['owner', 'admin'].includes(currentRole));

  useEffect(() => () => {
    if (toastTimer.current !== null) window.clearTimeout(toastTimer.current);
  }, []);

  useEffect(() => {
    const onTokenRefreshed = (event: Event) => {
      const accessToken = (event as CustomEvent<{access_token:string}>).detail?.access_token;
      if (accessToken) setConfig(current => ({ ...current, token: accessToken }));
    };
    const onSessionExpired = () => {
      sessionStorage.setItem('co_session_expired', '1');
      setSessionExpired(true);
      setConnected(false);
      setConfig(current => ({ ...current, token: '', tenantId: '' }));
      sessionStorage.removeItem('co_token');
      sessionStorage.removeItem('co_refresh');
      sessionStorage.removeItem('co_expires_at');
      sessionStorage.removeItem('co_tenant');
      setProfile({});
      setLivekitStatus({});
      setCalls(demoCalls); setRequests(demoRequests); setContacts(demoContacts);
      setServices(demoServices); setAppointments(demoAppointments);
      setCalendarExceptions([]); setResources([]); setServiceEligibility({});
      setAutomationEvents([]); setCurrentRole('viewer'); setAccountEmail('');
      setError('');
    };
    window.addEventListener('client-one-token-refreshed', onTokenRefreshed);
    window.addEventListener('client-one-session-expired', onSessionExpired);
    return () => {
      window.removeEventListener('client-one-token-refreshed', onTokenRefreshed);
      window.removeEventListener('client-one-session-expired', onSessionExpired);
    };
  }, []);

  const notify = (message: string, kind: 'success'|'error' = 'success') => {
    if (toastTimer.current !== null) window.clearTimeout(toastTimer.current);
    setToastKind(kind);
    setToast(message);
    toastTimer.current = window.setTimeout(() => { setToast(''); toastTimer.current = null; }, 3200);
  };
  const path = (suffix: string) => orgPath(config.tenantId, suffix);
  const loadData = useCallback(async (silent = false, targetConfig?: Config) => {
    const activeConfig = targetConfig || config;
    const targetPath = (suffix: string) => orgPath(activeConfig.tenantId, suffix);
    if (!activeConfig.token.trim() || !activeConfig.tenantId.trim()) {
      setConnected(false);
      if (!silent) setError('Completa el ID de organización y el token de sesión para conectar el espacio.');
      return false;
    }
    activeLoadController.current?.abort();
    const controller = new AbortController();
    activeLoadController.current = controller;
    if (!silent) { setLoading(true); setError(''); }
    try {
      const requestOptions = { signal: controller.signal };
      const [me, p, c, r, co, s, a, exceptionRows, resourceRows, automation, livekit] = await Promise.all([
        api<any>(activeConfig, '/api/v2/me', requestOptions),
        api<any>(activeConfig, targetPath('/profile'), requestOptions),
        api<any>(activeConfig, targetPath('/calls'), requestOptions),
        api<any>(activeConfig, targetPath('/requests'), requestOptions),
        api<any>(activeConfig, targetPath('/contacts'), requestOptions),
        api<any>(activeConfig, targetPath('/services?active_only=false'), requestOptions),
        api<any>(activeConfig, targetPath('/appointments'), requestOptions),
        api<any>(activeConfig, targetPath('/calendar/exceptions'), requestOptions),
        api<any>(activeConfig, targetPath('/resources'), requestOptions),
        api<any>(activeConfig, targetPath('/automation-events?limit=50'), requestOptions),
        api<any>(activeConfig, targetPath('/integrations/livekit'), requestOptions)
      ]);
      if (controller.signal.aborted) return false;
      setProfile(p?.profile ?? p ?? {});
      setLivekitStatus(livekit ?? {});
      setCalls(rows(c)); setRequests(rows(r)); setContacts(rows(co)); setServices(rows(s)); setAppointments(rows(a)); setCalendarExceptions(rows(exceptionRows)); setResources(rows(resourceRows)); setAutomationEvents(rows(automation));
      const membershipRows = Array.isArray(me?.organizations) ? me.organizations : [];
      setOrganizations(membershipRows);
      const activeMembership = membershipRows.find((item: RecordItem) => String(item.id) === activeConfig.tenantId) || null;
      setCurrentRole(String(activeMembership?.role || 'viewer'));
      setAccountEmail(String(me?.user?.email || ''));
      setConnected(true);
      const activeToken = sessionStorage.getItem('co_token') || activeConfig.token;
      sessionStorage.setItem('co_token', activeToken);
      sessionStorage.setItem('co_tenant', activeConfig.tenantId);
      localStorage.setItem('co_api', activeConfig.baseUrl);
      void me;
      return true;
    } catch (e) {
      if (controller.signal.aborted) return false;
      const authRejected = e instanceof ApiError && [401, 403, 404].includes(e.status);
      if (!silent || authRejected) setConnected(false);
      if (authRejected) {
        sessionStorage.removeItem('co_token');
        sessionStorage.removeItem('co_refresh');
        sessionStorage.removeItem('co_expires_at');
        sessionStorage.removeItem('co_tenant');
        setConfig(current => ({ ...current, token: '', tenantId: '' }));
        setProfile({});
        setLivekitStatus({});
        setCalls(demoCalls); setRequests(demoRequests); setContacts(demoContacts);
        setServices(demoServices); setAppointments(demoAppointments);
        setCalendarExceptions([]); setResources([]); setServiceEligibility({});
        setAutomationEvents([]); setOrganizations([]); setCurrentRole('viewer'); setAccountEmail('');
      }
      setError(e instanceof Error
        ? (silent && !authRejected ? 'No se ha podido sincronizar. Se mantienen los últimos datos cargados; vuelve a intentarlo cuando se recupere la conexión.' : e.message)
        : 'No se pudo conectar con Client One API.');
      return false;
    } finally {
      if (activeLoadController.current === controller) {
        activeLoadController.current = null;
        if (!silent) setLoading(false);
      }
    }
  }, [config.baseUrl, config.token, config.tenantId]);

  // Close an open mutation dialog if a background membership refresh removes its permission.
  useEffect(() => {
    if (!modal || modal === 'connect') return;
    if (!connected) {
      // Keep local demo dialogs usable, but never turn an API outage into a demo write.
      if (demoMode) return;
      setModal(null);
      setDraft({});
      return;
    }
    if (currentRole === 'owner' || currentRole === 'admin') return;
    if (currentRole === 'operator' && ['request', 'contact', 'appointment'].some(kind => kind === modal)) return;
    setModal(null);
    setDraft({});
  }, [connected, currentRole, modal, demoMode]);

  // Keep the command centre aligned with the backend while a receptionist is active.
  // This is a lightweight polling bridge until a durable realtime event stream is added.
  useEffect(() => {
    if (!connected || !config.token || !config.tenantId) return;
    const refresh = () => {
      // Never let the interval cancel an in-flight refresh. Otherwise a slow
      // connection could be aborted every 10 seconds and never complete.
      if (document.visibilityState === 'visible' && !activeLoadController.current) void loadData(true);
    };
    const interval = window.setInterval(refresh, 10000);
    return () => window.clearInterval(interval);
  }, [connected, config.token, config.tenantId, loadData]);

  // Restore a saved session once on startup. Editing connection fields must not
  // send partial credentials or trigger a request on every keystroke.
  useEffect(() => {
    if (config.token && config.tenantId) void loadData();
    else setConnected(false);
    return () => { activeLoadController.current?.abort(); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  const switchOrganization = (organization: OrganizationOption) => {
    if (!organization?.id || organization.id === config.tenantId || !config.token) {
      setWorkspaceMenuOpen(false);
      return;
    }
    activeLoadController.current?.abort();
    const nextConfig = { ...config, tenantId: organization.id };
    sessionStorage.setItem('co_tenant', organization.id);
    setConfig(nextConfig);
    setWorkspaceMenuOpen(false);
    setConnected(false);
    setLoading(true);
    setError('');
    setProfile({});
    setLivekitStatus({});
    setCalls([]);
    setRequests([]);
    setContacts([]);
    setServices([]);
    setAppointments([]);
    setCalendarExceptions([]);
    setResources([]);
    setServiceEligibility({});
    setAutomationEvents([]);
    setCurrentRole('viewer');
    setPage('overview');
    setQuery('');
    void loadData(false, nextConfig).then(ok => {
      if (ok) notify('Espacio de trabajo cambiado.');
    });
  };

  const changePage = (next: Page) => {
    setWorkspaceMenuOpen(false);
    setPage(next);
    setMobileOpen(false);
    setQuery('');
    setError('');
  };

  useEffect(() => {
    document.title = `${titleMap[page]} · Client One`;
  }, [page]);

  useEffect(() => {
    if (!mobileOpen) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') setMobileOpen(false);
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [mobileOpen]);

  useEffect(() => {
    if (!workspaceMenuOpen) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') setWorkspaceMenuOpen(false);
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [workspaceMenuOpen]);

  useEffect(() => {
    if (!workspaceMenuOpen) return;
    const onPointerDown = (event: PointerEvent) => {
      if (event.target instanceof Node && !workspaceMenuRef.current?.contains(event.target)) {
        setWorkspaceMenuOpen(false);
      }
    };
    document.addEventListener('pointerdown', onPointerDown);
    return () => document.removeEventListener('pointerdown', onPointerDown);
  }, [workspaceMenuOpen]);
  const signOut = async () => {
    activeLoadController.current?.abort();
    setWorkspaceMenuOpen(false);
    try { if (connected) await api(config, '/api/v2/auth/logout', { method: 'POST' }); } catch { /* local sign-out remains available */ }
    sessionStorage.removeItem('co_token'); sessionStorage.removeItem('co_refresh'); sessionStorage.removeItem('co_expires_at'); sessionStorage.removeItem('co_tenant'); sessionStorage.removeItem('co_session_expired');
    setSessionExpired(false);
    setConfig({ ...config, token: '', tenantId: '' });
    setConnected(false); setLoading(false); setError(''); setProfile({}); setLivekitStatus({}); setOrganizations([]); setAccountEmail('');
    setCalls(demoCalls); setRequests(demoRequests); setContacts(demoContacts);
    setServices(demoServices); setAppointments(demoAppointments); setCalendarExceptions([]); setResources([]); setServiceEligibility({}); setAutomationEvents([]); setCurrentRole('viewer');
    setPage('overview'); setQuery(''); setModal(null); setDraft({});
    notify('Sesión desconectada. Los datos de la empresa se han retirado de esta vista.');
  };
  const save = async () => {
    if (!modal) return;
    if (!connected && !demoMode) { notify('La conexión con la API no está disponible. No se han guardado cambios.', 'error'); return; }
    setSaving(true);
    try {
      if (demoMode) {
        const createdAt = new Date().toISOString();
        const demoId = (prefix: string) => 'DEMO-' + prefix + '-' + Date.now().toString().slice(-6);
        if (modal === 'request') {
          if (!String(draft.category || '').trim() || !String(draft.description || '').trim()) throw new Error('Indica una categoría y describe la solicitud.');
          setRequests(current => [{ id: demoId('SR'), category: String(draft.category).trim(), description: String(draft.description).trim(), urgency: draft.urgency || 'normal', status: 'waiting', created_at: createdAt, contact_name: 'Cliente de prueba' }, ...current]);
        } else if (modal === 'contact') {
          if (!String(draft.display_name || '').trim()) throw new Error('El nombre del contacto es obligatorio.');
          setContacts(current => [{ id: demoId('CT'), display_name: String(draft.display_name).trim(), phone: draft.phone || '', email: draft.email || '' }, ...current]);
        } else if (modal === 'service') {
          const duration = Number(draft.duration_minutes);
          const bufferBefore = Number(draft.buffer_before_minutes || 0);
          const bufferAfter = Number(draft.buffer_after_minutes || 0);
          if (!String(draft.name || '').trim() || !Number.isInteger(duration) || duration < 5 || duration > 720) throw new Error('Indica un servicio y una duración entera entre 5 y 720 minutos.');
          if (![bufferBefore,bufferAfter].every(value => Number.isInteger(value) && value >= 0 && value <= 240)) throw new Error('Los márgenes deben ser números enteros entre 0 y 240 minutos.');
          const values = { name: String(draft.name).trim(), description: draft.description || '', duration_minutes: duration, buffer_before_minutes: bufferBefore, buffer_after_minutes: bufferAfter };
          if (draft.id) setServices(current => current.map(item => getId(item) === String(draft.id) ? { ...item, ...values } : item));
          else setServices(current => [{ id: demoId('SV'), ...values, active: true }, ...current]);
        } else if (modal === 'service-resources') {
          const serviceId = String(draft.serviceId || '');
          if (!serviceId) throw new Error('No se ha identificado el servicio.');
          if (!draft.allActiveTechnicians && !(draft.resourceIds || []).length) throw new Error('Selecciona al menos un técnico o permite todos los técnicos activos.');
          setServiceEligibility(current => ({...current,[serviceId]:draft.allActiveTechnicians?[]:(draft.resourceIds || [])}));
        } else if (modal === 'resource') {
          const name = String(draft.name || '').trim();
          if (!name) throw new Error('Indica el nombre del recurso.');
          const values = { name, kind: draft.kind || 'technician', description: String(draft.description || '').trim(), active: draft.active !== false };
          if (draft.id) setResources(current => current.map(item => getId(item) === String(draft.id) ? { ...item, ...values } : item));
          else setResources(current => [{ id: demoId('RS'), ...values }, ...current]);
        } else if (modal === 'appointment') {
          const selectedService = services.find(item => getId(item) === String(draft.service_id || '') && item.active !== false);
          const start = new Date(draft.starts_at);
          const duration = Number(selectedService?.duration_minutes);
          if (!selectedService || Number.isNaN(start.getTime()) || start.getTime() <= Date.now() || !Number.isInteger(duration) || duration < 5) throw new Error('Selecciona un servicio activo y una fecha futura válida.');
          const end = new Date(start.getTime() + duration * 60000);
          setAppointments(current => [{ id: demoId('AP'), service_id: getId(selectedService), service_name: selectedService.name, duration_minutes: duration, starts_at: start.toISOString(), ends_at: end.toISOString(), status: 'scheduled', contact_name: 'Cliente de prueba', notes: draft.notes || '' }, ...current]);
        }
        setModal(null); setDraft({});
        notify('Añadido a la vista previa. Solo existe en esta sesión; no se ha enviado al servidor.');
        return;
      }
      if (modal === 'request') {
        await api(config, path('/requests'), { method: 'POST', body: JSON.stringify({ category: draft.category, description: draft.description, urgency: draft.urgency || 'normal' }) });
      } else if (modal === 'contact') {
        await api(config, path('/contacts'), { method: 'POST', body: JSON.stringify({ display_name: draft.display_name, phone: draft.phone || null, email: draft.email || null }) });
      } else if (modal === 'service') {
        const duration = Number(draft.duration_minutes);
        const bufferBefore = Number(draft.buffer_before_minutes || 0);
        const bufferAfter = Number(draft.buffer_after_minutes || 0);
        if (!String(draft.name || '').trim() || !Number.isInteger(duration) || duration < 5 || duration > 720) throw new Error('Indica un servicio y una duración entera entre 5 y 720 minutos.');
        if (![bufferBefore,bufferAfter].every(value => Number.isInteger(value) && value >= 0 && value <= 240)) throw new Error('Los márgenes deben ser números enteros entre 0 y 240 minutos.');
        const payload = { name: String(draft.name).trim(), description: draft.description || null, duration_minutes: duration, buffer_before_minutes: bufferBefore, buffer_after_minutes: bufferAfter };
        if (draft.id) await api(config, path('/services/' + encodeURIComponent(String(draft.id))), { method: 'PATCH', body: JSON.stringify(payload) });
        else await api(config, path('/services'), { method: 'POST', body: JSON.stringify(payload) });
      } else if (modal === 'service-resources') {
        const serviceId = String(draft.serviceId || '');
        const resourceIds = draft.allActiveTechnicians ? [] : (draft.resourceIds || []);
        if (!serviceId) throw new Error('No se ha identificado el servicio.');
        if (!draft.allActiveTechnicians && !resourceIds.length) throw new Error('Selecciona al menos un técnico o permite todos los técnicos activos.');
        await api(config, path('/services/' + encodeURIComponent(serviceId) + '/resources'), {
          method: 'PUT', body: JSON.stringify({ resource_ids: resourceIds }),
        });
      } else if (modal === 'resource') {
        const name = String(draft.name || '').trim();
        if (!name) throw new Error('Indica el nombre del recurso.');
        const payload = { name, kind: draft.kind || 'technician', description: String(draft.description || '').trim() || null };
        if (draft.id) await api(config, path('/resources/' + encodeURIComponent(String(draft.id))), { method: 'PATCH', body: JSON.stringify(payload) });
        else await api(config, path('/resources'), { method: 'POST', body: JSON.stringify(payload) });
      } else if (modal === 'appointment') {
        const selectedService = services.find(item => getId(item) === String(draft.service_id || '') && item.active !== false);
        const start = new Date(draft.starts_at);
        const duration = Number(selectedService?.duration_minutes);
        if (!selectedService || Number.isNaN(start.getTime()) || start.getTime() <= Date.now() || !Number.isInteger(duration) || duration < 5) throw new Error('Selecciona un servicio activo y una fecha futura válida.');
        const end = new Date(start.getTime() + duration * 60000);
        await api(config, path('/appointments'), { method: 'POST', body: JSON.stringify({ service_id: getId(selectedService), service_name: selectedService.name, starts_at: start.toISOString(), ends_at: end.toISOString(), notes: draft.notes || null }) });
      }
      setModal(null); setDraft({}); await loadData(); notify('Cambios guardados correctamente.');
    } catch (e) { notify(e instanceof Error ? e.message : 'No se pudo guardar.', 'error'); }
    finally { setSaving(false); }
  };
  const updateRequest = async (item: RecordItem, status: string) => {
    if (!connected && !demoMode) { notify('La conexión con la API no está disponible. No se ha actualizado la solicitud.', 'error'); return; }
    if (demoMode) {
      setRequests(current => current.map(request => getId(request) === getId(item) ? { ...request, status } : request));
      notify('Estado actualizado en la vista previa. No se ha enviado al servidor.');
      return;
    }
    try {
      await api(config, path('/requests/' + encodeURIComponent(getId(item)) + '/status'), { method: 'PATCH', body: JSON.stringify({ status }) });
      await loadData(); notify('Estado actualizado.');
    } catch (e) { notify(e instanceof Error ? e.message : 'No se pudo actualizar.', 'error'); }
  };

  const addCalendarClosure = async (exceptionDate: string, label: string) => {
    if (!/^\d{4}-\d{2}-\d{2}$/.test(exceptionDate)) { notify('Selecciona una fecha válida.', 'error'); return; }
    if (calendarExceptions.some(item => String(item.exception_date) === exceptionDate)) { notify('Ya existe una excepción para esa fecha.', 'error'); return; }
    if (!connected && !demoMode) { notify('La conexión con la API no está disponible. No se ha guardado el cierre.', 'error'); return; }
    try {
      if (demoMode) {
        setCalendarExceptions(current => [...current, { exception_date: exceptionDate, intervals: [], label: label.trim() || 'Cerrado' }].sort((a,b)=>String(a.exception_date).localeCompare(String(b.exception_date))));
        notify('Cierre añadido a la vista previa. No se ha enviado al servidor.');
        return;
      }
      await api(config, path('/calendar/exceptions'), { method: 'POST', body: JSON.stringify({ exception_date: exceptionDate, label: label.trim() || null }) });
      await loadData();
      notify('Día de cierre guardado.');
    } catch (e) { notify(e instanceof Error ? e.message : 'No se pudo guardar el cierre.', 'error'); }
  };

  const removeCalendarClosure = async (item: RecordItem) => {
    const exceptionDate = String(item.exception_date || '');
    if (!exceptionDate) return;
    if (!connected && !demoMode) { notify('La conexión con la API no está disponible. No se ha eliminado el cierre.', 'error'); return; }
    try {
      if (demoMode) {
        setCalendarExceptions(current => current.filter(entry => String(entry.exception_date) !== exceptionDate));
        notify('Cierre retirado de la vista previa.');
        return;
      }
      await api(config, path('/calendar/exceptions/' + encodeURIComponent(exceptionDate)), { method: 'DELETE' });
      await loadData();
      notify('Día de cierre eliminado.');
    } catch (e) { notify(e instanceof Error ? e.message : 'No se pudo eliminar el cierre.', 'error'); }
  };

  const toggleResource = async (item: RecordItem) => {
    const active = !Boolean(item.active);
    if (!connected && !demoMode) { notify('La conexión con la API no está disponible. No se ha actualizado el recurso.', 'error'); return; }
    if (demoMode) {
      setResources(current => current.map(resource => getId(resource) === getId(item) ? { ...resource, active } : resource));
      notify('Estado actualizado en la vista previa. No se ha enviado al servidor.');
      return;
    }
    try {
      await api(config, path('/resources/' + encodeURIComponent(getId(item))), { method: 'PATCH', body: JSON.stringify({ active }) });
      await loadData();
      notify(active ? 'Recurso activado.' : 'Recurso desactivado.');
    } catch (e) { notify(e instanceof Error ? e.message : 'No se pudo actualizar el recurso.', 'error'); }
  };

  const filteredRequests = useMemo(() => requests.filter(x => {
    const text = [x.id, x.category, x.description, getName(x)].join(' ').toLowerCase();
    return text.includes(query.toLowerCase()) && (requestFilter === 'all' || getStatus(x) === requestFilter);
  }), [requests, query, requestFilter]);
  const filteredContacts = useMemo(() => contacts.filter(x => [getName(x), x.phone, x.email].join(' ').toLowerCase().includes(query.toLowerCase())), [contacts, query]);
  const activeRequests = requests.filter(x => !['resolved', 'cancelled'].includes(getStatus(x))).length;
  const todayCalls = calls.filter(x => getDate(x) && new Date(getDate(x)).toDateString() === new Date().toDateString()).length;
  const pendingAppointments = appointments.filter(x => { const start = new Date(x.starts_at).getTime(); return Number.isFinite(start) && start >= Date.now() && !['cancelled', 'completed'].includes(getStatus(x)); }).length;
  const companyName = profile.company_name || profile.name || (connected ? 'Tu empresa' : 'Empresa de demostración');
  const roleLabels: Record<string,string> = { owner: 'Propietario', admin: 'Administrador', operator: 'Operador', viewer: 'Solo lectura' };
  const accountLabel = connected ? (accountEmail || 'Cuenta conectada') : demoMode ? 'Vista de demostración' : 'Sesión sin conexión';
  const accountRoleLabel = connected ? (roleLabels[currentRole] || 'Miembro') : 'Sin cuenta conectada';
  const accountInitials = accountEmail ? accountEmail.slice(0, 2).toUpperCase() : 'CO';


  return <div className="app-shell">
    <a className="skip-link" href="#main-content">Saltar al contenido</a>
    <aside className={'sidebar ' + (collapsed ? 'sidebar-collapsed ' : '') + (mobileOpen ? 'sidebar-mobile-open' : '')}>
      <div className="brand-row">
        <div className="brand-mark"><AudioLines size={19} strokeWidth={2.2}/></div>
        {!collapsed && <div className="brand-word">client<span>one</span><small>OPERATIONS PLATFORM</small></div>}
        <button className="icon-button sidebar-toggle" onClick={() => setCollapsed(!collapsed)} aria-label={collapsed ? 'Expandir menú' : 'Contraer menú'} aria-expanded={!collapsed} aria-controls="primary-navigation">{collapsed ? <PanelLeftOpen size={17}/> : <PanelLeftClose size={17}/>}</button>
      </div>
      <div className="workspace-switch-wrap" ref={workspaceMenuRef}>
        <button className="workspace-switch" onClick={() => organizations.length > 1 ? setWorkspaceMenuOpen(open => !open) : changePage('settings')} title={organizations.length > 1 ? 'Cambiar de empresa' : 'Abrir configuración de empresa'} aria-label={organizations.length > 1 ? `Empresa activa: ${companyName}. Cambiar de empresa` : `Empresa activa: ${companyName}. Abrir configuración`} aria-haspopup={organizations.length > 1 ? 'menu' : undefined} aria-expanded={organizations.length > 1 ? workspaceMenuOpen : undefined}>
          <div className="workspace-avatar"><Building2 size={16}/></div>
          {!collapsed && <><span><b>{companyName}</b><small>{organizations.length > 1 ? `${organizations.length} empresas disponibles` : 'Empresa activa · Configuración'}</small></span>{organizations.length > 1 ? <ChevronDown size={15}/> : null}</>}
        </button>
        {workspaceMenuOpen && organizations.length > 1 ? <div className="workspace-menu" role="menu" aria-label="Cambiar de empresa">
          <div className="workspace-menu-heading">TUS EMPRESAS</div>
          {organizations.map(organization => <button type="button" role="menuitem" key={organization.id} className={'workspace-menu-item ' + (organization.id === config.tenantId ? 'selected' : '')} onClick={() => switchOrganization(organization)} aria-current={organization.id === config.tenantId ? 'true' : undefined}>
            <span className="workspace-menu-mark"><Building2 size={14}/></span>
            <span className="workspace-menu-copy"><b>{organization.name}</b><small>{({owner:'Propietario',admin:'Administrador',operator:'Operador',viewer:'Solo lectura'} as Record<string,string>)[organization.role] || 'Miembro'}</small></span>
            {organization.id === config.tenantId ? <Check size={15}/> : null}
          </button>)}
          <button type="button" className="workspace-menu-settings" onClick={() => changePage('settings')}><Settings2 size={14}/> Configuración de empresa</button>
        </div> : null}
      </div>
      <nav className="nav-scroll" id="primary-navigation" aria-label="Navegación principal">
        {navigation.map(group => <div className="nav-group" key={group.group}>
          {!collapsed && <div className="nav-caption">{group.group}</div>}
          {group.items.map(item => <button key={item.id} className={'nav-item ' + (page === item.id ? 'active' : '')} onClick={() => changePage(item.id)} title={collapsed ? item.label : undefined} aria-label={collapsed ? item.label : undefined} aria-current={page === item.id ? 'page' : undefined}>
            <item.icon size={18}/>{!collapsed && <><span>{item.label}</span>{item.hint && <em>{item.hint}</em>}{item.id === 'requests' && activeRequests > 0 && <i>{activeRequests}</i>}</>}
          </button>)}
        </div>)}
      </nav>
      <div className="sidebar-bottom">
        <div className={'connection-card ' + (connected ? 'online' : demoMode ? 'demo' : 'offline')}>
          <span className="status-light"/>{!collapsed && <span><b>{connected ? 'API conectada' : demoMode ? 'Modo demostración' : 'API sin conexión'}</b><small>{connected ? 'Datos sincronizados' : demoMode ? 'Datos ilustrativos' : 'Escrituras bloqueadas'}</small></span>}
          {!collapsed && <button className="tiny-icon" onClick={() => connected ? void loadData() : setModal('connect')} aria-label="Conectar o sincronizar">{connected ? <RefreshCw size={14}/> : <ArrowUpRight size={14}/>}</button>}
        </div>
        <button className="profile-button" onClick={() => changePage('settings')} aria-label="Abrir configuración de cuenta">
          <div className="profile-avatar">{accountInitials}</div>{!collapsed && <><span><b>{accountLabel}</b><small>{accountRoleLabel}</small></span><MoreHorizontal size={17}/></>}
        </button>
      </div>
    </aside>

    {mobileOpen && <button className="mobile-scrim" onClick={() => setMobileOpen(false)} aria-label="Cerrar menú"/>}
    <nav className="mobile-bottom-nav" aria-label="Accesos rápidos">
      {([
        { id: 'overview' as Page, label: 'Inicio', icon: LayoutDashboard },
        { id: 'calls' as Page, label: 'Llamadas', icon: Phone },
        { id: 'requests' as Page, label: 'Solicitudes', icon: MessageSquareText },
        { id: 'calendar' as Page, label: 'Agenda', icon: CalendarDays }
      ]).map(item => <button key={item.id} className={page === item.id ? 'active' : ''} onClick={() => changePage(item.id)} aria-current={page === item.id ? 'page' : undefined}>
        <item.icon size={19}/><span>{item.label}</span>
      </button>)}
      <button className={mobileOpen || !['overview','calls','requests','calendar'].includes(page) ? 'active' : ''} onClick={() => { setCollapsed(false); setMobileOpen(true); }} aria-label="Abrir todas las secciones" aria-expanded={mobileOpen} aria-current={!['overview','calls','requests','calendar'].includes(page) ? 'page' : undefined}>
        <MoreHorizontal size={20}/><span>Más</span>
      </button>
    </nav>
    <main className="main-area" id="main-content" tabIndex={-1}>
      <header className="topbar">
        <div className="topbar-left">
          <button className="icon-button mobile-menu" onClick={() => { setCollapsed(false); setMobileOpen(true); }} aria-label="Abrir menú" aria-expanded={mobileOpen}><Menu size={19}/></button>
          <div className="breadcrumbs"><span>Client One</span><ChevronRight size={14}/><b>{titleMap[page]}</b></div>
        </div>
        <div className="topbar-actions">
          <div className={'system-state ' + (connected ? 'online' : demoMode ? 'demo' : 'offline')}><span className="status-light"/>{connected ? 'API conectada' : demoMode ? 'Vista de demostración' : 'API sin conexión'}</div>
          <button className="account-shortcut" onClick={() => changePage('settings')} aria-label="Abrir configuración de cuenta" title="Configuración de cuenta"><span className="top-avatar">CO</span><span>Cuenta</span><ChevronDown size={13}/></button>
        </div>
      </header>

      <div className="content-wrap">
        {sessionExpired ? <div className="alert-banner" role="alert"><AlertCircle size={17}/><span>Tu sesión ha caducado. Por seguridad, la vista de demostración está desactivada y no se pueden realizar cambios. Accede de nuevo para continuar con los datos de tu empresa.</span><button onClick={() => window.location.assign((window.location.pathname.startsWith('/Client-One') ? '/Client-One' : '') + '/auth/')}>Acceder de nuevo</button></div> : !connected && <div className="inline-note"><Sparkles size={15}/><span><b>Vista previa temporal.</b> Los datos son ficticios. Puedes probar altas y cambios; se mantienen solo en la memoria de esta sesión y desaparecen al recargar. Nada se envía al servidor.</span></div>}
        {error && <div className="alert-banner" role="alert"><AlertCircle size={17}/><span>{error}</span><button onClick={() => setModal('connect')}>Revisar conexión</button></div>}
        {loading && <div className="sync-line"><LoaderCircle size={14}/> Sincronizando datos con Client One API…</div>}
        {page === 'overview' && <Overview calls={calls} requests={requests} activeRequests={activeRequests} todayCalls={todayCalls} pendingAppointments={pendingAppointments} companyName={companyName} connected={connected} canOperate={canOperate} profile={profile} services={services} livekitStatus={livekitStatus} onNavigate={changePage} onCreate={() => setModal('request')}/>}
        {page === 'calls' && <Calls calls={calls} query={query} setQuery={setQuery} connected={connected} onLoadCall={async callId => { const response = await api<{item:RecordItem}>(config,path('/calls/'+encodeURIComponent(callId))); return response.item; }}/>}
        {page === 'requests' && <Requests items={filteredRequests} filter={requestFilter} setFilter={setRequestFilter} query={query} setQuery={setQuery} canOperate={canOperate} onCreate={() => {setDraft({urgency:'normal'});setModal('request')}} onUpdate={updateRequest}/>}
        {page === 'whatsapp' && <WhatsAppWorkspace config={config} connected={connected}/>}
        {page === 'calendar' && <Calendar appointments={appointments} exceptions={calendarExceptions} canManage={canManage} canOperate={canOperate} onAddClosure={addCalendarClosure} onRemoveClosure={removeCalendarClosure} onReschedule={async (item,startsAt,endsAt) => { if (!connected && !demoMode) { notify('La conexión con la API no está disponible. No se ha modificado la cita.', 'error'); throw new Error('API no disponible'); } if (demoMode) { setAppointments(current => current.map(appointment => getId(appointment) === getId(item) ? {...appointment,starts_at:startsAt,ends_at:endsAt} : appointment)); notify('Cita reprogramada solo en esta vista previa.'); return; } try { await api(config,path('/appointments/'+encodeURIComponent(getId(item))),{method:'PATCH',body:JSON.stringify({starts_at:startsAt,ends_at:endsAt})}); await loadData(); notify('Cita reprogramada.'); } catch(e) { const message=e instanceof Error?e.message:'No se pudo reprogramar la cita.'; notify(message,'error'); throw new Error(message); } }} onCreate={() => {const available=services.filter(item=>item.active!==false);if(!available.length){notify('Crea un servicio activo antes de programar una cita.','error');setPage('services');return;}setDraft({service_id:getId(available[0]),starts_at:'',notes:''});setModal('appointment')}} onCancel={async (item) => {
          if (!window.confirm('¿Cancelar la cita de '+(item.service_name || 'este servicio')+'?')) return;
          if (!connected && !demoMode) { notify('La conexión con la API no está disponible. No se ha cancelado la cita.', 'error'); return; }
          if (demoMode) { setAppointments(current => current.map(appointment => getId(appointment) === getId(item) ? {...appointment,status:'cancelled'} : appointment)); notify('Cita cancelada solo en esta vista previa.'); return; }
          try { await api(config,path('/appointments/'+encodeURIComponent(getId(item))+'/cancel'),{method:'POST'}); await loadData(); notify('Cita cancelada.'); }
          catch(e) { notify(e instanceof Error ? e.message : 'No se pudo cancelar la cita.', 'error'); }
        }} connected={connected}/>} 
        {page === 'contacts' && <Contacts items={filteredContacts} query={query} setQuery={setQuery} canCreate={canOperate} canManage={canManage} onCreate={() => {setDraft({});setModal('contact')}} onAnonymize={async item => { if (!window.confirm('¿Anonimizar los datos personales de '+getName(item)+'? Se borrarán el teléfono y el correo de la ficha. Las referencias operativas se conservarán.')) return; if (!connected && !demoMode) { notify('La conexión con la API no está disponible. No se han modificado los datos.', 'error'); return; } if (demoMode) { setContacts(current => current.map(contact => getId(contact) === getId(item) ? {...contact,display_name:'Contacto anonimizado',phone:null,email:null} : contact)); notify('Contacto anonimizado solo en esta vista previa.'); return; } try { await api(config,path('/contacts/'+encodeURIComponent(getId(item))),{method:'DELETE'}); await loadData(); notify('Datos personales del contacto anonimizados.'); } catch(e) { notify(e instanceof Error?e.message:'No se pudo anonimizar el contacto.','error'); } }} connected={connected}/>}
        {page === 'assistant' && <Assistant profile={profile} connected={connected} canManage={canManage} canOperate={canOperate} livekitStatus={livekitStatus} config={config} tenantId={config.tenantId} onFinished={() => { void loadData(true); }} onConnect={() => setModal('connect')} onSave={async (values) => {
          if (!connected) { notify('Conecta la API para guardar la configuración.'); return; }
          try { await api(config, path('/profile'), {method:'PATCH', body:JSON.stringify(values)}); await loadData(); notify('Perfil de empresa actualizado.'); }
          catch(e) { notify(e instanceof Error ? e.message : 'No se pudo guardar.', 'error'); }
        }}/>}
        {page === 'services' && <Services items={services} canManage={canManage} onCreate={() => {setDraft({duration_minutes:60,buffer_before_minutes:0,buffer_after_minutes:0});setModal('service')}} onEdit={(item) => {setDraft({id:getId(item),name:item.name,description:item.description || '',duration_minutes:item.duration_minutes,buffer_before_minutes:item.buffer_before_minutes || 0,buffer_after_minutes:item.buffer_after_minutes || 0});setModal('service')}} onEditResources={async (item) => {
          const serviceId = getId(item);
          if (!connected && !demoMode) { notify('La conexión con la API no está disponible.', 'error'); return; }
          if (demoMode) {
            setDraft({serviceId,serviceName:item.name,allActiveTechnicians:true,resourceIds:serviceEligibility[serviceId] || []});
            setModal('service-resources');
            return;
          }
          try {
            const result = await api<any>(config,path('/services/'+encodeURIComponent(serviceId)+'/resources'));
            setDraft({serviceId,serviceName:item.name,allActiveTechnicians:Boolean(result.all_active_technicians),resourceIds:result.eligible_resource_ids || []});
            setModal('service-resources');
          } catch(e) { notify(e instanceof Error ? e.message : 'No se pudo consultar la asignación.', 'error'); }
        }} onToggle={async (item) => {
          const active = item.active === false;
          if (!connected && !demoMode) { notify('La conexión con la API no está disponible. No se ha actualizado el servicio.', 'error'); return; }
          if (demoMode) { setServices(current => current.map(service => getId(service) === getId(item) ? {...service,active} : service)); notify('Estado actualizado solo en esta vista previa.'); return; }
          try { await api(config,path('/services/'+encodeURIComponent(getId(item))),{method:'PATCH',body:JSON.stringify({active})}); await loadData(); notify(active?'Servicio activado.':'Servicio desactivado.'); }
          catch(e) { notify(e instanceof Error ? e.message : 'No se pudo actualizar el servicio.', 'error'); }
        }} connected={connected}/>} 
        {page === 'team' && <Team connected={connected} resources={resources} canManage={canManage} currentRole={currentRole} config={config} onNotify={notify} onCreate={() => {setDraft({kind:'technician',description:''});setModal('resource');}} onEdit={(item: RecordItem) => {setDraft({...item});setModal('resource');}} onToggle={toggleResource}/>} 
        {page === 'automations' && <Automations connected={connected} events={automationEvents} onRefresh={() => { void loadData(true); }}/>}
        {page === 'settings' && <Settings profile={profile} connected={connected} canManage={canManage} config={config} onConnect={() => setModal('connect')} onDisconnect={signOut} onChangePassword={async (currentPassword, newPassword) => {
          const result = await api<{access_token:string;refresh_token:string;expires_in?:number}>(config, '/api/v2/auth/password', {method:'PUT', body:JSON.stringify({current_password:currentPassword,new_password:newPassword})});
          const nextConfig = {...config, token:result.access_token};
          sessionStorage.setItem('co_token', result.access_token);
          sessionStorage.setItem('co_refresh', result.refresh_token);
          if(result.expires_in) sessionStorage.setItem('co_expires_at', String(Date.now()+result.expires_in*1000));
          setConfig(nextConfig);
          setConnected(true);
          notify('Contraseña actualizada y sesión renovada.');
        }} onSave={async (values) => {
          if (!connected) { notify('Conecta la API para guardar cambios.'); return; }
          try { await api(config, path('/profile'), {method:'PATCH', body:JSON.stringify(values)}); await loadData(); notify('Configuración guardada.'); }
          catch(e) { notify(e instanceof Error ? e.message : 'No se pudo guardar.', 'error'); }
        }}/>}
        <footer className="page-footer"><span>CLIENT ONE <i>·</i> OPERATIONS INTELLIGENCE</span><span>Construido para que cada conversación termine en una acción.</span></footer>
      </div>
    </main>

    {modal && <Modal title={modal === 'connect' ? 'Acceso a Client One' : modal === 'request' ? 'Nueva solicitud' : modal === 'contact' ? 'Nuevo contacto' : modal === 'service' ? (draft.id ? 'Editar servicio' : 'Crear servicio') : modal === 'resource' ? (draft.id ? 'Editar recurso' : 'Añadir recurso') : modal === 'service-resources' ? 'Asignación de técnicos' : 'Programar cita'} onClose={() => {setModal(null);setDraft({})}}>
      {modal === 'connect' ? <div className="form-stack">
        <div className="modal-intro"><div className="modal-icon"><ShieldCheck size={20}/></div><div><b>Acceso seguro a tu empresa</b><p>El inicio de sesión, registro y recuperación de cuenta se gestionan desde el portal de acceso.</p></div></div>
        <button type="button" className="primary-button full" onClick={()=>{const prefix=window.location.pathname.startsWith('/Client-One')?'/Client-One':'';window.location.assign(prefix+'/auth/')}}><ShieldCheck size={15}/> Abrir portal de acceso</button>
        <details className="advanced-connection"><summary>Conexión avanzada con token</summary><p>Solo para entornos de desarrollo o administradores. No compartas tu token.</p><Field label="URL de la API"><input value={config.baseUrl} onChange={e=>setConfig({...config,baseUrl:e.target.value})} placeholder="http://127.0.0.1:8000"/></Field><Field label="ID de organización"><input value={config.tenantId} onChange={e=>setConfig({...config,tenantId:e.target.value})} placeholder="UUID de la organización"/></Field><Field label="Token de acceso"><input type="password" value={config.token} onChange={e=>setConfig({...config,token:e.target.value})} placeholder="Token Supabase"/></Field><button type="button" className="secondary-button full" onClick={async()=>{const ok=await loadData();if(ok){setModal(null);notify('Espacio de trabajo conectado.')}}} disabled={loading||!config.tenantId||!config.token}>Conectar con token</button></details>
      </div> : <div className="form-stack">
        {modal === 'request' && <><Field label="Categoría"><input value={draft.category || ''} onChange={e=>setDraft({...draft,category:e.target.value})} placeholder="Ej. Reparación"/></Field><Field label="Descripción"><textarea value={draft.description || ''} onChange={e=>setDraft({...draft,description:e.target.value})} placeholder="Describe qué necesita el cliente…" rows={4}/></Field><Field label="Prioridad"><select value={draft.urgency || 'normal'} onChange={e=>setDraft({...draft,urgency:e.target.value})}><option value="low">Baja</option><option value="normal">Normal</option><option value="high">Alta</option><option value="emergency">Emergencia</option></select></Field></>}
        {modal === 'contact' && <><Field label="Nombre completo"><input value={draft.display_name || ''} onChange={e=>setDraft({...draft,display_name:e.target.value})} placeholder="Nombre y apellidos"/></Field><Field label="Teléfono"><input value={draft.phone || ''} onChange={e=>setDraft({...draft,phone:e.target.value})} placeholder="+34…"/></Field><Field label="Correo electrónico"><input type="email" value={draft.email || ''} onChange={e=>setDraft({...draft,email:e.target.value})} placeholder="cliente@empresa.com"/></Field></>}
        {modal === 'service' && <><Field label="Nombre del servicio"><input value={draft.name || ''} onChange={e=>setDraft({...draft,name:e.target.value})} placeholder="Ej. Mantenimiento preventivo"/></Field><Field label="Descripción"><textarea value={draft.description || ''} onChange={e=>setDraft({...draft,description:e.target.value})} rows={3}/></Field><div className="form-grid"><Field label="Duración (min)"><input type="number" min="5" max="720" value={draft.duration_minutes} onChange={e=>setDraft({...draft,duration_minutes:e.target.value})}/></Field><Field label="Margen antes"><input type="number" min="0" max="240" value={draft.buffer_before_minutes} onChange={e=>setDraft({...draft,buffer_before_minutes:e.target.value})}/></Field><Field label="Margen después"><input type="number" min="0" max="240" value={draft.buffer_after_minutes} onChange={e=>setDraft({...draft,buffer_after_minutes:e.target.value})}/></Field></div></>}
        {modal === 'service-resources' && <><div className="modal-intro"><div className="modal-icon"><Users size={20}/></div><div><b>{draft.serviceName || 'Servicio'}</b><p>Elige quién puede realizar este servicio. La asignación se valida al reservar.</p></div></div><label className="resource-eligibility-toggle"><input type="checkbox" checked={Boolean(draft.allActiveTechnicians)} onChange={e=>setDraft({...draft,allActiveTechnicians:e.target.checked})}/><span><b>Cualquier técnico activo</b><small>Recomendado si todo el equipo puede realizar este servicio.</small></span></label>{!draft.allActiveTechnicians?<div className="resource-eligibility-list">{resources.filter(item=>item.kind==='technician'&&item.active).map(item=><label className="resource-eligibility-option" key={getId(item)}><input type="checkbox" checked={(draft.resourceIds || []).includes(getId(item))} onChange={e=>setDraft({...draft,resourceIds:e.target.checked?[...(draft.resourceIds || []),getId(item)]:(draft.resourceIds || []).filter((id:string)=>id!==getId(item))})}/><span><b>{String(item.name || 'Técnico')}</b><small>{String(item.description || 'Sin especialidad indicada')}</small></span></label>)}{!resources.some(item=>item.kind==='technician'&&item.active)&&<div className="empty-state">No hay técnicos activos. Añádelos en Equipo y recursos antes de limitar la asignación.</div>}</div>:<div className="inline-note"><ShieldCheck size={15}/> El servicio podrá asignarse a cualquier técnico activo que no tenga otra cita en ese horario.</div>}</>}
        {modal === 'resource' && <><Field label="Nombre del recurso"><input value={draft.name || ''} onChange={e=>setDraft({...draft,name:e.target.value})} placeholder="Ej. Técnico de instalaciones"/></Field><Field label="Tipo de recurso"><select value={draft.kind || 'technician'} onChange={e=>setDraft({...draft,kind:e.target.value})}><option value="technician">Técnico</option><option value="room">Sala</option><option value="vehicle">Vehículo</option><option value="equipment">Equipo</option><option value="capacity">Capacidad</option></select></Field><Field label="Descripción"><textarea value={draft.description || ''} onChange={e=>setDraft({...draft,description:e.target.value})} rows={3} placeholder="Especialidad o información útil"/></Field><div className="inline-note"><ShieldCheck size={15}/> Desactivar un recurso no elimina sus citas anteriores ni el historial.</div></>}
        {modal === 'appointment' && <><Field label="Servicio"><select value={draft.service_id || ''} onChange={e=>setDraft({...draft,service_id:e.target.value})}><option value="">Selecciona un servicio</option>{services.filter(item=>item.active!==false).map(item=><option key={getId(item)} value={getId(item)}>{item.name} · {item.duration_minutes} min</option>)}</select></Field>{services.filter(item=>item.active!==false&&getId(item)===String(draft.service_id||'')).map(item=><div className="inline-note" key={getId(item)}><Clock3 size={14}/> Duración {item.duration_minutes} min · preparación {item.buffer_before_minutes||0} min · cierre {item.buffer_after_minutes||0} min. La asignación se hará entre los técnicos elegibles.</div>)}<Field label="Fecha y hora"><input type="datetime-local" value={draft.starts_at || ''} onChange={e=>setDraft({...draft,starts_at:e.target.value})}/></Field><Field label="Notas"><textarea value={draft.notes || ''} onChange={e=>setDraft({...draft,notes:e.target.value})} rows={2}/></Field>{!services.some(item=>item.active!==false)&&<div className="empty-state">No hay servicios activos. Crea uno en el catálogo antes de programar una cita.</div>}</>}
        {!connected && <div className="inline-note"><AlertCircle size={15}/> La acción se guardará solo en esta vista previa y desaparecerá al recargar. No se enviará ningún dato al servidor.</div>}
        <button className="primary-button full" onClick={() => void save()} disabled={saving}><Check size={16}/>{saving ? 'Guardando…' : 'Guardar'}</button>
      </div>}
    </Modal>}
    {toast && <div className={'toast '+(toastKind==='error'?'toast-error':'')} role={toastKind==='error'?'alert':'status'} aria-live={toastKind==='error'?'assertive':'polite'} aria-atomic="true">{toastKind==='error'?<AlertCircle size={17}/>:<CheckCircle2 size={17}/>}<span>{toast}</span></div>}
  </div>;
}

function PageHeading({eyebrow,title,description,action}:{eyebrow:string;title:string;description:string;action?:any}) {
  return <div className="page-heading"><div><div className="eyebrow">{eyebrow}</div><h1>{title}</h1><p>{description}</p></div>{action}</div>;
}
function Button({children,onClick,variant='primary',disabled=false}:{children:any;onClick:()=>void;variant?:'primary'|'secondary'|'quiet';disabled?:boolean}) {
  return <button className={variant==='primary'?'primary-button':variant==='secondary'?'secondary-button':'quiet-button'} onClick={onClick} disabled={disabled}>{children}</button>;
}
function Metric({label,value,delta,icon:Icon,kind='blue'}:{label:string;value:string|number;delta:string;icon:any;kind?:string}) {
  return <div className="metric-card"><div className={'metric-icon '+kind}><Icon size={18}/></div><div className="metric-label">{label}</div><div className="metric-value">{value}</div><div className="metric-foot"><span>{delta}</span></div></div>;
}
function Status({value}:{value:string}) {
  const map:Record<string,[string,string]> = {
    completed:['Completada','green'], active:['Activo','green'], inactive:['Inactivo','muted'], resolved:['Resuelta','green'], scheduled:['Programada','blue'], in_progress:['En curso','blue'],
    waiting:['Pendiente','amber'], missed:['No atendida','red'], cancelled:['Cancelada','muted'], failed:['Fallida','red'],
    low:['Baja','muted'], normal:['Normal','blue'], high:['Alta','amber'], emergency:['Urgente','red']
  };
  const [label,color]=map[value] || [value.replaceAll('_',' '),'muted'];
  return <span className={'status-pill '+color}><i/>{label}</span>;
}
function SearchBox({value,onChange,placeholder='Buscar…'}:{value:string;onChange:(v:string)=>void;placeholder?:string}) {
  return <div className="search-box"><Search size={16}/><input type="search" value={value} onChange={e=>onChange(e.target.value)} placeholder={placeholder} aria-label={placeholder}/>{value && <button type="button" className="search-clear" onClick={()=>onChange('')} aria-label="Limpiar búsqueda" title="Limpiar búsqueda"><X size={14}/></button>}</div>;
}
function Empty({icon:Icon,title,description,action}:{icon:any;title:string;description:string;action?:any}) {
  return <div className="empty-state"><div className="empty-icon"><Icon size={22}/></div><b>{title}</b><p>{description}</p>{action}</div>;
}
function Overview({calls,requests,activeRequests,todayCalls,pendingAppointments,companyName,connected,canOperate,profile,services,livekitStatus,onNavigate,onCreate}:{calls:RecordItem[];requests:RecordItem[];activeRequests:number;todayCalls:number;pendingAppointments:number;companyName:string;connected:boolean;canOperate:boolean;profile:RecordItem;services:RecordItem[];livekitStatus:RecordItem;onNavigate:(p:Page)=>void;onCreate:()=>void}) {
  const recent = [...calls].sort((a,b)=>new Date(getDate(b) || 0).getTime()-new Date(getDate(a)||0).getTime()).slice(0,4);
  const chartDays = Array.from({length:7},(_,index)=>{
    const date = new Date();
    date.setHours(0,0,0,0);
    date.setDate(date.getDate()-((date.getDay()+6)%7)+index);
    const count = calls.filter(call=>{
      const value = getDate(call);
      if(!value)return false;
      const callDate = new Date(value);
      return !Number.isNaN(callDate.getTime()) && callDate.toDateString()===date.toDateString();
    }).length;
    return {date,count};
  });
  const chartPeak = Math.max(1,...chartDays.map(day=>day.count));
  const chartTotal = chartDays.reduce((sum,day)=>sum+day.count,0);
  const chartHasData = chartTotal > 0;
  const chartPoints = chartDays.map((day,index)=>`${Math.round(index*700/6)},${Math.round(165-(day.count/chartPeak)*135)}`).join(' ');
  const chartAreaPath = 'M '+chartPoints.replace(/ /g,' L ')+' L 700 190 L 0 190 Z';
  const chartLabels = [chartPeak,Math.round(chartPeak*.75),Math.round(chartPeak*.5),Math.round(chartPeak*.25),0];
  const hours = profile.opening_hours || {};
  const hoursReady = weekdays.some(([day])=>Array.isArray(hours[day]) && hours[day].some((slot:any)=>/^([01]\d|2[0-3]):[0-5]\d$/.test(String(slot?.start || '')) && /^([01]\d|2[0-3]):[0-5]\d$/.test(String(slot?.end || '')) && slot.end > slot.start));
  const setupSteps = [
    {label:'Completar el perfil de empresa',detail:'Añade el nombre, sector y al menos un dato de contacto público.',done:Boolean(profile.company_name && profile.sector && (profile.public_phone || profile.public_address || profile.public_email || profile.website || profile.service_area)),page:'settings' as Page},
    {label:'Definir la identidad de recepción',detail:'Personaliza el nombre y las instrucciones del agente.',done:Boolean(profile.assistant_name && (profile.greeting || profile.special_instructions)),page:'assistant' as Page},
    {label:'Configurar el horario semanal',detail:'Indica los días y tramos en los que atiende la empresa.',done:hoursReady,page:'assistant' as Page},
    {label:'Añadir al menos un servicio',detail:'Define duración y tiempos de preparación para la agenda.',done:services.some(service=>service.active===true),page:'services' as Page},
    {label:'Verificar la conexión de voz',detail:'Sesión, herramientas y despliegue deben estar comprobados.',done:Boolean(livekitStatus.session_dispatch_ready && livekitStatus.builder_tools_ready_on_api && livekitStatus.builder_cloud_configuration_verified && livekitStatus.deployment_status==='deployed'),page:'assistant' as Page}
  ];
  const completedSteps = setupSteps.filter(step=>step.done).length;
  return <>
    <div className="welcome-strip"><div><div className="eyebrow">VISIÓN GENERAL <span className="live-tag"><i/> {connected?'DATOS EN DIRECTO':'ENTORNO DE PRUEBA'}</span></div><h1>{'Hola, ' + companyName + '.'}</h1><p>Esto es lo que está ocurriendo en tu operación hoy.</p></div><div className="welcome-date"><CalendarDays size={15}/>{new Intl.DateTimeFormat('es-ES',{weekday:'long',day:'numeric',month:'long'}).format(new Date())}</div></div>
    {connected && <section className="panel setup-checklist" aria-labelledby="setup-checklist-title">
      <div className="setup-checklist-header"><div><div className="panel-kicker">PUESTA EN MARCHA</div><h3 id="setup-checklist-title">Prepara tu espacio de trabajo</h3><p>Completa estos pasos para que la recepción pueda operar con información real de tu empresa.</p></div><div className="setup-progress"><b>{completedSteps}/5</b><span>pasos completados</span></div></div>
      <div className="setup-progress-track" role="progressbar" aria-label="Progreso de configuración" aria-valuemin={0} aria-valuemax={5} aria-valuenow={completedSteps}><span style={{width:(completedSteps/5*100)+'%'}}/></div>
      <div className="setup-step-list">{setupSteps.map((step,index)=><button type="button" className={'setup-step '+(step.done?'is-complete':'')} key={step.label} onClick={()=>onNavigate(step.page)}><span className="setup-step-state">{step.done?<CheckCircle2 size={17}/>:<span>{String(index+1).padStart(2,'0')}</span>}</span><span className="setup-step-copy"><b>{step.label}</b><small>{step.detail}</small></span><span className="setup-step-action">{step.done?'Revisar':'Configurar'} <ArrowUpRight size={13}/></span></button>)}</div>
      {!setupSteps[4].done && <div className="setup-voice-note"><AlertCircle size={15}/><span>La configuración de empresa no activa por sí sola el teléfono. La conexión y el despliegue del agente se verifican por separado antes de habilitar llamadas reales.</span></div>}
    </section>}
    <div className="metric-grid">
      <Metric label="Llamadas hoy" value={connected?todayCalls:calls.length} delta={connected?'Actividad registrada':'Muestra de prueba'} icon={Phone}/>
      <Metric label="Solicitudes abiertas" value={activeRequests} delta={connected?'Pendientes de gestión':'Datos ilustrativos'} icon={MessageSquareText} kind="violet"/>
      <Metric label="Citas próximas" value={pendingAppointments} delta={connected?'Agenda sincronizada':'Datos de prueba'} icon={CalendarCheck} kind="teal"/>
      <Metric label="Atención automatizada" value='—' delta='Métricas no conectadas' icon={Zap} kind="amber"/>
    </div>
    <div className="overview-grid">
      <section className="panel performance-panel">
        <div className="panel-heading"><div><div className="panel-kicker">ACTIVIDAD</div><h3>Ritmo de llamadas</h3><p>Volumen de conversaciones durante la semana</p></div><span className="select-chip" aria-label="Periodo mostrado: esta semana">Esta semana</span></div>
        <div className="chart-summary"><b>{chartTotal}</b><span><ArrowUpRight size={14}/> llamadas registradas</span><small>{connected?'esta semana · registros cargados':'muestra ficticia · no son métricas reales'}</small></div>
        {chartHasData ? <div className="chart-area"><div className="chart-y">{chartLabels.map((label,index)=><span key={index}>{label}</span>)}</div><div className="chart-main"><div className="chart-gridlines"><i/><i/><i/><i/><i/></div><svg viewBox="0 0 700 190" preserveAspectRatio="none" role="img" aria-label={'Llamadas registradas por día durante esta semana. Total: '+chartTotal}><defs><linearGradient id="chartFill" x1="0" x2="0" y1="0" y2="1"><stop offset="0%" stopColor="#5D9EFF" stopOpacity=".25"/><stop offset="100%" stopColor="#5D9EFF" stopOpacity="0"/></linearGradient></defs><path d={chartAreaPath} fill="url(#chartFill)"/><polyline points={chartPoints} fill="none" stroke="#78AFFF" strokeWidth="3" vectorEffect="non-scaling-stroke" strokeLinecap="round" strokeLinejoin="round"/>{chartDays.map((day,index)=><circle key={day.date.toISOString()} cx={Math.round(index*700/6)} cy={Math.round(165-(day.count/chartPeak)*135)} r="4" fill="#9fc6ff" stroke="#101a26" strokeWidth="2"/>)}</svg><div className="chart-x">{chartDays.map(day=><span key={day.date.toISOString()}>{new Intl.DateTimeFormat('es-ES',{weekday:'short'}).format(day.date).replace('.','').toUpperCase()}</span>)}</div></div></div> : <div className="chart-empty" role="status">{connected?'Todavía no hay llamadas registradas esta semana.':'La actividad de ejemplo aparecerá aquí.'}</div>}
      </section>
      <section className="panel assistant-panel">
        <div className="panel-heading"><div><div className="panel-kicker">RECEPCIÓN INTELIGENTE</div><h3>Tu recepcionista</h3></div></div>
        <div className="assistant-visual"><div className="assistant-orbit orbit-one"/><div className="assistant-orbit orbit-two"/><div className="assistant-core"><AudioLines size={29}/></div><span className="orbit-dot dot-one"/><span className="orbit-dot dot-two"/><span className="orbit-dot dot-three"/></div>
        <div className="assistant-name"><b>{profile.assistant_name || 'Recepción'}</b><span className="agent-online"><i/> {connected?'API conectada · agente no verificado':'Vista previa'}</span></div>
        <p className="assistant-copy">Atiende conversaciones, identifica necesidades y transforma llamadas en solicitudes y citas.</p>
        <button className="secondary-button full" onClick={()=>onNavigate('assistant')}>Configurar recepcionista <ArrowUpRight size={15}/></button>
      </section>
    </div>
    <div className="lower-grid">
      <section className="panel table-panel"><div className="panel-heading"><div><div className="panel-kicker">ÚLTIMA ACTIVIDAD</div><h3>Conversaciones recientes</h3></div><button className="text-link" onClick={()=>onNavigate('calls')}>Ver todas <ArrowUpRight size={14}/></button></div>
        {recent.length ? <div className="activity-list">{recent.map(call=><div className="activity-row" key={getId(call)}><div className="activity-avatar">{getName(call).split(' ').map((s:string)=>s[0]).slice(0,2).join('')}</div><div className="activity-info"><b>{getName(call)}</b><small>{call.summary || call.phone || 'Conversación recibida'}</small></div><div className="activity-meta"><Status value={getStatus(call)}/><small>{formatDate(getDate(call))}</small></div></div>)}</div> : <Empty icon={Phone} title="Aún no hay llamadas" description="Cuando el agente reciba conversaciones, aparecerán aquí."/>}
      </section>
      <section className="panel attention-panel"><div className="panel-heading"><div><div className="panel-kicker">PRIORIZACIÓN</div><h3>Requiere atención</h3></div><span className="count-badge">{requests.filter(x=>['high','emergency'].includes(x.urgency) && !['resolved','cancelled'].includes(getStatus(x))).length}</span></div>
        {requests.filter(x=>!['resolved','cancelled'].includes(getStatus(x))).slice(0,3).map(r=><div className="attention-item" key={getId(r)}><div className="attention-icon"><AlertCircle size={16}/></div><div><b>{r.category || 'Solicitud pendiente'}</b><p>{r.description || 'Necesita seguimiento del equipo.'}</p><small>{getName(r)} · {formatDate(getDate(r))}</small></div></div>)}
        <button className="text-link attention-link" onClick={()=>onNavigate('requests')}>Revisar solicitudes <ArrowUpRight size={14}/></button>
      </section>
    </div>
    <div className="quick-actions"><div><b>Accesos rápidos</b><span>Continúa con las tareas habituales</span></div>{canOperate?<button onClick={onCreate}><Plus size={16}/> Nueva solicitud</button>:null}<button onClick={()=>onNavigate('calendar')}><CalendarDays size={16}/> Abrir agenda</button><button onClick={()=>onNavigate('contacts')}><Users size={16}/> Ver contactos</button></div>
  </>;
}

function Calls({calls,query,setQuery,connected,onLoadCall}:{calls:RecordItem[];query:string;setQuery:(v:string)=>void;connected:boolean;onLoadCall:(callId:string)=>Promise<RecordItem>}) {
  const [outcomeFilter,setOutcomeFilter]=useState('all');
  const [expandedCallId,setExpandedCallId]=useState<string|null>(null);
  const [callDetails,setCallDetails]=useState<Record<string,RecordItem>>({});
  const [loadingCallId,setLoadingCallId]=useState<string|null>(null);
  const [callDetailErrors,setCallDetailErrors]=useState<Record<string,string>>({});
  const filtered=calls.filter(x=>[getName(x),getPhone(x),x.summary,x.id].join(' ').toLowerCase().includes(query.toLowerCase()) && (outcomeFilter==='all' || getStatus(x)===outcomeFilter));
  const loadDetails=async (call:RecordItem) => {
    const id=getId(call);
    if(callDetails[id]||loadingCallId===id||!connected)return;
    setLoadingCallId(id);
    setCallDetailErrors(current=>({...current,[id]:''}));
    try {
      const detail=await onLoadCall(id);
      setCallDetails(current=>({...current,[id]:detail}));
    } catch(error) {
      setCallDetailErrors(current=>({...current,[id]:error instanceof Error?error.message:'No se pudo cargar el detalle de la llamada.'}));
    } finally {
      setLoadingCallId(current=>current===id?null:current);
    }
  };
  const toggleDetails=(call:RecordItem) => {
    const id=getId(call);
    if(expandedCallId===id){setExpandedCallId(null);return;}
    setExpandedCallId(id);
    void loadDetails(call);
  };
  const activityDescription=(item:RecordItem) => {
    if(!item.description)return '';
    if(typeof item.description==='string')return item.description;
    if(typeof item.description==='object')return Object.entries(item.description).map(([key,value])=>formatAgentResultLabel(key)+': '+formatAgentResultValue(value)).join(' · ');
    return String(item.description);
  };
  return <>
    <PageHeading eyebrow="OPERACIONES / COMUNICACIONES" title="Llamadas" description="Cada conversación, organizada y lista para convertirse en una acción."/>
    <div className="toolbar">
      <SearchBox value={query} onChange={setQuery} placeholder="Buscar por nombre, teléfono o referencia…"/>
      <select className="secondary-button" aria-label="Filtrar llamadas por resultado" value={outcomeFilter} onChange={e=>setOutcomeFilter(e.target.value)}>
        <option value="all">Todos los resultados</option><option value="completed">Completadas</option><option value="missed">No atendidas</option><option value="failed">Fallidas</option>
      </select>
    </div>
    <div className="panel table-panel">
      <div className="table-topline"><span>{filtered.length} conversaciones</span><span>{connected?'Sincronizado con API':'Datos de ejemplo'}</span></div>
      <div className="data-table-wrap">
        <table>
          <thead><tr><th>CONTACTO</th><th>RESUMEN Y ACTIVIDAD</th><th>FECHA</th><th>DURACIÓN</th><th>RESULTADO</th></tr></thead>
          <tbody>
            {filtered.map(call=>{
              const id=getId(call);
              const detail=callDetails[id];
              const expanded=expandedCallId===id;
              const activity=Array.isArray(detail?.activity)?detail.activity:[];
              return <Fragment key={id}>
                <tr>
                  <td><div className="table-person"><div className="mini-avatar">{getName(call).split(' ').map((part:string)=>part[0]).slice(0,2).join('')}</div><span><b>{getName(call)}</b><small>{getPhone(call)||id}</small>{call.contact_id&&<small className="call-contact-linked">Ficha de contacto vinculada</small>}</span></div></td>
                  <td className="summary-cell">
                    <div>{call.summary||'Sin resumen disponible'}</div>
                    {getAgentJobStatusLabel(call)&&<small className={'call-agent-state '+(call.agent_job_status==='running'?'is-running':call.agent_job_status==='ended'?'is-ended':'')}>{getAgentJobStatusLabel(call)}</small>}
                    {Array.isArray(call.activity)&&call.activity.length>0?<small className="call-agent-state">{call.activity.length} acciones registradas</small>:null}
                    <button type="button" className="call-detail-toggle" onClick={()=>void toggleDetails(call)} disabled={!connected||loadingCallId===id} aria-expanded={expanded}>
                      {loadingCallId===id?<LoaderCircle size={13} className="spin"/>:expanded?<ChevronDown size={13}/>:<ArrowDownRight size={13}/>}
                      {loadingCallId===id?'Cargando…':expanded?'Ocultar actividad':connected?'Ver actividad':'Conecta la API para ver actividad'}
                    </button>
                  </td>
                  <td>{formatDate(getDate(call))}</td>
                  <td>{getDurationSeconds(call)!==null?Math.floor((getDurationSeconds(call) as number)/60)+' min '+(getDurationSeconds(call) as number)%60+' s':'—'}</td>
                  <td><Status value={getStatus(call)}/></td>
                </tr>
                {expanded?<tr className="call-detail-row"><td colSpan={5}>
                  <div className="call-detail-panel">
                    <div className="call-detail-heading"><div><span className="eyebrow">TRAZABILIDAD DE CONVERSACIÓN</span><h4>Actividad de la llamada</h4></div><span className="call-detail-count">{detail?activity.length+' acciones':'Detalle'}</span></div>
                    {callDetailErrors[id]?<div className="call-detail-error" role="alert">{callDetailErrors[id]} <button type="button" onClick={()=>{setCallDetails(current=>{const next={...current};delete next[id];return next});void loadDetails(call)}}>Reintentar</button></div>
                    :loadingCallId===id?<div className="call-detail-empty"><LoaderCircle size={15} className="spin"/> Cargando historial operativo…</div>
                    :detail?<><div className="call-detail-summary"><span>Resumen</span><p>{detail.summary||'No se recibió un resumen final para esta conversación.'}</p><small>{detail.started_at?'Inicio: '+formatDate(detail.started_at):''}{detail.ended_at?' · Fin: '+formatDate(detail.ended_at):''}</small></div>
                      {activity.length?<div className="call-detail-activity">{activity.map((item:RecordItem)=><article className="call-detail-event" key={item.kind+':'+item.id}>
                        <span className={'call-activity-mark '+(item.kind==='appointment'?'is-appointment':item.kind==='agent_tool'?'is-tool':'is-request')}>{item.kind==='appointment'?'CITA':item.kind==='agent_tool'?'HERRAMIENTA':'SOLICITUD'}</span>
                        <div className="call-activity-copy"><b>{item.kind==='agent_tool'?formatAgentResultLabel(item.label):item.label}</b>{activityDescription(item)?<p>{activityDescription(item)}</p>:null}
                          <small>{formatDate(item.created_at)} · {formatActivityStatus(item.status)}{item.starts_at?' · Programada: '+formatDate(item.starts_at):''}{item.urgency?' · Prioridad: '+String(item.urgency):''}</small>
                        </div>
                      </article>)}</div>:<div className="call-detail-empty">Esta llamada todavía no tiene solicitudes, citas ni acciones de herramientas registradas.</div>}
                    </>:<div className="call-detail-empty">No se ha podido cargar el detalle.</div>}
                  </div>
                </td></tr>:null}
              </Fragment>;
            })}
          </tbody>
        </table>
      </div>
      {!filtered.length&&<Empty icon={Phone} title="No hay resultados" description="Prueba con otro término de búsqueda."/>}
    </div>
  </>;
}

function Requests({items,filter,setFilter,query,setQuery,canOperate,onCreate,onUpdate}:{items:RecordItem[];filter:string;setFilter:(v:string)=>void;query:string;setQuery:(v:string)=>void;canOperate:boolean;onCreate:()=>void;onUpdate:(x:RecordItem,s:string)=>void}) {
  return <><PageHeading eyebrow="OPERACIONES / TRABAJO" title="Solicitudes" description="El trabajo que nace de cada llamada, con su prioridad y estado bajo control." action={canOperate?<Button onClick={onCreate}><Plus size={16}/> Nueva solicitud</Button>:null}/><div className="toolbar"><SearchBox value={query} onChange={setQuery}/><div className="filter-tabs">{[['all','Todas'],['in_progress','En curso'],['waiting','Pendientes'],['resolved','Resueltas'],['cancelled','Canceladas']].map(([v,l])=><button key={v} type="button" className={filter===v?'selected':''} aria-pressed={filter===v} onClick={()=>setFilter(v)}>{l}</button>)}</div></div><div className="request-grid">{items.map(x=><div className="request-card" key={getId(x)}><div className="request-card-top"><span className="request-id">{getId(x)}</span><Status value={x.urgency || 'normal'}/></div><h3>{x.category || 'Solicitud de servicio'}</h3><p>{x.description}</p><div className="request-card-bottom"><div className="request-owner"><div className="mini-avatar">{getName(x).split(' ').map((s:string)=>s[0]).slice(0,2).join('')}</div><span>{getName(x)}</span></div><div className="request-state"><Status value={getStatus(x)}/>{<select aria-label="Cambiar estado" value={getStatus(x)} disabled={!canOperate} onChange={e=>onUpdate(x,e.target.value)}><option value="in_progress">En curso</option><option value="waiting">Pendiente</option><option value="resolved">Resuelta</option><option value="cancelled">Cancelar</option></select>}</div></div><div className="request-date"><Clock3 size={13}/>{formatDate(getDate(x))}</div></div>)}</div>{!items.length&&<Empty icon={MessageSquareText} title="Todo despejado" description="No hay solicitudes que coincidan con este filtro."/>}</>;
}

function Calendar({appointments,exceptions,canManage,canOperate,onAddClosure,onRemoveClosure,onCreate,onCancel,onReschedule,connected}:{appointments:RecordItem[];exceptions:RecordItem[];canManage:boolean;canOperate:boolean;onAddClosure:(date:string,label:string)=>Promise<void>;onRemoveClosure:(item:RecordItem)=>Promise<void>;onCreate:()=>void;onCancel:(item:RecordItem)=>void;onReschedule:(item:RecordItem,startsAt:string,endsAt:string)=>Promise<void>;connected:boolean}) {
  const [offset,setOffset]=useState(0);
  const [selectedDay,setSelectedDay]=useState<string|null>(null);
  const [reschedulingId,setReschedulingId]=useState<string|null>(null);
  const [rescheduleValue,setRescheduleValue]=useState('');
  const [rescheduleError,setRescheduleError]=useState('');
  const toLocalDateTimeInput=(value:string)=>{const date=new Date(value);if(Number.isNaN(date.getTime()))return '';return new Date(date.getTime()-date.getTimezoneOffset()*60000).toISOString().slice(0,16)};
  const [closureLabel,setClosureLabel]=useState('');
  const [closureDate,setClosureDate]=useState(()=>{const d=new Date();return d.getFullYear()+'-'+String(d.getMonth()+1).padStart(2,'0')+'-'+String(d.getDate()).padStart(2,'0')});
  const days=Array.from({length:7},(_,i)=>{const d=new Date();d.setDate(d.getDate()-((d.getDay()+6)%7)+i+offset*7);return d;});
  const dateKey=(date:Date)=>date.getFullYear()+'-'+String(date.getMonth()+1).padStart(2,'0')+'-'+String(date.getDate()).padStart(2,'0');
  const weekStart=new Date(days[0]); weekStart.setHours(0,0,0,0);
  const weekEnd=new Date(days[6]); weekEnd.setHours(23,59,59,999);
  const sorted=appointments.filter(x=>{const start=new Date(x.starts_at||'').getTime();return Number.isFinite(start)&&start>=weekStart.getTime()&&start<=weekEnd.getTime()&&!['cancelled','completed'].includes(getStatus(x));}).sort((a,b)=>new Date(a.starts_at).getTime()-new Date(b.starts_at).getTime());
  const visibleAppointments=selectedDay?sorted.filter(x=>dateKey(new Date(x.starts_at))===selectedDay):sorted;
  const selectedDate=selectedDay?days.find(day=>dateKey(day)===selectedDay):null;
  return <><PageHeading eyebrow="OPERACIONES / PLANIFICACIÓN" title="Agenda" description="Coordina citas y capacidad del equipo desde un único lugar." action={canOperate?<Button onClick={onCreate}><Plus size={16}/> Nueva cita</Button>:null}/><div className="calendar-toolbar"><div><button className="icon-button" onClick={()=>{setOffset(offset-1);setSelectedDay(null)}} aria-label="Semana anterior" title="Semana anterior"><ChevronLeft size={17}/></button><button className="icon-button" onClick={()=>{setOffset(offset+1);setSelectedDay(null)}} aria-label="Semana siguiente" title="Semana siguiente"><ChevronRight size={17}/></button><b>{new Intl.DateTimeFormat('es-ES',{day:'numeric',month:'short'}).format(days[0])+' — '+new Intl.DateTimeFormat('es-ES',{day:'numeric',month:'short',year:'numeric'}).format(days[6])}</b></div><div className="calendar-toolbar-actions">{offset!==0&&<button type="button" className="calendar-week-reset" onClick={()=>{setOffset(0);setSelectedDay(null)}}>Esta semana</button>}{selectedDay&&<button type="button" className="calendar-week-reset" onClick={()=>setSelectedDay(null)}>Toda la semana</button>}<span className="calendar-legend"><i/> Cita programada</span></div></div><div className="calendar-week">{days.map((d,i)=>{const key=dateKey(d);const count=sorted.filter(x=>dateKey(new Date(x.starts_at))===key).length;return <button type="button" className={'calendar-day '+(d.toDateString()===new Date().toDateString()?'today ':'')+(selectedDay===key?'selected':'')} key={i} onClick={()=>setSelectedDay(selectedDay===key?null:key)} aria-pressed={selectedDay===key} aria-label={new Intl.DateTimeFormat('es-ES',{weekday:'long',day:'numeric',month:'long'}).format(d)+', '+count+' citas'}><small>{new Intl.DateTimeFormat('es-ES',{weekday:'short'}).format(d).toUpperCase()}</small><b>{d.getDate()}</b><span className="calendar-day-count">{count} {count===1?'cita':'citas'}</span></button>})}</div><div className="panel agenda-panel"><div className="panel-heading"><div><div className="panel-kicker">PRÓXIMAS VISITAS</div><h3>{selectedDate?new Intl.DateTimeFormat('es-ES',{weekday:'long',day:'numeric',month:'long'}).format(selectedDate):'Agenda de trabajo'}</h3></div><span className="soft-chip">{visibleAppointments.length} {visibleAppointments.length===1?'cita':'citas'} {selectedDay?'ese día':'esta semana'}</span></div>{visibleAppointments.map(x=><div className="appointment-item" key={getId(x)}><div className="appointment-row"><div className="appointment-time"><b>{new Date(x.starts_at).toLocaleTimeString('es-ES',{hour:'2-digit',minute:'2-digit'})}</b><small>{new Date(x.starts_at).toLocaleDateString('es-ES',{day:'2-digit',month:'short'})}</small></div><div className="appointment-line"/><div className="appointment-info"><b>{x.service_name || x.service?.name || 'Servicio'}</b><small>{getName(x)}{getPhone(x) ? ' · '+getPhone(x) : ''} · {formatDate(x.starts_at)}</small></div><Status value={getStatus(x)}/>{canOperate?<><button type="button" className="appointment-reschedule" onClick={()=>{setReschedulingId(getId(x));setRescheduleValue(toLocalDateTimeInput(x.starts_at));setRescheduleError('')}} aria-label={'Reprogramar cita de '+(x.service_name||'servicio')} title="Reprogramar cita"><CalendarCheck size={14}/></button><button type="button" className="appointment-cancel" onClick={()=>onCancel(x)} aria-label={'Cancelar cita de '+(x.service_name || 'servicio')} title="Cancelar cita"><X size={14}/></button></>:<span className="resource-readonly">Solo lectura</span>}</div>{reschedulingId===getId(x)&&<form className="appointment-reschedule-form" onSubmit={async event=>{event.preventDefault();setRescheduleError('');const start=new Date(rescheduleValue);const oldStart=new Date(x.starts_at).getTime();const oldEnd=new Date(x.ends_at||'').getTime();const duration=oldEnd-oldStart;if(!rescheduleValue||Number.isNaN(start.getTime())||!Number.isFinite(duration)||duration<=0){setRescheduleError('No se puede calcular la duración de esta cita.');return;}try{await onReschedule(x,start.toISOString(),new Date(start.getTime()+duration).toISOString());setReschedulingId(null);setRescheduleValue('');}catch(error){setRescheduleError(error instanceof Error?error.message:'No se pudo reprogramar la cita.');}}}><label><span>Nueva fecha y hora</span><input type="datetime-local" required value={rescheduleValue} onChange={event=>setRescheduleValue(event.target.value)}/></label><div className="appointment-reschedule-actions"><button type="submit" className="appointment-reschedule-save"><Check size={14}/> Guardar cambio</button><button type="button" className="appointment-reschedule-dismiss" onClick={()=>{setReschedulingId(null);setRescheduleError('')}}>Cancelar</button></div>{rescheduleError&&<small className="appointment-reschedule-error" role="alert">{rescheduleError}</small>}</form>}</div>) }{!visibleAppointments.length&&<Empty icon={CalendarDays} title={selectedDay?'Sin citas para este día':'Agenda libre'} description={selectedDay?'No hay citas programadas para la fecha seleccionada. Elige otro día o vuelve a la semana completa.':'Las citas confirmadas aparecerán aquí.'}/>}</div><section className="calendar-exceptions-panel"><div className="calendar-exceptions-heading"><div><span className="eyebrow">DISPONIBILIDAD / EXCEPCIONES</span><h3>Días de cierre</h3><p>Festivos, vacaciones de empresa y días sin servicio. Estos cierres bloquean las nuevas reservas.</p></div><span className="soft-chip">{exceptions.length} fechas</span></div>{canManage?<div className="calendar-closure-form"><label><span>Fecha</span><input type="date" value={closureDate} onChange={e=>setClosureDate(e.target.value)}/></label><label><span>Motivo (opcional)</span><input type="text" maxLength={160} value={closureLabel} onChange={e=>setClosureLabel(e.target.value)} placeholder="Ej. Festivo local"/></label><Button onClick={()=>{void onAddClosure(closureDate,closureLabel);setClosureLabel('')}}><Plus size={14}/> Bloquear día</Button></div>:null}{exceptions.length?<div className="calendar-closure-list">{[...exceptions].sort((a,b)=>String(a.exception_date).localeCompare(String(b.exception_date))).map(item=><div className="calendar-closure-row" key={String(item.exception_date)}><div><b>{new Date(String(item.exception_date)+'T12:00:00').toLocaleDateString('es-ES',{weekday:'long',day:'numeric',month:'long',year:'numeric'})}</b><small>{String(item.label||'Cerrado todo el día')}</small></div>{canManage?<button type="button" className="appointment-cancel" onClick={()=>{if(window.confirm('¿Eliminar el cierre de este día?'))void onRemoveClosure(item)}} aria-label="Eliminar cierre" title="Eliminar cierre"><X size={14}/></button>:<span className="resource-readonly">Solo lectura</span>}</div>)}</div>:<div className="empty-state">No hay días de cierre configurados. La agenda utiliza el horario semanal de la empresa.</div>}</section><div className="inline-note calendar-note"><ShieldCheck size={16}/> {connected?'Las reservas se validan en el servidor contra horario semanal, excepciones y solapamientos.':'Vista previa: los cierres solo se guardan localmente mientras no conectes el backend.'}</div></>;
}

function Contacts({items,query,setQuery,canCreate,canManage,onCreate,onAnonymize,connected}:{items:RecordItem[];query:string;setQuery:(v:string)=>void;canCreate:boolean;canManage:boolean;onCreate:()=>void;onAnonymize:(item:RecordItem)=>void;connected:boolean}) {
  return <><PageHeading eyebrow="RELACIONES / CLIENTES" title="Contactos" description="Una ficha clara de cada persona que se pone en contacto con tu empresa." action={canCreate?<Button onClick={onCreate}><Plus size={16}/> Añadir contacto</Button>:null}/><div className="toolbar"><SearchBox value={query} onChange={setQuery} placeholder="Buscar nombre, teléfono o email…"/><span className="results-count">{items.length} contactos</span></div><div className="contacts-grid">{items.map(x=><div className="contact-card" key={getId(x)}><div className="contact-card-head"><div className="contact-avatar">{getName(x).split(' ').map((s:string)=>s[0]).slice(0,2).join('')}</div></div><b>{getName(x)}</b><small className="contact-reference">{getId(x)}</small><div className="contact-details"><span><Phone size={14}/>{x.phone || 'Sin teléfono'}</span><span><Send size={14}/>{x.email || 'Sin correo'}</span></div><div className="contact-card-foot"><span>{x.source === 'voice_call' ? 'Capturado en llamada' : 'Cliente'}</span>{canManage?<button type="button" className="contact-anonymize-button" onClick={()=>onAnonymize(x)} disabled={x.display_name==='Contacto anonimizado'}>Anonimizar datos</button>:<span className="contact-open">Contacto</span>}</div></div>)}</div>{!items.length&&<Empty icon={Users} title="Todavía no hay contactos" description="Añade un contacto o deja que la recepción inteligente registre el primero."/>}<div className="inline-note"><ShieldCheck size={15}/> {connected?'Los contactos pertenecen exclusivamente a tu organización.':'Datos ilustrativos; conecta la API para gestionar información real.'}</div></>;
}

function Assistant({profile,connected,canManage,canOperate,livekitStatus,config,tenantId,onFinished,onConnect,onSave}:{profile:RecordItem;connected:boolean;canManage:boolean;canOperate:boolean;livekitStatus:RecordItem;config:Config;tenantId:string;onFinished:()=>void;onConnect:()=>void;onSave:(v:RecordItem)=>Promise<void>}) {
  const [tone,setTone]=useState(profile.tone || 'Profesional, cercano y resolutivo');
  const [language,setLanguage]=useState(profile.language || 'es-ES');
  const [phone,setPhone]=useState(profile.public_phone || '');
  const [sector,setSector]=useState(profile.sector || 'Servicios técnicos');
  const [assistantName,setAssistantName]=useState(profile.assistant_name || 'Alex');
  const [greeting,setGreeting]=useState(profile.greeting || '');
  const [specialInstructions,setSpecialInstructions]=useState(profile.special_instructions || '');
  const [afterHoursMessage,setAfterHoursMessage]=useState(profile.after_hours_message || '');
  const [openingHours,setOpeningHours]=useState<Record<string, OpeningInterval[]>>(()=>normalizeOpeningHours(profile.opening_hours));
  const [scheduleConfigured,setScheduleConfigured]=useState(()=>weekdays.every(([day])=>Array.isArray(profile.opening_hours?.[day])));
  const [savingProfile,setSavingProfile]=useState(false);
  const submitProfile=async()=>{
    if(savingProfile)return;
    setSavingProfile(true);
    try { await onSave({sector,tone,language,assistant_name:assistantName.trim(),greeting,special_instructions:specialInstructions,after_hours_message:afterHoursMessage,public_phone:phone||null,...(scheduleConfigured?{opening_hours:openingHours}:{})}); }
    finally { setSavingProfile(false); }
  };
  useEffect(()=>{setTone(profile.tone || 'Profesional, cercano y resolutivo');setLanguage(profile.language || 'es-ES');setPhone(profile.public_phone || '');setSector(profile.sector || 'Servicios técnicos');setAssistantName(profile.assistant_name || 'Alex');setGreeting(profile.greeting || '');setSpecialInstructions(profile.special_instructions || '');setAfterHoursMessage(profile.after_hours_message || '');setOpeningHours(normalizeOpeningHours(profile.opening_hours));setScheduleConfigured(weekdays.every(([day])=>Array.isArray(profile.opening_hours?.[day])));},[profile.updated_at]);
  const updateOpeningInterval=(day:string,index:number,field:keyof OpeningInterval,value:string)=>setOpeningHours(current=>({...current,[day]:current[day].map((slot,i)=>i===index?{...slot,[field]:value}:slot)}));
  const addOpeningInterval=(day:string)=>{setScheduleConfigured(true);setOpeningHours(current=>current[day].length>=2?current:{...current,[day]:[...current[day],{start:current[day].length?'15:00':'09:00',end:current[day].length?'18:00':'14:00'}]});};
  const removeOpeningInterval=(day:string,index:number)=>setOpeningHours(current=>({...current,[day]:current[day].filter((_,i)=>i!==index)}));
  return <><PageHeading eyebrow="INTELIGENCIA / VOZ" title="Recepcionista IA" description="La primera impresión de tu empresa. Configura cómo recibe, entiende y deriva cada conversación."/><div className="assistant-layout"><div className="panel agent-profile-panel"><div className="agent-profile-top"><div className="agent-avatar-large"><AudioLines size={34}/><span/></div><div><div className="agent-status"><i/> {connected?'API CONECTADA · AGENTE NO VERIFICADO':'DEMO · AGENTE NO CONECTADO'}</div><h2>{assistantName || 'Alex'}</h2><p>Recepcionista virtual de {profile.company_name || 'tu empresa'}</p></div></div><div className="agent-capabilities"><div>{livekitStatus.supabase_livekit_persistence_ready?<CheckCircle2 size={16}/>:<AlertCircle size={16}/>} Contexto y llamadas en Supabase</div><div>{livekitStatus.builder_tools_ready_on_api?<CheckCircle2 size={16}/>:<AlertCircle size={16}/>} Herramientas seguras en la API</div><div>{livekitStatus.builder_cloud_configuration_verified?<CheckCircle2 size={16}/>:<AlertCircle size={16}/>} Herramientas conectadas en LiveKit Cloud</div><div>{livekitStatus.deployment_status==='deployed'?<CheckCircle2 size={16}/>:<AlertCircle size={16}/>} Agente desplegado y verificado</div></div><div className="livekit-readiness"><div className="livekit-readiness-title"><b>Conexión técnica</b><span>{connected?'ESTADO DEL BACKEND':'SIN API'}</span></div><div><i className={livekitStatus.supabase_livekit_persistence_ready?'ready':''}/><span>Persistencia de llamadas en Supabase</span><strong>{livekitStatus.supabase_livekit_persistence_ready?'Preparada':'Pendiente'}</strong></div><div><i className={livekitStatus.session_dispatch_ready?'ready':''}/><span>Sesiones de voz</span><strong>{livekitStatus.session_dispatch_ready?'Verificadas':'Bloqueadas'}</strong></div><div><i className={livekitStatus.builder_tools_ready_on_api?'ready':''}/><span>Herramientas Builder en API</span><strong>{livekitStatus.builder_tools_ready_on_api?'Preparadas':'Pendiente de secreto'}</strong></div><div><i className={livekitStatus.builder_cloud_configuration_verified?'ready':''}/><span>Herramientas HTTP en LiveKit Cloud</span><strong>{livekitStatus.builder_cloud_configuration_verified?'Verificadas':'Pendientes'}</strong></div><div><i className={livekitStatus.deployment_status==='deployed'?'ready':''}/><span>Despliegue del agente</span><strong>{livekitStatus.deployment_status==='deployed'?'Verificado':'No desplegado'}</strong></div><small>{livekitStatus.reason || 'La prueba de voz se habilita únicamente cuando la persistencia, el despliegue y todas las herramientas están verificados.'}</small></div>{canOperate?<VoiceTest config={config} tenantId={tenantId} connected={connected} sessionReady={Boolean(livekitStatus.session_dispatch_ready && livekitStatus.builder_tools_ready_on_api && livekitStatus.builder_cloud_configuration_verified && livekitStatus.deployment_status==='deployed')} onFinished={onFinished}/>:<div className="empty-state">Tu rol tiene acceso de solo lectura. No puedes iniciar sesiones de prueba del agente.</div>}<div className="agent-preview-box"><div className="agent-context-icon"><Radio size={18}/></div><b>Contexto dinámico de empresa</b><small>En cada llamada consulta los datos verificados de la empresa: dirección, contacto, zona de servicio, horarios, instrucciones y catálogo activo. Los cambios se aplican en la siguiente consulta de contexto; la voz y el modelo se gestionan en LiveKit.</small></div><button className="secondary-button full" onClick={onConnect}><Radio size={16}/> Configurar API</button></div><div className="panel settings-panel"><div className="panel-heading"><div><div className="panel-kicker">PERSONALIZACIÓN</div><h3>Identidad de recepción</h3><p>El agente adapta su contexto a las reglas de tu empresa.</p></div><Sparkles size={19} className="subtle-icon"/></div><fieldset className="form-stack form-stack-fieldset" disabled={!canManage}><Field label="Sector de actividad"><input value={sector} onChange={e=>setSector(e.target.value)} placeholder="Ej. Climatización"/></Field><Field label="Nombre del recepcionista"><input value={assistantName} maxLength={40} onChange={e=>setAssistantName(e.target.value)} placeholder="Ej. Alex"/></Field>
<Field label="Saludo inicial"><textarea value={greeting} maxLength={240} rows={3} onChange={e=>setGreeting(e.target.value)} placeholder="Hola, gracias por llamar a nuestra empresa. ¿En qué puedo ayudarte?"/></Field>
<Field label="Instrucciones específicas de la empresa"><textarea value={specialInstructions} maxLength={1500} rows={5} onChange={e=>setSpecialInstructions(e.target.value)} placeholder="Ej. Atendemos únicamente en Madrid. Para urgencias, pregunta primero si existe riesgo para personas…"/></Field>
<Field label="Mensaje fuera del horario"><textarea value={afterHoursMessage} maxLength={300} rows={3} onChange={e=>setAfterHoursMessage(e.target.value)} placeholder="Ahora estamos fuera de nuestro horario. Puedo recoger tus datos para que el equipo te contacte…"/></Field>
<small className="muted-copy">Estas instrucciones aportan contexto empresarial. No pueden anular las normas de seguridad ni habilitar acciones que no estén conectadas.</small>{!canManage&&connected?<small className="muted-copy">Tu rol permite consultar esta configuración, pero solo el propietario o un administrador pueden modificarla.</small>:null}<Field label="Estilo de comunicación"><select value={tone} onChange={e=>setTone(e.target.value)}><option>Profesional, cercano y resolutivo</option><option>Formal y corporativo</option><option>Cercano y conversacional</option><option>Directo y conciso</option></select></Field><Field label="Idioma principal"><select value={language} onChange={e=>setLanguage(e.target.value)}><option value="es-ES">Español (España)</option><option value="en-US">English (US)</option><option value="ca-ES">Català</option><option value="eu-ES">Euskara</option><option value="gl-ES">Galego</option></select></Field><Field label="Teléfono público"><input value={phone} onChange={e=>setPhone(e.target.value)} placeholder="+34…"/></Field><div className="inline-note"><ShieldCheck size={15}/> Las acciones sensibles se validan en el servidor. El agente no debe confirmar operaciones que el backend no haya aceptado.</div><div className="hours-editor">
  <div className="hours-editor-heading"><div><b>Horario de atención</b><small>El recepcionista podrá informar cuándo está abierta la empresa.</small></div><span>SEMANA</span></div>
  {weekdays.map(([day,label])=><div className="hours-day" key={day}>
    <b>{label}</b>
    <div className="hours-day-content">
      {openingHours[day].map((slot,index)=><div className="hours-slot" key={index}>
        <input aria-label={label+' hora de inicio tramo '+(index+1)} type="time" value={slot.start} onChange={e=>updateOpeningInterval(day,index,'start',e.target.value)}/>
        <span>—</span>
        <input aria-label={label+' hora de fin tramo '+(index+1)} type="time" value={slot.end} onChange={e=>updateOpeningInterval(day,index,'end',e.target.value)}/>
        <button type="button" className="hours-remove" aria-label={'Eliminar tramo de '+label} onClick={()=>removeOpeningInterval(day,index)}><X size={13}/></button>
      </div>)}
      {openingHours[day].length===0&&<small className="hours-closed">{scheduleConfigured?'Cerrado':'Sin configurar'}</small>}
      <button type="button" className="hours-add" onClick={()=>addOpeningInterval(day)} disabled={openingHours[day].length>=2}><Plus size={12}/> {scheduleConfigured?'Añadir tramo':'Configurar horario'}</button>
    </div>
  </div>)}
  <small className="hours-footnote">Puedes añadir hasta dos tramos por día para separar mañana y tarde. Al configurar el horario, los días sin tramos se guardan como cerrados. Si no tocas este apartado, el horario seguirá sin configurar.</small>
</div>
<Button disabled={savingProfile} onClick={()=>void submitProfile()}>{savingProfile?'Guardando…':'Guardar configuración'} {savingProfile?<LoaderCircle size={15} className="spin"/>:<Check size={15}/>}</Button>{!connected&&<small className="muted-copy">Conecta una sesión válida para guardar cambios.</small>}</fieldset></div></div></>;
}

function Services({items,canManage,onCreate,onEdit,onEditResources,onToggle,connected}:{items:RecordItem[];canManage:boolean;onCreate:()=>void;onEdit:(item:RecordItem)=>void;onEditResources:(item:RecordItem)=>void;onToggle:(item:RecordItem)=>void;connected:boolean}) {
  return <><PageHeading eyebrow="CONFIGURACIÓN / CATÁLOGO" title="Servicios" description="Define qué ofrece tu empresa y cuánto tiempo necesita cada trabajo." action={canManage?<Button onClick={onCreate}><Plus size={16}/> Nuevo servicio</Button>:null}/><div className="service-grid">{items.map(x=><div className="service-card" key={getId(x)}><div className="service-icon"><Wrench size={19}/></div><div className="service-card-top"><span className="service-code">{getId(x)}</span><Status value={x.active===false?'inactive':'active'}/></div><h3>{x.name}</h3><p>{x.description || 'Sin descripción adicional.'}</p><div className="service-stats"><div><Clock3 size={14}/><b>{x.duration_minutes} min</b><small>Duración</small></div><div><ArrowDownRight size={14}/><b>{x.buffer_before_minutes || 0} min</b><small>Preparación</small></div><div><ArrowUpRight size={14}/><b>{x.buffer_after_minutes || 0} min</b><small>Cierre</small></div></div><div className="service-actions">{canManage?<><button type="button" className="secondary-button" onClick={()=>onEdit(x)} aria-label={'Editar '+x.name}>Editar</button><button type="button" className="secondary-button" onClick={()=>onEditResources(x)} aria-label={'Asignar técnicos a '+x.name}>Asignar técnicos</button><button type="button" className="quiet-button" onClick={()=>onToggle(x)}>{x.active===false?'Activar':'Desactivar'}</button></>:<span className="resource-readonly">Solo lectura</span>}</div></div>)}</div>{!items.length&&<Empty icon={Wrench} title="Tu catálogo está vacío" description="Crea servicios para que el agente pueda informar y consultar disponibilidad." action={canManage?<Button onClick={onCreate}><Plus size={15}/> Crear primer servicio</Button>:null}/>}<div className="inline-note"><ShieldCheck size={15}/> La duración y los márgenes se aplican en el cálculo de disponibilidad del backend. {connected?'Catálogo sincronizado.':'Conecta la API para gestionar servicios reales.'}</div></>;
}

function Team({connected,resources,canManage,currentRole,config,onNotify,onCreate,onEdit,onToggle}:{connected:boolean;resources:RecordItem[];canManage:boolean;currentRole:string;config:Config;onNotify:(message:string,kind?:'success'|'error')=>void;onCreate:()=>void;onEdit:(item:RecordItem)=>void;onToggle:(item:RecordItem)=>void}) {
  const [members,setMembers]=useState<RecordItem[]>([]);
  const [membersLoading,setMembersLoading]=useState(false);
  const [membersError,setMembersError]=useState('');
  const [memberBusy,setMemberBusy]=useState('');
  const [memberQuery,setMemberQuery]=useState('');
  const memberLoadSequence=useRef(0);
  const loadMembers=useCallback(async()=>{
    const sequence=++memberLoadSequence.current;
    if(!connected||!canManage){setMembers([]);setMembersError('');setMembersLoading(false);return;}
    setMembersLoading(true);setMembersError('');
    try{const result=await api<{items:RecordItem[]}>(config,orgPath(config.tenantId,'/members'));if(sequence===memberLoadSequence.current)setMembers(rows(result));}
    catch(error){if(sequence===memberLoadSequence.current)setMembersError(error instanceof Error?error.message:'No se pudo cargar el equipo.');}
    finally{if(sequence===memberLoadSequence.current)setMembersLoading(false);}
  },[connected,canManage,config.baseUrl,config.token,config.tenantId]);
  useEffect(()=>{void loadMembers();},[loadMembers]);
  const changeRole=async(member:RecordItem,role:string)=>{
    const id=String(member.user_id||'');if(!id||role===String(member.role||'viewer'))return;
    const roleRank:Record<string,number>={owner:3,admin:2,operator:1,viewer:0};
    const action=role==='owner'?'conceder la propiedad':(roleRank[role]||0)>(roleRank[String(member.role||'viewer')]||0)?'ampliar sus permisos':'reducir sus permisos';
    if(!window.confirm('¿Quieres '+action+' a este miembro? El cambio se aplicará inmediatamente.'))return;
    setMemberBusy(id);
    try{await api(config,orgPath(config.tenantId,'/members/'+encodeURIComponent(id)),{method:'PATCH',body:JSON.stringify({role})});await loadMembers();onNotify('Permisos del miembro actualizados.');}
    catch(error){onNotify(error instanceof Error?error.message:'No se pudo cambiar el rol.','error');}
    finally{setMemberBusy('');}
  };
  const removeMember=async(member:RecordItem)=>{
    const id=String(member.user_id||'');if(!id)return;
    if(!window.confirm('¿Retirar este miembro de la empresa? Perderá el acceso a este espacio de trabajo.'))return;
    setMemberBusy(id);
    try{await api(config,orgPath(config.tenantId,'/members/'+encodeURIComponent(id)),{method:'DELETE'});await loadMembers();onNotify('Acceso retirado de la empresa.');}
    catch(error){onNotify(error instanceof Error?error.message:'No se pudo retirar el acceso.','error');}
    finally{setMemberBusy('');}
  };
  const roleLabels:Record<string,string>={owner:'Propietario',admin:'Administrador',operator:'Operador',viewer:'Solo lectura'};
  const roleDescriptions:Record<string,string>={owner:'Control total y propiedad de la empresa.',admin:'Gestiona configuración, miembros y operaciones.',operator:'Gestiona solicitudes, contactos y citas.',viewer:'Consulta información sin modificarla.'};
  const filteredMembers=members.filter(member=>{const query=memberQuery.trim().toLocaleLowerCase('es-ES');return !query||[member.user_id,member.role,roleLabels[String(member.role||'viewer')]].some(value=>String(value||'').toLocaleLowerCase('es-ES').includes(query));});
  const roleCounts={admins:members.filter(member=>member.role==='admin').length,operators:members.filter(member=>member.role==='operator').length,viewers:members.filter(member=>member.role==='viewer').length,owners:members.filter(member=>member.role==='owner').length};
  const dateLabel=(value:string)=>{const date=new Date(value);return Number.isNaN(date.getTime())?'—':date.toLocaleDateString('es-ES',{day:'2-digit',month:'short',year:'numeric'});};
  const labels:Record<string,string>={technician:'Técnico',room:'Sala',vehicle:'Vehículo',equipment:'Equipo',capacity:'Capacidad'};
  return <><PageHeading eyebrow="EMPRESA / ACCESOS Y CAPACIDAD" title="Equipo" description="Gestiona quién puede entrar en la empresa y los recursos que el motor de reservas puede asignar." action={canManage?<Button onClick={onCreate}><Plus size={15}/> Añadir recurso</Button>:null}/>
  <section className="members-panel panel">
    <div className="panel-heading"><div><div className="panel-kicker">CONTROL DE ACCESO</div><h3>Miembros de la empresa</h3></div><div className="members-heading-actions"><span className="soft-chip">{!connected?'Sin conexión':canManage?members.length+(members.length===1?' miembro':' miembros'):'Acceso restringido'}</span>{canManage?<button type="button" className="quiet-button" onClick={()=>void loadMembers()} disabled={membersLoading}><RefreshCw size={13}/> Actualizar</button>:null}</div></div>{connected&&canManage&&!membersLoading&&!membersError?<div className="member-role-summary"><span><b>{roleCounts.owners}</b> propietarios</span><span><b>{roleCounts.admins}</b> administradores</span><span><b>{roleCounts.operators}</b> operadores</span><span><b>{roleCounts.viewers}</b> solo lectura</span></div>:null}
    {!connected?<div className="empty-state">Conecta una cuenta de empresa para consultar y administrar los miembros reales.</div>:!canManage?<div className="empty-state">Tu rol permite trabajar en las operaciones, pero solo los propietarios y administradores pueden consultar y gestionar los accesos.</div>:membersLoading?<div className="members-loading"><LoaderCircle size={16}/> Cargando miembros y permisos…</div>:membersError?<div className="members-error"><AlertCircle size={15}/><span>{membersError}</span><button type="button" className="quiet-button" onClick={()=>void loadMembers()}>Reintentar</button></div>:members.length===0?<div className="empty-state">No se han encontrado miembros en esta empresa.</div>:<><div className="member-search"><Search size={14}/><input value={memberQuery} onChange={event=>setMemberQuery(event.target.value)} placeholder="Buscar por identificador o rol" aria-label="Buscar miembros"/>{memberQuery&&<button type="button" onClick={()=>setMemberQuery('')} aria-label="Limpiar búsqueda"><X size={13}/></button>}</div>{filteredMembers.length===0?<div className="empty-state">No hay miembros que coincidan con la búsqueda.</div>:<div className="members-list">{filteredMembers.map(member=>{const role=String(member.role||'viewer');const id=String(member.user_id||'');const protectedOwner=(role==='owner'&&currentRole!=='owner')||Boolean(member.is_current_user);return <article className="member-row" key={id}><div className="member-avatar"><Users size={16}/></div><div className="member-identity"><b>{member.is_current_user?'Tu cuenta':'Miembro de la empresa'}</b><code title={id}>{id}</code><small>En la empresa desde {dateLabel(String(member.created_at||''))}</small></div><div className="member-role"><label htmlFor={'member-role-'+id}>Rol</label><select id={'member-role-'+id} title={roleDescriptions[role]} value={role} disabled={Boolean(memberBusy)||protectedOwner} onChange={event=>void changeRole(member,event.target.value)}>{(currentRole==='owner'?['owner','admin','operator','viewer']:['admin','operator','viewer']).map(value=><option key={value} value={value}>{roleLabels[value]}</option>)}</select><small>{roleDescriptions[role]}</small></div><button type="button" className="member-remove" disabled={Boolean(memberBusy)||protectedOwner} onClick={()=>void removeMember(member)} title={member.is_current_user?'No puedes modificar tu propia cuenta':protectedOwner?'Solo el propietario puede modificar otro propietario':'Retirar acceso'} aria-label="Retirar acceso al miembro">{memberBusy===id?<LoaderCircle size={15}/>:<X size={15}/>}</button></article>})}</div>}</>}
    <div className="members-footnote"><ShieldCheck size={14}/> Los cambios de rol se aplican mediante Supabase RLS. El último propietario no puede ser eliminado ni degradado. Se muestra el identificador interno porque el esquema todavía no dispone de un directorio compartido de nombres y correos. Las invitaciones por correo requieren configurar el servicio seguro de invitación y verificación; no se simulan invitaciones.</div>
  </section>
  <div className="team-resource-heading"><div><div className="panel-kicker">PLANIFICACIÓN</div><h3>Recursos operativos</h3></div><span className="soft-chip">{resources.length} recursos</span></div><div className="resource-summary"><div><Users size={18}/><span><b>{resources.filter(item=>item.active&&item.kind==='technician').length} técnicos activos</b><small>{resources.length} recursos registrados · asignación automática en las citas</small></span></div><Status value={connected?'active':'waiting'}/></div>{!connected?<div className="empty-state">Conecta tu espacio de trabajo para administrar los recursos. En vista previa puedes probar los cambios localmente.</div>:resources.length===0?<div className="empty-state"><b>Aún no hay recursos.</b><p>Añade técnicos activos para que el calendario pueda asignar las citas a una persona concreta. Si no existe un equipo activo, el sistema usa capacidad general.</p>{canManage?<Button onClick={onCreate}><Plus size={15}/> Añadir primer recurso</Button>:null}</div>:<div className="resource-grid">{resources.map(item=><article className="resource-card" key={getId(item)}><div className="resource-card-top"><span className="resource-kind">{labels[String(item.kind)]||String(item.kind)}</span><Status value={item.active?'active':'inactive'}/></div><h3>{String(item.name||'Recurso')}</h3>{item.description?<p>{String(item.description)}</p>:<p className="resource-empty-description">Sin descripción adicional.</p>}<div className="resource-card-actions">{canManage?<><Button variant="secondary" onClick={()=>onEdit(item)}>Editar</Button><Button variant="quiet" onClick={()=>onToggle(item)}>{item.active?'Desactivar':'Activar'}</Button></>:<span className="resource-readonly">Solo lectura</span>}</div></article>)}</div>}<div className="inline-note"><ShieldCheck size={15}/> Los técnicos se registran como recursos de planificación, no como usuarios con acceso. La desactivación conserva citas e historial; los turnos, vacaciones y desplazamientos individuales aún no están modelados.</div></>;
}
function Automations({connected,events,onRefresh}:{connected:boolean;events:RecordItem[];onRefresh:()=>void}) {
  const [eventQuery,setEventQuery]=useState('');
  const [eventStatus,setEventStatus]=useState('all');
  const pendingCount = events.filter(event => ['pending','processing'].includes(String(event.status || 'pending'))).length;
  const deliveredCount = events.filter(event => event.status === 'delivered').length;
  const failedCount = events.filter(event => event.status === 'failed').length;
  const items=[['Solicitud creada','service_request.created','Envía la nueva solicitud al sistema de operaciones.'],['Cita confirmada','appointment.created','Notifica al equipo cuando se reserva una visita.'],['Cita modificada','appointment.rescheduled','Mantiene sincronizada la planificación.'],['Llamada finalizada','call.completed','Distribuye el resultado de la conversación.']];
  const statusLabel=(value:string)=>value==='delivered'?'Entregado':value==='processing'?'Procesando':value==='failed'?'Fallido':'Pendiente';
  const dateLabel=(value:string)=>{const date=new Date(value);return Number.isNaN(date.getTime())?'—':date.toLocaleString('es-ES',{dateStyle:'short',timeStyle:'short'});};
  const filteredEvents=events.filter(event=>{
    const status=String(event.status||'pending');
    if(eventStatus!=='all' && status!==eventStatus)return false;
    const query=eventQuery.trim().toLocaleLowerCase('es-ES');
    if(!query)return true;
    return [event.event_type,event.id,event.status,event.last_error].some(value=>String(value||'').toLocaleLowerCase('es-ES').includes(query));
  });
  const exportEvents=()=>{
    const columns=['id','event_type','status','attempts','created_at','last_error'];
    const cell=(value:unknown)=>{
      let text=String(value??'').replace(/[\r\n]+/g,' ').trim();
      // Spreadsheet apps may evaluate formulas after leading whitespace/control characters.
      // Prefix an apostrophe when the first meaningful character is a formula marker.
      if(/^[\s\u0000-\u001f]*[=+\-@]/.test(text))text="'"+text;
      return '"'+text.replace(/"/g,'""')+'"';
    };
    const csv=[columns.join(';'),...filteredEvents.map(event=>columns.map(column=>cell(event[column])).join(';'))].join('\r\n');
    const blob=new Blob(['\uFEFF',csv],{type:'text/csv;charset=utf-8'});
    const url=URL.createObjectURL(blob);
    const link=document.createElement('a');
    link.href=url;
    link.download='client-one-automatizaciones.csv';
    link.click();
    window.setTimeout(()=>URL.revokeObjectURL(url),1000);
  };
  return <><PageHeading eyebrow="INTELIGENCIA / FLUJOS" title="Automatizaciones" description="Conecta los eventos de recepción con las herramientas que utiliza tu empresa."/><div className="automation-summary"><div><Workflow size={19}/><span><b>Motor de eventos</b><small>Outbox transaccional con reintentos, leases y protección frente a duplicados.</small></span></div><Status value={connected ? "waiting" : "inactive"}/></div><div className="automation-list">{items.map((x,i)=><div className="automation-row" key={x[1]}><div className="automation-number">0{i+1}</div><div className="automation-content"><b>{x[0]}</b><code>{x[1]}</code><p>{x[2]}</p></div><span className="automation-type">EVENTO</span></div>)}</div><section className="automation-history"><div className="automation-history-heading"><div><span className="eyebrow">REGISTRO · ÚLTIMOS 50</span><h3>Actividad reciente</h3></div><div className="automation-history-tools"><span className="automation-history-count" title="Eventos cargados">{events.length}</span><button type="button" className="automation-refresh" onClick={onRefresh} disabled={!connected} aria-label="Actualizar actividad" title="Actualizar actividad"><RefreshCw size={13}/></button></div></div>{connected?<div className="automation-metrics"><div><span>Entregados</span><b className="delivered">{deliveredCount}</b></div><div><span>En cola / proceso</span><b className="pending">{pendingCount}</b></div><div><span>Fallidos</span><b className="failed">{failedCount}</b></div></div>:null}{!connected?<div className="empty-state">Conecta tu espacio de trabajo para consultar el historial real de eventos.</div>:events.length===0?<div className="empty-state">Todavía no se han generado eventos de automatización.</div>:<><div className="automation-filters"><label className="automation-search"><Search size={14}/><input aria-label="Buscar eventos" value={eventQuery} onChange={event=>setEventQuery(event.target.value)} placeholder="Buscar por evento, ID o error…"/>{eventQuery&&<button type="button" onClick={()=>setEventQuery('')} aria-label="Limpiar búsqueda"><X size={13}/></button>}</label><label className="automation-status-filter"><span>Estado</span><select aria-label="Filtrar por estado" value={eventStatus} onChange={event=>setEventStatus(event.target.value)}><option value="all">Todos</option><option value="pending">Pendiente</option><option value="processing">Procesando</option><option value="delivered">Entregado</option><option value="failed">Fallido</option></select></label><div className="automation-filter-actions"><span className="automation-filter-result">{filteredEvents.length} de {events.length}</span><button type="button" className="automation-export" onClick={exportEvents} disabled={!filteredEvents.length} title="Exportar los eventos filtrados a CSV"><Download size={13}/> CSV</button></div></div>{filteredEvents.length===0?<div className="empty-state automation-no-results">No hay eventos que coincidan con esos filtros. Prueba otra búsqueda o cambia el estado.</div>:<div className="automation-event-list">{filteredEvents.map(event=><div className="automation-event-row" key={event.id}><div className="automation-event-main"><b>{String(event.event_type||'Evento')}</b><small>{dateLabel(String(event.created_at||''))} · {Number(event.attempts||0)} intento(s)</small>{event.last_error?<code>{String(event.last_error)}</code>:null}</div><span className={'automation-event-status '+String(event.status||'pending')}>{statusLabel(String(event.status||'pending'))}</span></div>)}</div>}</>}</section><div className="feature-banner compact"><div className="feature-banner-icon"><Zap size={20}/></div><div><b>Conectores externos</b><p>El worker webhook firmado está implementado. La entrega real se activará cuando se configuren sus credenciales y un destino HTTPS.</p></div></div><div className="inline-note"><ShieldCheck size={15}/> {connected?'El historial muestra el estado real de la outbox PostgreSQL.':'Vista informativa; no se están enviando eventos desde este modo.'}</div></>;
}
function Settings({profile,connected,canManage,config,onConnect,onDisconnect,onChangePassword,onSave}:{profile:RecordItem;connected:boolean;canManage:boolean;config:Config;onConnect:()=>void;onDisconnect:()=>void;onChangePassword:(currentPassword:string,newPassword:string)=>Promise<void>;onSave:(v:RecordItem)=>Promise<void>}) {
  const [sector,setSector]=useState(profile.sector || '');
  const [currentPassword,setCurrentPassword]=useState('');
  const [newPassword,setNewPassword]=useState('');
  const [confirmPassword,setConfirmPassword]=useState('');
  const [savingPassword,setSavingPassword]=useState(false);
  const submitPassword=async()=>{
    if(savingPassword)return;
    if(!currentPassword || newPassword.length<12 || newPassword!==confirmPassword)return;
    setSavingPassword(true);
    try { await onChangePassword(currentPassword,newPassword); setCurrentPassword('');setNewPassword('');setConfirmPassword(''); }
    finally { setSavingPassword(false); }
  };
  const [timezone,setTimezone]=useState(profile.timezone || 'Europe/Madrid');
  const [phone,setPhone]=useState(profile.public_phone || '');
  const [address,setAddress]=useState(profile.public_address || '');
  const [email,setEmail]=useState(profile.public_email || '');
  const [website,setWebsite]=useState(profile.website || '');
  const [serviceArea,setServiceArea]=useState(profile.service_area || '');
  const [savingProfile,setSavingProfile]=useState(false);
  const submitProfile=async()=>{
    if(savingProfile)return;
    setSavingProfile(true);
    try { await onSave({sector,timezone,public_phone:phone||null,public_address:address,public_email:email,website,service_area:serviceArea}); }
    finally { setSavingProfile(false); }
  };
  useEffect(()=>{setSector(profile.sector || '');setTimezone(profile.timezone || 'Europe/Madrid');setPhone(profile.public_phone || '');setAddress(profile.public_address || '');setEmail(profile.public_email || '');setWebsite(profile.website || '');setServiceArea(profile.service_area || '');},[profile.updated_at]);
  return <><PageHeading eyebrow="EMPRESA / PREFERENCIAS" title="Configuración" description="Administra la identidad, los datos de operación y la conexión de tu espacio."/><div className="settings-layout"><nav className="settings-nav" aria-label="Secciones de configuración"><a className="settings-nav-item selected" href="#settings-company"><Building2 size={17}/> Perfil de empresa</a><a className="settings-nav-item" href="#settings-security"><ShieldCheck size={17}/> Seguridad de la cuenta</a><a className="settings-nav-item" href="#settings-billing"><CheckCircle2 size={17}/> Suscripción y cancelación</a><a className="settings-nav-item" href="#settings-access"><Radio size={17}/> Conexión y acceso</a></nav><div className="settings-main"><section id="settings-company" className="panel settings-panel" tabIndex={-1}><div className="panel-heading"><div><h3>Perfil de empresa</h3><p>Información que utiliza tu recepcionista para atender correctamente.</p></div></div><fieldset className="form-stack form-stack-fieldset" disabled={!canManage}><Field label="Sector"><input value={sector} onChange={e=>setSector(e.target.value)} placeholder="Actividad de la empresa"/></Field><Field label="Teléfono público"><input value={phone} onChange={e=>setPhone(e.target.value)} placeholder="+34…"/></Field><Field label="Dirección pública"><input value={address} maxLength={240} onChange={e=>setAddress(e.target.value)} placeholder="Calle, número, ciudad"/></Field><Field label="Correo público"><input type="email" value={email} maxLength={254} onChange={e=>setEmail(e.target.value)} placeholder="contacto@empresa.es"/></Field><Field label="Web corporativa"><input type="url" value={website} maxLength={240} onChange={e=>setWebsite(e.target.value)} placeholder="https://www.empresa.es"/></Field><Field label="Zona de servicio"><textarea value={serviceArea} maxLength={500} rows={3} onChange={e=>setServiceArea(e.target.value)} placeholder="Municipios, provincias o radio de desplazamiento atendido"/></Field><Field label="Zona horaria"><select value={timezone} onChange={e=>setTimezone(e.target.value)}><option value="Europe/Madrid">Europe/Madrid</option><option value="Atlantic/Canary">Atlantic/Canary</option><option value="Europe/London">Europe/London</option></select></Field><Button disabled={!canManage || savingProfile} onClick={()=>void submitProfile()}>{savingProfile?'Guardando…':'Guardar perfil'} {savingProfile?<LoaderCircle size={15} className="spin"/>:<Check size={15}/>}</Button>{!canManage&&connected?<small className="muted-copy">Tu rol permite consultar el perfil, pero solo el propietario o un administrador pueden modificarlo.</small>:null}</fieldset></section><section id="settings-security" className="panel settings-panel" tabIndex={-1}><div className="panel-heading"><div><h3>Seguridad de la cuenta</h3><p>Cambia tu contraseña y protege el acceso al espacio.</p></div><Status value={connected?'completed':'waiting'}/></div><div className="form-stack"><Field label="Contraseña actual"><input type="password" autoComplete="current-password" value={currentPassword} onChange={e=>setCurrentPassword(e.target.value)} maxLength={1024} disabled={!connected}/></Field><Field label="Nueva contraseña"><input type="password" autoComplete="new-password" value={newPassword} onChange={e=>setNewPassword(e.target.value)} minLength={12} maxLength={1024} disabled={!connected}/></Field><Field label="Repite la nueva contraseña"><input type="password" autoComplete="new-password" value={confirmPassword} onChange={e=>setConfirmPassword(e.target.value)} minLength={12} maxLength={1024} disabled={!connected}/></Field><p className="field-hint">Usa al menos 12 caracteres. Al cambiarla, se cerrarán las demás sesiones activas.</p><Button disabled={!connected || savingPassword || !currentPassword || newPassword.length<12 || newPassword!==confirmPassword} onClick={()=>void submitPassword()}>{savingPassword?'Actualizando…':'Actualizar contraseña'} {savingPassword?<LoaderCircle size={15} className="spin"/>:<ShieldCheck size={15}/>}</Button></div></section><section id="settings-billing" className="panel settings-panel" tabIndex={-1}><div className="panel-heading"><div><h3>Suscripción y cancelación</h3><p>Tu empresa debe poder dejar Client One sin llamadas, correos ni trámites innecesarios.</p></div><Status value="waiting"/></div><div className="inline-note"><ShieldCheck size={15}/> Todavía no hay checkout, cobros ni suscripciones activas. No se te está cobrando nada y no existe una suscripción que tengas que cancelar desde esta cuenta.</div><div className="connection-detail"><span>Cómo se cancelará</span><b>Desde este panel, con una acción clara y una confirmación.</b></div><div className="connection-detail"><span>Renovaciones</span><b>La cancelación impedirá el siguiente cobro; no habrá renovaciones ocultas.</b></div><div className="connection-detail"><span>Acceso tras cancelar</span><b>Se mantendrá hasta el final del periodo ya pagado.</b></div><div className="connection-detail"><span>Ayuda</span><b>No será obligatorio contactar con soporte ni explicar el motivo.</b></div><p className="field-hint">Cuando se active la facturación, aquí aparecerán el plan contratado, el precio, la próxima fecha de renovación y el botón para cancelar. La cancelación de la suscripción será independiente de eliminar la cuenta o solicitar la eliminación de datos.</p></section><section id="settings-access" className="panel settings-panel" tabIndex={-1}><div className="panel-heading"><div><h3>Conexión con Client One API</h3><p>Estado del backend y espacio activo.</p></div><Status value={connected?'completed':'waiting'}/></div><div className="connection-detail"><span>URL de API</span><b>{config.baseUrl}</b></div><div className="connection-detail"><span>Organización</span><b>{config.tenantId || 'No seleccionada'}</b></div><div className="connection-detail"><span>Autenticación</span><b>{connected?'Sesión válida':'Sin conectar'}</b></div><div className="settings-actions"><Button variant="secondary" onClick={onConnect}>Configurar conexión</Button>{connected&&<button className="danger-button" onClick={onDisconnect}><LogOut size={15}/> Cerrar sesión</button>}</div></section></div></div></>;
}

function Field({label,children}:{label:string;children:any}) { return <label className="field"><span>{label}</span>{children}</label>; }
function Modal({title,children,onClose}:{title:string;children:any;onClose:()=>void}) {
  const dialogRef = useRef<HTMLDivElement | null>(null);
  const onCloseRef = useRef(onClose);
  onCloseRef.current = onClose;
  useEffect(() => {
    const previousFocus = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    const dialog = dialogRef.current;
    const focusable = () => dialog?.querySelectorAll<HTMLElement>('button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), a[href], [tabindex]:not([tabindex="-1"])');
    const firstField = dialog?.querySelector<HTMLElement>('input:not([disabled]), select:not([disabled]), textarea:not([disabled])');
    (firstField || focusable()?.[0] || dialog)?.focus();
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') { event.preventDefault(); onCloseRef.current(); return; }
      if (event.key !== 'Tab') return;
      const items = Array.from(focusable() || []);
      if (!items.length) { event.preventDefault(); dialog?.focus(); return; }
      const first = items[0], last = items[items.length - 1];
      if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last.focus(); }
      else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first.focus(); }
    };
    document.addEventListener('keydown', onKeyDown);
    return () => { document.removeEventListener('keydown', onKeyDown); document.body.style.overflow = previousOverflow; previousFocus?.focus(); };
  }, []);
  return <div className="modal-backdrop" onMouseDown={e=>{if(e.target===e.currentTarget)onClose()}}><div ref={dialogRef} className="modal-card" role="dialog" aria-modal="true" aria-labelledby="client-one-modal-title" tabIndex={-1}><div className="modal-heading"><div><div className="eyebrow">CLIENT ONE / WORKSPACE</div><h2 id="client-one-modal-title">{title}</h2></div><button className="icon-button" onClick={onClose} aria-label="Cerrar ventana"><X size={18}/></button></div>{children}</div></div>;
}

export default App;
