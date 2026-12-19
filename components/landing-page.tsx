'use client';

import dynamic from 'next/dynamic';
import { motion, useInView, useReducedMotion } from 'framer-motion';
import { ArrowDown, ArrowRight, AudioLines, CalendarCheck, Check, ChevronRight, Command, Headphones, Layers3, MessageSquareText, Network, PhoneCall, Send, ShieldCheck, Workflow, Zap } from 'lucide-react';
import { useEffect, useRef, useState, type CSSProperties, type FormEvent, type ReactNode } from 'react';
import type { LucideIcon } from 'lucide-react';
import type { Variants } from 'framer-motion';

const HeroOrb = dynamic(() => import('./hero-orb'), { ssr: false, loading: () => <div className="hero-orb-fallback" /> });

const fadeUp: Variants = { hidden: { opacity: 0, y: 22 }, visible: { opacity: 1, y: 0, transition: { duration: 0.7, ease: [0.2, 0.7, 0.2, 1] } } };

function MagneticLink({ href, className, children }: { href: string; className: string; children: ReactNode }) {
  const linkRef = useRef<HTMLAnchorElement>(null);
  return <a ref={linkRef} href={href} className={className}
    onPointerMove={event => {
      if (event.pointerType === 'touch' || !linkRef.current) return;
      const rect = event.currentTarget.getBoundingClientRect();
      const x = (event.clientX - rect.left - rect.width / 2) * 0.075;
      const y = (event.clientY - rect.top - rect.height / 2) * 0.075;
      linkRef.current.style.transform = `translate3d(${Math.max(-4, Math.min(4, x))}px,${Math.max(-4, Math.min(4, y))}px,0)`;
    }}
    onPointerLeave={() => { if (linkRef.current) linkRef.current.style.transform = ''; }}>
    {children}
  </a>;
}

function Reveal({ children, className = '' }: { children: ReactNode; className?: string }) {
  const reduce = useReducedMotion();
  return <motion.div className={className} variants={reduce ? undefined : fadeUp} initial={reduce ? false : 'hidden'} whileInView="visible" viewport={{ once: true, amount: 0.16 }}>{children}</motion.div>;
}

function FeatureCard({ icon: Icon, eyebrow, title, copy, className = '', visual }: { icon: LucideIcon; eyebrow: string; title: string; copy: string; className?: string; visual?: React.ReactNode }) {
  return (
    <article className={`feature-card ${className}`} style={{ '--mx': '50%', '--my': '50%' } as CSSProperties}
      onPointerMove={event => { if (event.pointerType === 'touch') return; const r = event.currentTarget.getBoundingClientRect(); event.currentTarget.style.setProperty('--mx', `${event.clientX-r.left}px`); event.currentTarget.style.setProperty('--my', `${event.clientY-r.top}px`); }}>
      <div className="feature-icon"><Icon size={18} /></div>
      <div className="eyebrow" style={{ marginTop: 21, fontSize: 7 }}>{eyebrow}</div>
      <h3>{title}</h3><p>{copy}</p>{visual}
    </article>
  );
}

function Metrics() {
  const ref = useRef<HTMLDivElement>(null);
  const visible = useInView(ref, { once: true, amount: 0.45 });
  const reduce = useReducedMotion();
  const items = [{ value: '01', label: 'Recepción inteligente y conversación' }, { value: '02', label: 'Contexto propio de cada empresa' }, { value: '03', label: 'Validación antes de cada acción' }, { value: '04', label: 'Operaciones conectadas en un espacio' }];
  return <div className="metric-section"><div className="landing-container"><div className="metric-grid" ref={ref}>{items.map((item, index) => <motion.div className="metric" key={item.value + item.label} initial={reduce ? false : { opacity: 0, y: 18 }} animate={reduce ? { opacity: 1 } : visible ? { opacity: 1, y: 0 } : {}} transition={{ delay: reduce ? 0 : index * 0.12, duration: reduce ? 0 : 0.55 }}><strong>{item.value}</strong><span>{item.label}</span></motion.div>)}</div><p className="metric-note">Cuatro capas del producto. Las operaciones reales dependen de la configuración y de las integraciones activas.</p></div></div>;
}

