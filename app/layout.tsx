import type { Metadata, Viewport } from 'next';
import './globals.css';

export const metadata: Metadata = {
  metadataBase: new URL('https://jaimefg19034.github.io/Client-One/'),
  alternates: { canonical: '/' },
  title: 'Client One — Cada llamada. Cada solicitud. Bajo control.',
  description: 'Recepción inteligente para empresas de servicios: atiende llamadas, recoge solicitudes, organiza contactos y conecta conversaciones con agenda y equipo. Conoce Client One.',
  applicationName: 'Client One',
  formatDetection: { telephone: false, date: false, address: false, email: false },
  keywords: ['Client One', 'recepcionista virtual IA', 'recepcionista telefónico', 'atención al cliente para empresas', 'gestión de solicitudes', 'agenda de citas', 'empresas de servicios', 'automatización de recepción'],
  openGraph: {
    title: 'Client One — Cada llamada. Cada solicitud. Bajo control.',
    description: 'La recepción inteligente que conecta conversaciones, clientes y operaciones.',
    type: 'website',
    locale: 'es_ES',
    siteName: 'Client One',
  },
  twitter: { card: 'summary', title: 'Client One — Cada llamada. Cada solicitud. Bajo control.', description: 'La recepción inteligente que conecta conversaciones, clientes y operaciones.' },
  robots: { index: true, follow: true },
};

export const viewport: Viewport = {
  themeColor: '#030305',
  colorScheme: 'dark',
};

const structuredData = {
  "@context": "https://schema.org",
  "@graph": [
    {
      "@type": "Organization",
      "@id": "https://jaimefg19034.github.io/Client-One/#organization",
      name: "Client One",
      url: "https://jaimefg19034.github.io/Client-One/",
      description: "Plataforma en desarrollo de recepción inteligente y coordinación operativa para empresas."
    },
    {
      "@type": "WebSite",
      "@id": "https://jaimefg19034.github.io/Client-One/#website",
      url: "https://jaimefg19034.github.io/Client-One/",
      name: "Client One",
      inLanguage: "es-ES",
      publisher: { "@id": "https://jaimefg19034.github.io/Client-One/#organization" }
    }
  ]
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return <html lang="es"><head><script type="application/ld+json" dangerouslySetInnerHTML={{ __html: JSON.stringify(structuredData).replace(/</g, "\\u003c") }}/><link rel="preconnect" href="https://fonts.googleapis.com"/><link rel="preconnect" href="https://fonts.gstatic.com" crossOrigin="anonymous"/><link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&family=Space+Grotesk:wght@400;500;600;700&display=swap" rel="stylesheet"/><script type="application/ld+json" dangerouslySetInnerHTML={{__html: JSON.stringify({"@context":"https://schema.org","@graph":[{"@type":"Organization","@id":"https://jaimefg19034.github.io/Client-One/#organization","name":"Client One","url":"https://jaimefg19034.github.io/Client-One/","description":"Plataforma en desarrollo de recepción inteligente y coordinación operativa para empresas de servicios."},{"@type":"WebSite","@id":"https://jaimefg19034.github.io/Client-One/#website","url":"https://jaimefg19034.github.io/Client-One/","name":"Client One","inLanguage":"es-ES","publisher":{"@id":"https://jaimefg19034.github.io/Client-One/#organization"}}]}).replace(/</g,"\\u003c")}}/></head><body>{children}</body></html>;
}
