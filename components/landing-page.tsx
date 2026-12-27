'use client';

import dynamic from 'next/dynamic';
import { motion, useInView, useReducedMotion } from 'framer-motion';
import { ArrowDown, ArrowRight, AudioLines, CalendarCheck, Check, ChevronRight, ClipboardList, Clock3, Command, Database, Headphones, Menu, X, MessageSquareText, Network, ShieldCheck, SlidersHorizontal, Users, Workflow } from 'lucide-react';
import { useEffect, useRef, useState, type CSSProperties, type ReactNode } from 'react';
import type { LucideIcon } from 'lucide-react';
import type { Variants } from 'framer-motion';

const HeroOrb = dynamic(() => import('./hero-orb'), { ssr: false, loading: () => <div className="hero-orb-fallback" /> });

const fadeUp: Variants = { hidden: { opacity: 0 }, visible: { opacity: 1, transition: { duration: 0.7, ease: [0.2, 0.7, 0.2, 1] } } };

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


function WorkloadCalculator() {
  const [callsPerDay, setCallsPerDay] = useState(18);
  const [daysPerMonth, setDaysPerMonth] = useState(22);
  const [callMinutes, setCallMinutes] = useState(4);
  const [followUpMinutes, setFollowUpMinutes] = useState(3);
  const [hourlyCost, setHourlyCost] = useState(18);
  const calls = callsPerDay * daysPerMonth;
  const monthlyMinutes = calls * (callMinutes + followUpMinutes);
  const monthlyHours = monthlyMinutes / 60;
  const monthlyValue = monthlyHours * hourlyCost;
  const money = (value: number) => new Intl.NumberFormat('es-ES', { style: 'currency', currency: 'EUR', maximumFractionDigits: 0 }).format(value);
  return <section className="section workload-section" aria-labelledby="calculadora">
    <div className="landing-container">
      <div className="workload-layout">
        <div className="workload-intro">
          <div className="section-kicker">05 <span>/</span> PONLE CIFRAS A TU RECEPCIÓN</div>
          <h2 id="calculadora" className="section-heading">¿Cuánto tiempo<br/><em>consume atender?</em></h2>
          <p className="section-intro">Introduce una estimación de tu actividad para visualizar el tiempo mensual dedicado a atender conversaciones y registrar su seguimiento. No es una promesa de ahorro: es una referencia para entender tu carga actual.</p>
          <div className="workload-disclaimer"><ShieldCheck size={15}/><span>El cálculo se realiza en tu navegador. No se envían estos valores ni se guardan en tu cuenta.</span></div>
        </div>
        <div className="workload-calculator">
          <div className="calculator-fields">
            <label><span>Conversaciones recibidas al día</span><input type="number" min="0" max="5000" step="1" value={callsPerDay} onChange={e=>setCallsPerDay(Math.max(0,Math.min(5000,Number(e.target.value)||0)))}/></label>
            <label><span>Días de actividad al mes</span><input type="number" min="1" max="31" step="1" value={daysPerMonth} onChange={e=>setDaysPerMonth(Math.max(1,Math.min(31,Number(e.target.value)||1)))}/></label>
            <label><span>Duración media de cada conversación</span><div className="calculator-input-unit"><input type="number" min="0" max="180" step="0.5" value={callMinutes} onChange={e=>setCallMinutes(Math.max(0,Math.min(180,Number(e.target.value)||0)))}/><small>min</small></div></label>
            <label><span>Registro y seguimiento posterior</span><div className="calculator-input-unit"><input type="number" min="0" max="180" step="0.5" value={followUpMinutes} onChange={e=>setFollowUpMinutes(Math.max(0,Math.min(180,Number(e.target.value)||0)))}/><small>min</small></div></label>
            <label className="calculator-hourly"><span>Coste interno estimado por hora</span><div className="calculator-input-unit"><input type="number" min="0" max="1000" step="0.5" value={hourlyCost} onChange={e=>setHourlyCost(Math.max(0,Math.min(1000,Number(e.target.value)||0)))}/><small>€/h</small></div></label>
          </div>
          <div className="calculator-result" aria-live="polite">
            <div><small>VOLUMEN MENSUAL ESTIMADO</small><strong>{new Intl.NumberFormat('es-ES').format(calls)} <span>conversaciones</span></strong></div>
            <div><small>TIEMPO DEDICADO AL MES</small><strong>{new Intl.NumberFormat('es-ES',{maximumFractionDigits:1}).format(monthlyHours)} <span>horas</span></strong></div>
            <div><small>VALOR DEL TIEMPO A TU COSTE INDICADO</small><strong>{money(monthlyValue)}</strong></div>
          </div>
          <div className="calculator-break-even">
            <div className="break-even-heading"><span>REFERENCIA DE COSTE DEL SOFTWARE</span><small>Horas de trabajo equivalentes a la cuota mensual propuesta</small></div>
            <div className="break-even-plans">
              <div><span>Mensajes · 149 €/mes</span><strong>{hourlyCost > 0 ? new Intl.NumberFormat('es-ES',{maximumFractionDigits:1}).format(149/hourlyCost) : '—'} h</strong></div>
              <div><span>Omnicanal · 299 €/mes</span><strong>{hourlyCost > 0 ? new Intl.NumberFormat('es-ES',{maximumFractionDigits:1}).format(299/hourlyCost) : '—'} h</strong></div>
            </div>
          </div>
          <p className="calculator-footnote">Estimación = conversaciones al día × días al mes × (minutos de atención + minutos de seguimiento). La equivalencia compara solo la cuota propuesta con el coste horario que introduces: no es un cálculo de rentabilidad ni de ahorro. Excluye IA, telefonía, implantación, integraciones y supervisión humana; los precios aún son provisionales.</p>
          <a className="calculator-cta" href="#planes">Comparar con los planes propuestos <ArrowRight size={14}/></a>
        </div>
      </div>
    </div>
  </section>;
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
    <header className="landing-nav-wrap" onClick={event => {
      const origin = event.target;
      if (!(origin instanceof Element)) return;
      const link = origin.closest<HTMLAnchorElement>('a[href^="#"]');
      if (!link) return;
      const href = link.getAttribute('href');
      if (!href || href.length < 2) return;
      const target = document.getElementById(decodeURIComponent(href.slice(1)));
      if (!target) return;
      event.preventDefault();
      setMenuOpen(false);
      window.history.pushState(null, '', href);
      window.requestAnimationFrame(() => {
        const nav = document.querySelector('.landing-nav');
        const navBottom = nav?.getBoundingClientRect().bottom ?? 0;
        const destination = target.getBoundingClientRect().top + window.scrollY - navBottom + 8;
        window.scrollTo({ top: Math.max(0, destination), behavior: reduce ? 'auto' : 'smooth' });
      });
    }}><nav className="landing-nav" aria-label="Navegación principal">
      <a href="#inicio" className="brand-lockup"><span className="brand-symbol"><Command size={17}/></span><span>CLIENT ONE<small>INTELLIGENT FRONT DESK</small></span></a>
      <div className="nav-links"><a href="#plataforma">Plataforma</a><a href="#experiencia">Cómo funciona</a><a href="#casos-de-uso">Ejemplos</a><a href="#gestion">Qué incluye</a><a href="#planes">Precios</a></div>
      <div className="nav-actions"><a className="nav-login" href="./auth/">Acceder</a><MagneticLink className="nav-cta" href="./auth/?mode=signup">Crear cuenta <ArrowRight size={13}/></MagneticLink><button type="button" className="mobile-menu" onClick={() => setMenuOpen(v => !v)} aria-label={menuOpen ? 'Cerrar menú' : 'Abrir menú'} aria-expanded={menuOpen} aria-controls={menuOpen ? "mobile-navigation" : undefined}><span className="sr-only">{menuOpen ? 'Cerrar menú' : 'Abrir menú'}</span>{menuOpen ? <X size={19} strokeWidth={1.8}/> : <Menu size={20} strokeWidth={1.8}/>}</button></div>
    </nav>
    {menuOpen && <div id="mobile-navigation" className="mobile-navigation" role="navigation" aria-label="Menú móvil"><a href="#plataforma" onClick={() => setMenuOpen(false)}>Plataforma</a><a href="#experiencia" onClick={() => setMenuOpen(false)}>Cómo funciona</a><a href="#casos-de-uso" onClick={() => setMenuOpen(false)}>Ejemplos</a><a href="#gestion" onClick={() => setMenuOpen(false)}>Qué incluye</a><a href="#planes" onClick={() => setMenuOpen(false)}>Precios</a><a href="#preguntas" onClick={() => setMenuOpen(false)}>Preguntas frecuentes</a><a href="#preguntas" onClick={() => setMenuOpen(false)}>Estado del producto</a><a href="./auth/" onClick={() => setMenuOpen(false)}>Acceder</a><a href="./auth/?mode=signup" onClick={() => setMenuOpen(false)}>Crear cuenta</a></div>}
    </header>
    <main>
      <section className="hero-section" id="inicio">
        <div className="hero-index">SYSTEM 01 / INTELLIGENT OPERATIONS</div>
        <div className="landing-container hero-grid">
          <div className="hero-copy">
            <motion.div initial={reduce ? false : { opacity: 0, y: 14 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: reduce ? 0 : .6 }} className="eyebrow">LA NUEVA CAPA DE ATENCIÓN AL CLIENTE</motion.div>
            <h1 className="hero-title"><motion.span className="metal" initial={reduce ? false : { opacity: 0, y: 26 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: reduce ? 0 : .12, duration: reduce ? 0 : .7 }}>Cada llamada.</motion.span><motion.span className="metal" initial={reduce ? false : { opacity: 0, y: 26 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: reduce ? 0 : .23, duration: reduce ? 0 : .7 }}>Cada solicitud.</motion.span><motion.span className="glow-word" initial={reduce ? false : { opacity: 0, y: 26 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: reduce ? 0 : .34, duration: reduce ? 0 : .7 }}>Bajo control.</motion.span></h1>
            <motion.p className="hero-subtitle" initial={reduce ? false : { opacity: 0 }} animate={{ opacity: 1 }} transition={{ delay: reduce ? 0 : .55, duration: reduce ? 0 : .7 }}>Client One es una plataforma de recepción inteligente y coordinación operativa para empresas de servicios. Su recepcionista IA atiende conversaciones, identifica qué necesita cada persona y transforma la información en trabajo organizado: solicitudes, contactos, citas y tareas para el equipo. Todo parte de las reglas, servicios y horarios reales de tu empresa, no de respuestas genéricas.</motion.p>
            <motion.div className="hero-actions" initial={reduce ? false : { opacity: 0, y: 14 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: reduce ? 0 : .68, duration: reduce ? 0 : .6 }}><MagneticLink className="button-primary" href="#plataforma">Explorar la plataforma <ArrowRight size={15}/></MagneticLink><a className="button-secondary" href="./auth/">Acceder a mi espacio <ChevronRight size={14}/></a></motion.div>
            <div className="hero-proof"><span className="proof-item"><ShieldCheck size={13}/> Control por empresa</span><i className="proof-divider"/><span className="proof-item"><AudioLines size={13}/> Diseñado para conversación natural</span><i className="proof-divider"/><span className="proof-item"><Workflow size={13}/> Acciones con validación</span></div>
          </div>
          <div className="hero-visual"><HeroOrb/><div className="orb-caption"><small>CLIENT ONE CORE</small><strong>Intelligence in motion</strong><span><i className="status-dot"/> Arquitectura modular</span></div></div>
        </div>
        <div className="hero-bottom-line"/>
      </section>

      <Metrics/>

      <section className="section">
        <div className="landing-container">
          <Reveal><div className="section-kicker">01 <span>/</span> UNA PLATAFORMA, TODO CONECTADO</div><h2 id="plataforma" className="section-heading">No es solo quien<br/><em>responde primero.</em></h2><p className="section-intro">Client One reúne recepción, información del negocio y gestión diaria en un mismo espacio. El objetivo no es únicamente responder: es evitar contactos desatendidos, reducir la captura manual de datos y dar a cada solicitud un seguimiento claro. La disponibilidad de cada canal depende de su configuración e integración.</p></Reveal>
          <div className="feature-grid">
            <FeatureCard icon={MessageSquareText} eyebrow="01 / WHATSAPP" title="Atención que entiende" copy="Un agente conversacional configurable con el nombre, tono, instrucciones, servicios, horarios y datos públicos de tu negocio. El plan Mensajes atiende por WhatsApp; el plan Omnicanal añade recepción telefónica. Puede identificar el motivo de contacto, responder con información autorizada y recoger los datos necesarios para que el equipo continúe. Cada canal requiere completar su conexión y pruebas." className="wide" visual={<div className="feature-visual signal-lines">{[22,45,68,35,82,54,30,72,42,90,52,26].map((h,i)=><i key={i} style={{'--bar':h+'%'} as React.CSSProperties}/>)}</div>}/>
            <FeatureCard icon={CalendarCheck} eyebrow="02 / COORDINACIÓN" title="Agenda con contexto" copy="Consulta huecos a partir del horario, servicio, duración y recursos disponibles. La reserva se valida de nuevo al guardarse para evitar confirmar una cita que ya no está libre. La conexión del flujo conversacional con la agenda debe habilitarse y probarse antes de ofrecer reservas automáticas a clientes." className="tall" visual={<div className="feature-visual route-visual"><i className="route-node one"/><i className="route-node two"/><i className="route-node three"/></div>}/>
            <FeatureCard icon={MessageSquareText} eyebrow="02 / WHATSAPP BUSINESS" title="El mismo agente, otro canal" copy="El plan Mensajes comienza por WhatsApp y Omnicanal añade la voz. Ambos canales utilizan el mismo contexto de empresa: el cliente puede continuar una solicitud sin empezar de cero y el equipo conserva contactos, agenda e historial centralizados. La conexión real requiere completar el alta de Meta y verificar el número; la voz necesita además un proveedor telefónico y pruebas." className="wide"/>
            <FeatureCard icon={MessageSquareText} eyebrow="03 / OPERACIONES" title="Solicitudes ordenadas" copy="Convierte el motivo de contacto en una solicitud con estado, notas y datos asociados. El equipo puede consultar, actualizar y seguir el trabajo pendiente desde el panel, sin depender de notas dispersas o de recordar cada llamada."/>
            <FeatureCard icon={Network} eyebrow="04 / CONTEXTO" title="Una sola fuente de verdad" copy="Mantén la ficha de cada contacto junto a sus solicitudes, llamadas y actividad. El contexto pertenece a la empresa correspondiente y sus usuarios acceden según el rol asignado."/>
            <FeatureCard icon={ShieldCheck} eyebrow="05 / CONTROL" title="La IA no improvisa acciones" copy="Las acciones sensibles pasan por el backend: comprueba la empresa, los permisos, los datos obligatorios y la disponibilidad. Una consulta de huecos no equivale a una reserva; solo se comunica una confirmación después de guardar la operación correctamente."/>
          </div>
        </div>
      </section>

      <section className="section workflow-section">
        <div className="landing-container">
          <Reveal><div className="section-kicker">02 <span>/</span> DEL PRIMER HOLA AL TRABAJO HECHO</div><h2 id="experiencia" className="section-heading">La conversación<br/><em>no se queda en conversación.</em></h2><p className="section-intro">Un proceso diseñado para que la información no se pierda entre la conversación y el trabajo interno. La IA recoge el contexto; las reglas de negocio y el backend determinan qué se puede hacer y cuándo una acción está realmente confirmada.</p></Reveal>
          <div className="workflow-grid">
            <Reveal><article className="workflow-step"><small>STEP  /  01</small><h3>Escucha y comprende</h3><p>Identifica si la persona llama para pedir información, solicitar un servicio, comunicar una incidencia o concertar una cita. Utiliza el perfil de empresa y las instrucciones configuradas; si un dato no está disponible, debe reconocerlo en lugar de inventarlo.</p></article></Reveal>
            <Reveal><article className="workflow-step"><small>STEP  /  02</small><h3>Comprueba antes de actuar</h3><p>Antes de avanzar, comprueba los datos que exige el proceso. Para una cita, consulta el servicio y la disponibilidad y vuelve a validar el hueco al crearla. Para un contacto existente, evita asociar datos personales sin la confirmación correspondiente.</p></article></Reveal>
            <Reveal><article className="workflow-step"><small>STEP  /  03</small><h3>Entrega el control al equipo</h3><p>El equipo encuentra la información en el panel: solicitudes con su estado, contactos, llamadas y agenda. Las operaciones quedan vinculadas a la empresa y las acciones relevantes generan eventos para futuras automatizaciones.</p></article></Reveal>
          </div>
        </div>
      </section>

      <section className="section use-cases-section">
        <div className="landing-container">
          <Reveal><div className="section-kicker">03 <span>/</span> EJEMPLOS DE USO</div><h2 id="casos-de-uso" className="section-heading">Cada negocio es distinto.<br/><em>La atención también.</em></h2><p className="section-intro">Client One parte de una misma base y se configura con los servicios, horarios y reglas de cada empresa. Estos ejemplos muestran cómo podría encajar en distintos equipos; no son integraciones sectoriales activadas automáticamente.</p></Reveal>
          <div className="use-case-grid">
            <article className="use-case-card"><span className="use-case-index">01 / INSTALACIÓN Y MANTENIMIENTO</span><h3>Una incidencia no debería perderse en una llamada.</h3><p>Una persona comunica que su equipo de climatización ha dejado de funcionar. El recepcionista recoge el tipo de incidencia, ubicación y datos de contacto, consulta las instrucciones configuradas y registra una solicitud para que el equipo la clasifique y asigne.</p><div className="use-case-flow"><span>Llamada recibida</span><i/><span>Incidencia registrada</span><i/><span>Equipo informado</span></div></article>
            <article className="use-case-card"><span className="use-case-index">02 / TALLERES Y AUTOMOCIÓN</span><h3>La petición llega con los datos necesarios.</h3><p>Un cliente pregunta por una revisión o reparación. La recepción identifica el vehículo y el motivo, recoge la información acordada y puede orientar la petición hacia una cita si el catálogo, los horarios y la disponibilidad están configurados.</p><div className="use-case-flow"><span>Motivo identificado</span><i/><span>Datos recogidos</span><i/><span>Cita por validar</span></div></article>
            <article className="use-case-card"><span className="use-case-index">03 / SERVICIOS PROFESIONALES</span><h3>Menos interrupciones, más contexto.</h3><p>Una persona solicita información o quiere concertar una primera reunión. La recepción responde con los datos autorizados de la empresa, recoge el motivo y deja el contacto y la solicitud organizados para su seguimiento.</p><div className="use-case-flow"><span>Consulta atendida</span><i/><span>Contacto creado</span><i/><span>Seguimiento</span></div></article>
          </div>
          <p className="use-case-note">Los ejemplos describen flujos posibles. Las reservas, asignaciones y respuestas concretas dependen de la configuración, los permisos y las integraciones que estén activas.</p>
          <div className="positioning-panel">
            <div className="positioning-heading"><span className="section-kicker">EL ENFOQUE</span><h3>No se trata solo de contestar.<br/><em>Se trata de cerrar el siguiente paso.</em></h3><p>Hay distintas formas de cubrir la atención telefónica. Client One está diseñado para unir la primera conversación con el trabajo que viene después, sin ocultar qué parte depende de una integración o de una persona del equipo.</p></div>
            <div className="positioning-rows">
              <div className="positioning-row"><span>Recepción humana externa</span><p>Prioriza el trato personal y la gestión por un equipo de personas. Puede encajar cuando cada conversación requiere criterio humano constante; suele implicar un servicio gestionado y un coste ligado al volumen.</p><b>Personas atendiendo</b></div>
              <div className="positioning-row"><span>Contestador con IA</span><p>Automatiza la primera respuesta y puede resolver preguntas frecuentes o recoger mensajes. La profundidad del seguimiento depende de las funciones e integraciones de cada proveedor.</p><b>Respuesta automatizada</b></div>
              <div className="positioning-row positioning-row-current"><span>Client One · objetivo del producto</span><p>Conecta recepción, datos del contacto, solicitudes y agenda en un espacio operativo. La intención es que el equipo pueda continuar desde el contexto capturado, con acciones validadas por el sistema.</p><b>Conversación + operación</b></div>
            </div>
            <p className="positioning-footnote">No es una comparativa de rendimiento ni una afirmación de que una modalidad sea mejor para todos. La elección depende del volumen, la complejidad de las llamadas, la necesidad de trato humano y las herramientas que ya utilice cada empresa.</p>
          </div>
        </div>
      </section>

      <section className="section detail-section">
        <div className="landing-container">
          <Reveal><div className="section-kicker">04 <span>/</span> EL TRABAJO DIARIO, EN ORDEN</div><h2 id="gestion" className="section-heading">De una llamada<br/><em>a una operación gestionada.</em></h2><p className="section-intro">La recepción es el principio. Client One está pensado para que el equipo pueda revisar qué ha ocurrido, qué necesita atención y cuál es el siguiente paso, sin perder el contexto.</p></Reveal>
          <div className="feature-grid">
            <FeatureCard icon={ClipboardList} eyebrow="SOLICITUDES" title="Bandeja de trabajo" copy="Consulta las peticiones registradas, revisa su información y actualiza su estado a medida que el equipo avanza. Cada solicitud mantiene su relación con el cliente y la conversación de origen."/>
            <FeatureCard icon={Users} eyebrow="CLIENTES" title="Ficha de contacto" copy="Centraliza los datos de contacto y el historial asociado. Busca registros, crea nuevos contactos y conserva el contexto para que la persona no tenga que empezar de cero en cada interacción."/>
            <FeatureCard icon={CalendarCheck} eyebrow="AGENDA" title="Citas y disponibilidad" copy="Gestiona citas vinculadas a servicios y recursos. La disponibilidad es una propuesta; el servidor vuelve a comprobar horarios y conflictos antes de guardar una reserva."/>
            <FeatureCard icon={SlidersHorizontal} eyebrow="CONFIGURACIÓN" title="Reglas de tu negocio" copy="Define perfil de empresa, zona horaria, horarios, servicios, duración, instrucciones y datos que el recepcionista puede comunicar. Una configuración clara evita respuestas genéricas."/>
            <FeatureCard icon={Database} eyebrow="DATOS Y PERMISOS" title="Espacios separados" copy="Cada organización trabaja en su propio espacio. Los accesos se asignan por rol y las operaciones se validan en el servidor; un usuario no debe poder consultar los datos de otra empresa."/>
            <FeatureCard icon={Clock3} eyebrow="SEGUIMIENTO" title="Actividad trazable" copy="Consulta llamadas, solicitudes, citas y eventos operativos. Las acciones confirmadas quedan registradas para que el equipo pueda entender qué ocurrió y continuar el trabajo."/>
          </div>
          <div className="operational-outcomes">
            <div className="outcomes-intro"><span className="section-kicker">EL RESULTADO OPERATIVO</span><h3>Que cada contacto<br/><em>tenga continuidad.</em></h3><p>La utilidad no está en acumular conversaciones, sino en convertir la información relevante en un siguiente paso visible para el equipo.</p></div>
            <div className="outcome-list">
              <article><span>01</span><div><h4>Una petición entendible</h4><p>Motivo, datos necesarios y contexto reunidos en una solicitud que el equipo puede revisar.</p></div></article>
              <article><span>02</span><div><h4>Un cliente reconocible</h4><p>Ficha e historial asociados para evitar volver a empezar desde cero en cada contacto.</p></div></article>
              <article><span>03</span><div><h4>Una cita validada</h4><p>Cuando el flujo de agenda esté activo, el hueco se comprueba antes de guardar y confirmar.</p></div></article>
              <article><span>04</span><div><h4>Un siguiente paso claro</h4><p>Estado y actividad para que la persona adecuada pueda continuar la gestión.</p></div></article>
            </div>
          </div>
          <div className="implementation-panel">
            <div><span className="section-kicker">PUESTA EN MARCHA</span><h3>De conocer tu negocio<br/><em>a preparar la recepción.</em></h3><p>Una implantación responsable empieza por definir los límites del agente y probar los casos reales antes de abrir el canal a clientes.</p></div>
            <ol><li><b>Entender el negocio</b><span>Servicios, horarios, ubicaciones, preguntas frecuentes y tipos de llamada.</span></li><li><b>Definir las reglas</b><span>Qué puede responder, qué datos debe pedir y cuándo debe dejar paso al equipo.</span></li><li><b>Configurar las conexiones</b><span>Telefonía, agenda y herramientas externas que se vayan a utilizar, cada una por separado.</span></li><li><b>Probar y activar</b><span>Escenarios habituales y excepciones; solo activar funciones que hayan superado sus pruebas.</span></li></ol>
          </div>
          <div className="measurement-panel">
            <div className="measurement-heading"><span className="section-kicker">CÓMO EVALUAR EL RESULTADO</span><h3>No midas solo conversaciones atendidas.<br/><em>Mide si el trabajo mejora.</em></h3><p>Antes de activar un flujo, registra una línea base. Después compara periodos equivalentes y revisa también los errores y los casos que necesitaron intervención humana.</p></div>
            <div className="measurement-grid">
              <article><span>01</span><b>Atención</b><p>Conversaciones recibidas por canal, respondidas, pendientes y derivadas.</p></article>
              <article><span>02</span><b>Calidad del registro</b><p>Solicitudes con motivo, contacto y datos obligatorios completos.</p></article>
              <article><span>03</span><b>Continuidad</b><p>Tiempo hasta la primera respuesta del equipo y peticiones sin seguimiento.</p></article>
              <article><span>04</span><b>Agenda</b><p>Citas creadas, cambios, cancelaciones y conflictos detectados.</p></article>
              <article><span>05</span><b>Control</b><p>Respuestas corregidas, escalados y acciones que el agente no pudo completar.</p></article>
            </div>
            <p className="measurement-note">No publicamos porcentajes de mejora sin mediciones verificables. El volumen, la calidad de las instrucciones, los proveedores de cada canal y el proceso interno influyen en los resultados.</p>
          </div>
          <div className="contact-strip"><div><h3>Una herramienta que se adapta a cómo trabajas</h3><p>Configura primero tu empresa y sus procesos. Después activa los canales y automatizaciones que estén disponibles y correctamente conectados.</p></div><a href="#planes" className="button-primary">Consultar los planes <ArrowRight size={14}/></a></div>
        </div>
      </section>

      <WorkloadCalculator />

      <section className="section pricing-section">
        <div className="landing-container">
          <Reveal><div className="section-kicker">06 <span>/</span> PLANES TRANSPARENTES</div><h2 id="planes" className="section-heading">Dos planes.<br/><em>Una atención conectada.</em></h2><p className="section-intro">Elige según los canales que necesites. Mensajes incorpora atención por WhatsApp y gestión de solicitudes. Omnicanal añade recepción telefónica al mismo contexto, con continuidad entre conversaciones, agenda, recursos y equipo. Los precios son orientativos y el alcance definitivo se concretará antes de activar la contratación.</p></Reveal>
          <div className="pricing-context"><span><i className="status-dot"/> PROPUESTA DE PRECIOS</span><span>Cuotas mensuales propuestas · IVA no incluido · contratación aún no activa</span></div>
          <div className="pricing-panel pricing-two">
            <Reveal><article className="plan-card">
              <div className="plan-label">PARA EMPEZAR</div><h3>Mensajes</h3><p className="plan-description">Para negocios que quieren atender a sus clientes por WhatsApp, resolver consultas habituales y convertir cada conversación en una petición ordenada para el equipo.</p>
              <div className="plan-price"><strong>149 €</strong><span>/ mes</span></div><p className="plan-tax">por empresa · IVA no incluido</p>
              <ul><li><Check size={14}/> 1 empresa y perfil de atención</li><li><Check size={14}/> Agente IA de WhatsApp Business</li><li><Check size={14}/> Servicios, horarios e instrucciones</li><li><Check size={14}/> Bandeja e historial de conversaciones</li><li><Check size={14}/> Contactos y seguimiento de solicitudes</li></ul>
              <a href="./auth/" className="button-secondary">Acceder a Client One <ArrowRight size={14}/></a>
            </article></Reveal>
            <Reveal><article className="plan-card featured">
              <div className="plan-popular">MÁS COMPLETO</div><div className="plan-label">PARA EQUIPOS EN MARCHA</div><h3>Omnicanal</h3><p className="plan-description">Para empresas que quieren atender por WhatsApp y teléfono desde un único sistema. Añade recepción telefónica al agente de Mensajes y mantiene conversaciones, clientes, solicitudes, citas y seguimiento operativo en el mismo espacio.</p>
              <div className="plan-price"><strong>299 €</strong><span>/ mes</span></div><p className="plan-tax">por empresa · IVA no incluido</p>
              <ul><li><Check size={14}/> Todo lo incluido en Mensajes</li><li><Check size={14}/> Agente de voz para llamadas entrantes</li><li><Check size={14}/> Historial compartido entre llamadas y WhatsApp</li><li><Check size={14}/> Agenda, citas y solicitudes desde ambos canales</li><li><Check size={14}/> Recepción de imágenes y documentos por WhatsApp</li><li><Check size={14}/> Asignación de recursos y automatizaciones</li></ul>
              <MagneticLink href="./auth/?mode=signup" className="button-primary">Crear cuenta <ArrowRight size={14}/></MagneticLink>
            </article></Reveal>
          </div>
          <p className="pricing-usage"><strong>Precios todavía provisionales:</strong> los importes visibles son una hipótesis de lanzamiento, no tarifas definitivas. Antes de activar la contratación calcularemos los costes reales de WhatsApp, IA, voz, telefonía, infraestructura, soporte y pagos para fijar cuotas sostenibles. Los cargos de Meta por mensajería, las llamadas, los minutos de voz y otros servicios de terceros no están incluidos; su coste dependerá del proveedor y del uso real. No ofrecemos consumo ilimitado ni cargos sorpresa.</p>
          <div className="pricing-boundaries">
            <div className="pricing-boundaries-heading"><span className="section-kicker">QUÉ PAGAS Y QUÉ NO</span><h3>Una cuota clara.<br/><em>Los consumos, por separado.</em></h3><p>La suscripción propuesta cubre el acceso al software según el plan. Los servicios externos y los costes variables se identificarán antes de cualquier contratación.</p></div>
            <div className="pricing-boundaries-table" role="table" aria-label="Alcance de la suscripción y costes externos">
              <div className="pricing-boundaries-row pricing-boundaries-head" role="row"><span role="columnheader">Concepto</span><span role="columnheader">Tratamiento previsto</span></div>
              <div className="pricing-boundaries-row" role="row"><span role="cell">Acceso al espacio Client One</span><b role="cell">Incluido según plan</b></div>
              <div className="pricing-boundaries-row" role="row"><span role="cell">Configuración del perfil, servicios y reglas</span><b role="cell">Incluida según alcance del plan</b></div>
              <div className="pricing-boundaries-row" role="row"><span role="cell">Mensajería WhatsApp y cargos de Meta</span><b role="cell">Consumo externo aparte</b></div>
              <div className="pricing-boundaries-row" role="row"><span role="cell">Minutos de voz y llamadas telefónicas</span><b role="cell">Consumo externo aparte</b></div>
              <div className="pricing-boundaries-row" role="row"><span role="cell">Número de teléfono y proveedor SIP</span><b role="cell">Servicio externo aparte</b></div>
              <div className="pricing-boundaries-row" role="row"><span role="cell">Modelos de IA, voz y transcripción</span><b role="cell">Coste según proveedor y uso</b></div>
              <div className="pricing-boundaries-row" role="row"><span role="cell">Integraciones con calendarios u otras apps</span><b role="cell">Sujetas a disponibilidad y configuración</b></div>
              <div className="pricing-boundaries-row" role="row"><span role="cell">Implantación o soporte especializado</span><b role="cell">Condiciones por definir antes del lanzamiento</b></div>
            </div>
            <p className="pricing-boundaries-note">No se activará una suscripción ni se cobrará ningún servicio desde esta página. El desglose comercial definitivo se publicará antes de abrir la contratación.</p>
          </div>
          <div className="fit-panel">
            <div className="fit-heading"><span className="section-kicker">¿ES PARA TU EMPRESA?</span><h3>La mejor solución<br/><em>también sabe decir cuándo no encaja.</em></h3><p>Client One está pensado para procesos repetibles y reglas claras. No todas las empresas necesitan automatizar su recepción.</p></div>
            <div className="fit-columns">
              <div><b><Check size={14}/> Puede encajar si…</b><ul><li>Recibes conversaciones recurrentes por WhatsApp o teléfono con motivos relativamente previsibles.</li><li>Necesitas recoger datos y dejar solicitudes ordenadas.</li><li>Tu equipo pierde tiempo interrumpiendo tareas para responder o registrar contactos.</li><li>Puedes definir horarios, servicios, límites y cuándo debe intervenir una persona.</li></ul></div>
              <div><b><ShieldCheck size={14}/> Conviene valorar otra opción si…</b><ul><li>Casi todas las conversaciones requieren negociación o criterio experto inmediato.</li><li>No existe una persona o equipo que pueda hacerse cargo de las excepciones.</li><li>No puedes mantener actualizados los horarios, precios o servicios que la IA consultaría.</li><li>Necesitas una integración crítica que todavía no está disponible o probada.</li></ul></div>
            </div>
          </div>
          <div className="contact-strip"><div><h3>¿No tienes claro qué plan encaja?</h3><p>Primero entendemos cómo trabaja tu empresa. Después definimos la configuración y el coste real.</p></div><a href="#preguntas" className="button-primary">Resolver dudas <ArrowRight size={14}/></a></div>
        </div>
      </section>

      <section className="section faq-section">
        <div className="landing-container faq-layout">
          <Reveal><div className="section-kicker">07 <span>/</span> PREGUNTAS FRECUENTES</div><h2 id="preguntas" className="section-heading">Claro desde<br/><em>el primer día.</em></h2><p className="section-intro">Sin promesas ambiguas: esto es lo que debes saber antes de incorporar Client One.</p></Reveal>
          <div className="faq-list">
            <details><summary>¿El precio incluye mensajes de WhatsApp, llamadas o número de teléfono?</summary><p>No. Los precios mostrados son propuestas para el software. No incluyen cargos de Meta por mensajería, número telefónico, minutos de voz ni servicios externos. Esos costes dependen del proveedor, el país, la categoría de mensaje y el uso real. Se detallarán por separado antes de contratar.</p></details>
            <details><summary>¿Cómo se adapta Client One a mi empresa?</summary><p>Se configura con el nombre y datos públicos del negocio, sector, catálogo de servicios, horarios, zona horaria, instrucciones, tono y reglas de atención. El producto comparte un núcleo común, pero cada empresa dispone de su propio perfil y datos aislados. No se debe dar por activa una integración hasta configurarla y probarla.</p></details>
            <details><summary>¿Qué ocurre si la IA no sabe responder?</summary><p>Debe limitarse a la información configurada y disponible. Si no puede verificar un dato o completar una operación, debe indicarlo y dejar la petición preparada para que el equipo la revise. No debe inventar precios, disponibilidad ni confirmaciones.</p></details>
            <details><summary>¿Cómo se protegen los datos de mi empresa?</summary><p>Client One está diseñado con espacios de organización separados y permisos por rol. El backend valida cada operación contra la empresa y la sesión del usuario. La configuración final de privacidad, conservación y cumplimiento se documentará antes del lanzamiento comercial.</p></details>
            <details><summary>¿Qué canal incluye cada plan?</summary><p>El plan Mensajes incluye únicamente el canal WhatsApp. El plan Omnicanal añade recepción telefónica conectada al mismo perfil, contactos, solicitudes e historial. Para activar WhatsApp será necesario completar el alta de Meta, verificar el número de empresa y probar los flujos. Los cargos de Meta y otros proveedores se informarán aparte.</p></details>
            <details><summary>¿El agente de WhatsApp y el telefónico comparten información?</summary><p>Esa es la arquitectura prevista: ambos canales utilizan el mismo backend y los mismos datos de empresa. Una conversación podrá continuar por otro canal cuando el contacto se haya identificado de forma fiable dentro de esa empresa. No se fusionarán contactos de forma automática por un nombre parecido ni se compartirán datos entre empresas.</p></details>
            <details><summary>¿Se conecta con mi teléfono, calendario u otras herramientas?</summary><p>La arquitectura permite conectar canales y servicios externos, pero cada integración requiere configuración y pruebas propias. La telefonía, el calendario externo y otras conexiones no se consideran incluidas ni activas por defecto. Solo anunciaremos una integración como disponible cuando esté operativa.</p></details>
            <details><summary>¿Qué necesito para empezar?</summary><p>Un perfil de empresa con nombre, sector, servicios, horarios, datos de contacto e instrucciones de atención. Para recibir llamadas reales también será necesario configurar un proveedor de telefonía y completar las pruebas del agente antes de activarlo.</p></details>
            <details><summary>¿Qué diferencia hay entre los dos planes?</summary><p>Mensajes incluye atención por WhatsApp y registro de solicitudes. Omnicanal añade recepción telefónica conectada al mismo perfil, con historial compartido y gestión operativa desde ambos canales. Los canales externos requieren configuración y pueden generar costes de proveedor independientes.</p></details>
            <details><summary>¿Puede transferir una llamada a una persona?</summary><p>La derivación a una persona es una capacidad que debe configurarse con el proveedor de telefonía y las reglas de cada empresa. No la consideres disponible hasta que el destino, los horarios, los casos de excepción y la transferencia se hayan probado de extremo a extremo.</p></details>
            <details><summary>¿Qué pasa si una petición es urgente o delicada?</summary><p>El negocio debe definir criterios de prioridad y escalado. El agente debe recoger la información mínima, evitar diagnosticar o prometer actuaciones que no puede verificar y dirigir el caso al canal humano establecido por la empresa.</p></details>
            <details><summary>¿Puedo utilizar mis propios procesos y preguntas frecuentes?</summary><p>Sí, el diseño del producto contempla instrucciones y datos específicos de cada organización: servicios, horarios, ubicaciones, políticas y respuestas autorizadas. La configuración debe revisarse para evitar información desactualizada o instrucciones contradictorias.</p></details>
            <details><summary>¿Cómo sé si me compensa económicamente?</summary><p>Depende del volumen de conversaciones por canal, las consultas que se quedan sin atender, el tiempo que dedica el equipo a registrar información y los costes variables de mensajería y voz. Antes de contratar conviene comparar el coste total del servicio con el tiempo y las oportunidades que realmente recuperas; no publicamos porcentajes de ahorro sin datos medidos.</p></details>
            <details><summary>¿Client One sustituye a mi equipo?</summary><p>No. Está planteado para asumir tareas repetitivas de primera atención y organizar información. El equipo conserva el criterio, las decisiones excepcionales y la relación humana cuando el caso lo requiere.</p></details>
            <details><summary>¿Cómo funciona la prueba gratuita?</summary><p>La política prevista para el lanzamiento es una prueba de 14 días, sin tarjeta bancaria ni renovación automática. El periodo empezará cuando el canal incluido en el plan esté configurado y listo para probarse, no al crear la cuenta. Tendrá límites de uso razonables para controlar los costes variables de WhatsApp, IA y, en Omnicanal, voz y telefonía. Esta prueba todavía no está disponible porque la activación del agente y la facturación siguen en desarrollo.</p></details>
            <details><summary>¿Puedo cancelar fácilmente la suscripción?</summary><p>Sí. La política de Client One será que puedas cancelar desde Configuración con una acción clara, sin llamar, escribir un correo ni justificar tu decisión. La cancelación detendrá las renovaciones futuras y conservarás el acceso hasta el final del periodo ya pagado. No utilizaremos permanencias ocultas, botones confusos ni procesos diseñados para impedir que te marches. La facturación todavía no está activada, por lo que hoy no hay suscripciones ni cobros que cancelar.</p></details>
            <details><summary>¿Hay costes adicionales además de la cuota?</summary><p>El uso de WhatsApp y sus plantillas, telefonía, números, minutos, modelos de voz e IA y determinados servicios externos puede generar costes variables. Antes de contratar se indicará qué proveedor se utiliza, cómo se mide el consumo y quién factura cada concepto. No activaremos cargos sin informar de sus condiciones.</p></details>
            <details><summary>¿Puedo utilizar un número español que ya tengo?</summary><p>La posibilidad depende de tu operador, de la portabilidad o desvío disponibles y de la compatibilidad técnica del proveedor de telefonía. No damos por hecho que cualquier número pueda conectarse: se comprobará antes de configurar el servicio.</p></details>
            <details><summary>¿Qué ocurre con mis datos si dejo de utilizar Client One?</summary><p>La política definitiva de exportación, conservación y eliminación se publicará antes del lanzamiento comercial. No queremos prometer una modalidad de exportación o un plazo de borrado que todavía no esté implementado y documentado.</p></details>
            <details><summary>¿Está disponible para contratar y usar en producción?</summary><p>Todavía no. Client One está en desarrollo: no hay checkout, alta comercial autoservicio, número telefónico ni activación de llamadas en producción. Estamos construyendo y probando esos componentes antes de ofrecer el servicio. No queremos vender una función que aún no esté operativa.</p></details>
          </div>
        </div>
      </section>
    </main>

    <footer className="footer" id="contacto">
      <div className="landing-container">
        <div className="footer-top">
          <div className="footer-brand"><a href="#inicio" className="brand-lockup"><span className="brand-symbol"><Command size={17}/></span><span>CLIENT ONE<small>INTELLIGENT FRONT DESK</small></span></a><p>Recepción inteligente y coordinación operativa para que cada conversación tenga continuidad: del primer contacto al seguimiento del equipo.</p><div className="system-status"><i className="status-dot"/> Plataforma en evolución</div></div>
          <div className="footer-col"><b>Plataforma</b><a href="#plataforma">Capacidades</a><a href="#experiencia">Cómo funciona</a><a href="#casos-de-uso">Ejemplos</a><a href="#gestion">Qué incluye</a><a href="#preguntas">Preguntas frecuentes</a></div>
          <div className="footer-col"><b>Producto</b><a href="#planes">Precios</a><a href="#preguntas">Estado del producto</a><a href="./auth/">Acceder</a><a href="./auth/?mode=signup">Crear cuenta</a></div>
          <div className="footer-col"><b>Información</b><a href="#experiencia">Cómo funciona</a><a href="#inicio">Volver arriba <ArrowDown size={10} style={{ transform: 'rotate(180deg)', display: 'inline' }}/></a></div>
        </div>
        <div className="footer-bottom"><span>© {new Date().getFullYear()} Client One. Todos los derechos reservados.</span><span>Diseñado para operaciones que no se detienen.</span></div>
        <div className="footer-wordmark" aria-hidden="true">CLIENT ONE</div>
      </div>
    </footer>
  </div>;
}