function DemoTerminal() {
  const [input, setInput] = useState('Quiero pedir una cita para revisar un equipo esta semana.');
  const [messages, setMessages] = useState([{ role: 'system', text: 'Hola. Soy Alex, la recepción de Client One. ¿En qué puedo ayudarte?' }]);
  const [busy, setBusy] = useState(false);
  const responseTimer = useRef<number | null>(null);
  useEffect(() => () => { if (responseTimer.current !== null) window.clearTimeout(responseTimer.current); }, []);
  const submit = (event: FormEvent) => {
    event.preventDefault();
    const text = input.trim();
    if (!text || busy) return;
    setMessages(current => [...current, { role: 'user', text }].slice(-12));
    setInput('');
    setBusy(true);
    responseTimer.current = window.setTimeout(() => {
      const normalized = text.toLowerCase();
      let answer = 'Puedo ayudarte a preparar la solicitud. En una instalación conectada, la recepción recogería los datos necesarios con tu permiso para que el equipo pueda continuar. ¿Qué servicio necesitas?';
      if (/cita|agenda|hora|mañana|tarde|disponib/.test(normalized)) answer = 'En una instalación conectada, la recepción puede consultar la agenda y ofrecer huecos reales. Esta demostración no consulta calendarios. ¿Qué servicio necesitas?';
      else if (/avería|averia|urgente|roto|no funciona|fuga/.test(normalized)) answer = 'Entiendo. Voy a recoger los detalles para que el equipo valore la incidencia. ¿Qué equipo está dando problemas y desde cuándo?';
      else if (/precio|presupuesto|coste|cuánto|cuanto/.test(normalized)) answer = 'Puedo registrar tu consulta de presupuesto y los datos necesarios para que la empresa te responda con información confirmada. ¿Qué servicio te interesa?';
      else if (/horario|abierto|cerrado/.test(normalized)) answer = 'La recepción puede responder con el horario configurado por la empresa y adaptar el mensaje a si está abierta o fuera de horario.';
      setMessages(current => [...current, { role: 'assistant', text: answer }].slice(-12));
      setBusy(false);
      responseTimer.current = null;
    }, 650);
  };
  return <div className="terminal">
    <div className="terminal-top"><div className="terminal-lights"><i/><i/><i/></div><span className="terminal-title">CLIENT ONE / CONVERSATION PREVIEW</span><span className="terminal-status"><i className="status-dot"/> DEMO</span></div>
    <div className="terminal-body">
      <div className="terminal-label">SIMULACIÓN INTERACTIVA · RECEPCIÓN IA</div>
      <div className="terminal-conversation" aria-live="polite">
        {messages.map((message, index) => <div className={`terminal-line ${message.role === 'assistant' ? 'response' : ''}`} key={index}><span className="prompt">{message.role === 'assistant' ? 'ALEX ›' : 'TÚ ›'}</span><span>{message.text}</span></div>)}
        {busy && <div className="terminal-line response"><span className="prompt">ALEX ›</span><span>Preparando respuesta…</span></div>}
      </div>
      <form className="terminal-input-row" onSubmit={submit}><input className="terminal-input" value={input} onChange={event => setInput(event.target.value)} aria-label="Escribe un mensaje para probar la demo" placeholder="Escribe una consulta…" maxLength={280}/><button className="terminal-send" type="submit" aria-label="Enviar mensaje" disabled={!input.trim() || busy}><Send size={15}/></button></form>
      <p className="terminal-disclaimer">Demostración guiada: las respuestas son simuladas y no crean citas, solicitudes ni contactos reales.</p>
    </div>
  </div>;
}

export default function LandingPage() {
  const [menuOpen, setMenuOpen] = useState(false);
  const reduce = useReducedMotion();
  useEffect(() => {
    const close = () => setMenuOpen(false);
    const onKeyDown = (event: KeyboardEvent) => { if (event.key === 'Escape') close(); };
    window.addEventListener('resize', close, { passive: true });
    window.addEventListener('keydown', onKeyDown);
    return () => {
      window.removeEventListener('resize', close);
      window.removeEventListener('keydown', onKeyDown);
    };
  }, []);
  return <div className="landing-shell">
    <header className="landing-nav-wrap"><nav className="landing-nav" aria-label="Navegación principal">
      <a href="#inicio" className="brand-lockup"><span className="brand-symbol"><Command size={17}/></span><span>CLIENT ONE<small>INTELLIGENT FRONT DESK</small></span></a>
      <div className="nav-links"><a href="#plataforma">Plataforma</a><a href="#experiencia">Experiencia</a><a href="#planes">Precios</a></div>
      <div className="nav-actions"><a className="nav-login" href="./dashboard/">Acceder</a><MagneticLink className="nav-cta" href="#demo">Probar demo <ArrowRight size={13}/></MagneticLink><button className="mobile-menu" onClick={() => setMenuOpen(v => !v)} aria-label={menuOpen ? 'Cerrar menú' : 'Abrir menú'} aria-expanded={menuOpen} aria-controls="mobile-navigation"><Layers3 size={18}/></button></div>
    </nav>
    {menuOpen && <div id="mobile-navigation" className="landing-nav" role="region" aria-label="Menú móvil" style={{ marginTop: 8, minHeight: 0, padding: 18, display: 'grid', gap: 16 }}><a href="#plataforma" onClick={() => setMenuOpen(false)}>Plataforma</a><a href="#experiencia" onClick={() => setMenuOpen(false)}>Experiencia</a><a href="#planes" onClick={() => setMenuOpen(false)}>Precios</a><a href="#preguntas" onClick={() => setMenuOpen(false)}>Preguntas frecuentes</a><a href="./dashboard/" onClick={() => setMenuOpen(false)}>Acceder al espacio</a></div>}
    </header>
    <main>
      <section className="hero-section" id="inicio">
        <div className="hero-index">SYSTEM 01 / INTELLIGENT OPERATIONS</div>
        <div className="landing-container hero-grid">
          <div className="hero-copy">
            <motion.div initial={reduce ? false : { opacity: 0, y: 14 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: reduce ? 0 : .6 }} className="eyebrow">LA NUEVA CAPA DE ATENCIÓN AL CLIENTE</motion.div>
            <h1 className="hero-title"><motion.span className="metal" initial={reduce ? false : { opacity: 0, y: 26 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: reduce ? 0 : .12, duration: reduce ? 0 : .7 }}>Cada llamada.</motion.span><motion.span className="metal" initial={reduce ? false : { opacity: 0, y: 26 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: reduce ? 0 : .23, duration: reduce ? 0 : .7 }}>Cada solicitud.</motion.span><motion.span className="glow-word" initial={reduce ? false : { opacity: 0, y: 26 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: reduce ? 0 : .34, duration: reduce ? 0 : .7 }}>Bajo control.</motion.span></h1>
            <motion.p className="hero-subtitle" initial={reduce ? false : { opacity: 0 }} animate={{ opacity: 1 }} transition={{ delay: reduce ? 0 : .55, duration: reduce ? 0 : .7 }}>Client One convierte la atención telefónica en <strong>operaciones coordinadas</strong>: recibe llamadas, entiende lo que necesita cada cliente y conecta cada conversación con solicitudes, agenda y equipo.</motion.p>
            <motion.div className="hero-actions" initial={reduce ? false : { opacity: 0, y: 14 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: reduce ? 0 : .68, duration: reduce ? 0 : .6 }}><MagneticLink className="button-primary" href="#demo">Explorar la experiencia <ArrowRight size={15}/></MagneticLink><a className="button-secondary" href="./dashboard/">Entrar a Client One <ChevronRight size={14}/></a></motion.div>
            <div className="hero-proof"><span className="proof-item"><ShieldCheck size={13}/> Control por empresa</span><i className="proof-divider"/><span className="proof-item"><AudioLines size={13}/> Conversación natural</span><i className="proof-divider"/><span className="proof-item"><Workflow size={13}/> Acciones conectadas</span></div>
          </div>
          <div className="hero-visual"><HeroOrb/><div className="orb-caption"><small>CLIENT ONE CORE</small><strong>Intelligence in motion</strong><span><i className="status-dot"/> Arquitectura modular</span></div></div>
        </div>
        <div className="hero-bottom-line"/>
      </section>

      <Metrics/>

      <section className="section" id="plataforma">
        <div className="landing-container">
          <Reveal><div className="section-kicker">01 <span>/</span> UNA PLATAFORMA, TODO CONECTADO</div><h2 className="section-heading">No es solo quien<br/><em>contesta el teléfono.</em></h2><p className="section-intro">Es la capa inteligente que conecta la primera conversación con el trabajo que ocurre después. Sin saltar entre herramientas ni perder el contexto del cliente.</p></Reveal>
          <div className="feature-grid">
            <FeatureCard icon={Headphones} eyebrow="01 / RECEPCIÓN" title="Atención que entiende" copy="Conversaciones naturales, adaptadas al lenguaje, servicios, horarios y forma de trabajar de cada empresa." className="wide" visual={<div className="feature-visual signal-lines">{[22,45,68,35,82,54,30,72,42,90,52,26].map((h,i)=><i key={i} style={{'--bar':h+'%'} as React.CSSProperties}/>)}</div>}/>
            <FeatureCard icon={CalendarCheck} eyebrow="02 / COORDINACIÓN" title="Agenda con contexto" copy="Consulta disponibilidad y gestiona citas con reglas y recursos configurados." className="tall" visual={<div className="feature-visual route-visual"><i className="route-node one"/><i className="route-node two"/><i className="route-node three"/></div>}/>
            <FeatureCard icon={MessageSquareText} eyebrow="03 / OPERACIONES" title="Solicitudes ordenadas" copy="Cada petición llega estructurada, con prioridad y seguimiento para el equipo."/>
            <FeatureCard icon={Network} eyebrow="04 / CONTEXTO" title="Una sola fuente de verdad" copy="Contactos, llamadas, servicios y actividad conectados dentro del mismo espacio."/>
            <FeatureCard icon={ShieldCheck} eyebrow="05 / CONTROL" title="La IA no improvisa acciones" copy="El sistema valida permisos y disponibilidad antes de confirmar cualquier operación."/>
          </div>
        </div>
      </section>

      <section className="section workflow-section" id="experiencia">
        <div className="landing-container">
          <Reveal><div className="section-kicker">02 <span>/</span> DEL PRIMER HOLA AL TRABAJO HECHO</div><h2 className="section-heading">La conversación<br/><em>no se queda en conversación.</em></h2><p className="section-intro">Un flujo pensado para empresas de servicios: cada interacción tiene un siguiente paso claro y verificable.</p></Reveal>
          <div className="workflow-grid">
            <Reveal><article className="workflow-step"><small>STEP  /  01</small><h3>Escucha y comprende</h3><p>El recepcionista identifica el motivo, recoge los datos necesarios y responde con el contexto real de la empresa.</p></article></Reveal>
            <Reveal><article className="workflow-step"><small>STEP  /  02</small><h3>Comprueba antes de actuar</h3><p>La plataforma valida horarios, disponibilidad, identidad y reglas antes de registrar una acción.</p></article></Reveal>
            <Reveal><article className="workflow-step"><small>STEP  /  03</small><h3>Entrega el control al equipo</h3><p>Solicitudes, citas y contactos quedan organizados en un espacio operativo común.</p></article></Reveal>
          </div>
        </div>
      </section>

      <section className="section" id="demo">
        <div className="landing-container demo-layout">
          <div><Reveal><div className="section-kicker">03 <span>/</span> PRUÉBALO EN PRIMERA PERSONA</div><h2 className="section-heading">Una recepción<br/><em>que puedes explorar.</em></h2><p className="section-intro">Escribe una consulta como lo haría un cliente. Descubre cómo una recepción inteligente puede conducir la conversación hacia el siguiente paso.</p></Reveal>
            <div className="demo-points"><div className="demo-point"><span><PhoneCall size={13}/></span><div><b>Conversación orientada al cliente</b><p>Respuestas breves y preguntas que ayudan a avanzar.</p></div></div><div className="demo-point"><span><Zap size={13}/></span><div><b>Comprensión de la intención</b><p>Identifica citas, incidencias y consultas comerciales.</p></div></div><div className="demo-point"><span><ShieldCheck size={13}/></span><div><b>Sin acciones ficticias</b><p>Esta demo es simulada; las operaciones reales requieren conexión con el backend.</p></div></div></div>
          </div>
          <Reveal><DemoTerminal/></Reveal>
        </div>
      </section>


      <section className="section pricing-section" id="planes">
        <div className="landing-container">
          <Reveal><div className="section-kicker">04 <span>/</span> PLANES TRANSPARENTES</div><h2 className="section-heading">Empieza con lo esencial.<br/><em>Amplía cuando lo necesites.</em></h2><p className="section-intro">Propuesta de precios iniciales para empresas de servicios. Elige el nivel de operación que necesitas y escala sin cambiar de plataforma.</p></Reveal>
          <div className="pricing-context"><span><i className="status-dot"/> PROPUESTA DE PRECIOS</span><span>Cuotas mensuales propuestas · IVA no incluido · contratación aún no activa</span></div>
          <div className="pricing-panel pricing-three">
            <Reveal><article className="plan-card">
              <div className="plan-label">PARA EMPEZAR</div><h3>Recepción</h3><p className="plan-description">Una recepción inteligente para atender consultas y organizar las primeras solicitudes.</p>
              <div className="plan-price"><strong>49 €</strong><span>/ mes</span></div><p className="plan-tax">por empresa · IVA no incluido</p>
              <ul><li><Check size={14}/> 1 empresa y perfil de recepción</li><li><Check size={14}/> Asistente IA personalizado</li><li><Check size={14}/> Servicios, horarios e instrucciones</li><li><Check size={14}/> Historial de llamadas y contactos</li><li><Check size={14}/> Registro y seguimiento de solicitudes</li></ul>
              <a href="#demo" className="button-secondary">Probar la experiencia <ArrowRight size={14}/></a>
            </article></Reveal>
            <Reveal><article className="plan-card featured">
              <div className="plan-popular">MÁS COMPLETO</div><div className="plan-label">PARA EQUIPOS EN MARCHA</div><h3>Operaciones</h3><p className="plan-description">Conecta recepción, agenda y equipo en un mismo centro de operaciones.</p>
              <div className="plan-price"><strong>119 €</strong><span>/ mes</span></div><p className="plan-tax">por empresa · IVA no incluido</p>
              <ul><li><Check size={14}/> Todo lo incluido en Recepción</li><li><Check size={14}/> Agenda y gestión de citas</li><li><Check size={14}/> Asignación de recursos y técnicos</li><li><Check size={14}/> Gestión de servicios y equipo</li><li><Check size={14}/> Automatizaciones e historial operativo</li></ul>
              <MagneticLink href="#demo" className="button-primary">Ver demo de Operaciones <ArrowRight size={14}/></MagneticLink>
            </article></Reveal>
            <Reveal><article className="plan-card">
              <div className="plan-label">PARA MAYOR COMPLEJIDAD</div><h3>Avanzado</h3><p className="plan-description">Una configuración adaptada a procesos, volumen e integraciones específicas.</p>
              <div className="plan-price"><strong>249 €</strong><span>/ mes</span></div><p className="plan-tax">desde · IVA no incluido</p>
              <ul><li><Check size={14}/> Todo lo incluido en Operaciones</li><li><Check size={14}/> Configuración operativa avanzada</li><li><Check size={14}/> Evaluación de integraciones a medida</li><li><Check size={14}/> Acompañamiento de puesta en marcha</li><li><Check size={14}/> Alcance y capacidad acordados previamente</li></ul>
              <a href="#demo" className="button-secondary">Ver demo y alcance <ArrowRight size={14}/></a>
            </article></Reveal>
          </div>
          <p className="pricing-usage"><strong>Precios todavía provisionales:</strong> los importes visibles son una hipótesis de lanzamiento, no tarifas definitivas. Antes de activar la contratación calcularemos los costes reales de IA, voz, telefonía, infraestructura, soporte y pagos para fijar cuotas sostenibles. Las llamadas, minutos de voz y servicios de terceros no están incluidos; su coste dependerá del proveedor y del uso real. No ofrecemos minutos ilimitados ni cargos sorpresa.</p>
          <div className="contact-strip"><div><h3>¿No tienes claro qué plan encaja?</h3><p>Primero entendemos cómo trabaja tu empresa. Después definimos la configuración y el coste real.</p></div><a href="#demo" className="button-primary">Explorar la demo <ArrowRight size={14}/></a></div>
        </div>
      </section>

      <section className="section faq-section" id="preguntas">
        <div className="landing-container faq-layout">
          <Reveal><div className="section-kicker">05 <span>/</span> PREGUNTAS FRECUENTES</div><h2 className="section-heading">Claro desde<br/><em>el primer día.</em></h2><p className="section-intro">Sin promesas ambiguas: esto es lo que debes saber antes de incorporar Client One.</p></Reveal>
          <div className="faq-list">
            <details><summary>¿El precio incluye las llamadas telefónicas?</summary><p>No. La cuota cubre el acceso al software y las funciones del plan. La telefonía, los minutos de voz y otros servicios de terceros tienen un coste variable según proveedor y consumo. Se comunicarán por separado antes de contratar.</p></details>
            <details><summary>¿Puedo adaptar el recepcionista a mi sector?</summary><p>Sí. El perfil se configura con la información, servicios, horarios, tono y reglas de cada empresa. La disponibilidad de funciones concretas depende de la configuración contratada.</p></details>
            <details><summary>¿Tengo que contratar Operaciones desde el principio?</summary><p>No. Puedes empezar con Recepción y ampliar cuando necesites agenda, asignación de recursos y más coordinación interna.</p></details>
            <details><summary>¿Puedo cancelar la suscripción?</summary><p>La modalidad comercial y las condiciones de cancelación se mostrarán antes de activar cualquier suscripción. En esta fase la web presenta precios de lanzamiento y todavía no procesa pagos.</p></details>
            <details><summary>¿Puedo contratarlo y empezar a usarlo hoy?</summary><p>Client One está en desarrollo. La web permite conocer el producto y probar una simulación, pero la contratación, el cobro y la activación automática todavía no están habilitados.</p></details>
          </div>
        </div>
      </section>
    </main>

    <footer className="footer" id="contacto">
      <div className="landing-container">
        <div className="footer-top">
          <div className="footer-brand"><a href="#inicio" className="brand-lockup"><span className="brand-symbol"><Command size={17}/></span><span>CLIENT ONE<small>INTELLIGENT FRONT DESK</small></span></a><p>La recepción inteligente que conecta conversaciones, clientes y operaciones en un único espacio.</p><div className="system-status"><i className="status-dot"/> Plataforma en evolución</div></div>
          <div className="footer-col"><b>Plataforma</b><a href="#plataforma">Capacidades</a><a href="#experiencia">Cómo funciona</a><a href="#demo">Demo interactiva</a><a href="#preguntas">Preguntas frecuentes</a></div>
          <div className="footer-col"><b>Producto</b><a href="#planes">Precios</a><a href="./dashboard/">Acceder al espacio</a></div>
          <div className="footer-col"><b>Información</b><a href="#demo">Demo interactiva</a><a href="#inicio">Volver arriba <ArrowDown size={10} style={{ transform: 'rotate(180deg)', display: 'inline' }}/></a></div>
        </div>
        <div className="footer-bottom"><span>© {new Date().getFullYear()} Client One. Todos los derechos reservados.</span><span>Diseñado para operaciones que no se detienen.</span></div>
        <div className="footer-wordmark" aria-hidden="true">CLIENT ONE</div>
      </div>
    </footer>
  </div>;
}
