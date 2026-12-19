import type { Metadata, Viewport } from 'next';
import '../src/styles.css';
import './globals.css';

export const metadata: Metadata = {
  title: 'Client One — Cada llamada. Cada solicitud. Bajo control.',
  description: 'Recepción inteligente para empresas de servicios. Atiende llamadas, recoge solicitudes y conecta cada conversación con agenda y operaciones.',
  applicationName: 'Client One',
  formatDetection: { telephone: false, date: false, address: false, email: false },
  keywords: ['Client One', 'recepcionista IA', 'atención telefónica', 'gestión de citas', 'empresas de servicios', 'automatización'],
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

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return <html lang="es"><head><link rel="preconnect" href="https://fonts.googleapis.com"/><link rel="preconnect" href="https://fonts.gstatic.com" crossOrigin="anonymous"/><link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&family=Space+Grotesk:wght@400;500;600;700&display=swap" rel="stylesheet"/></head><body>{children}</body></html>;
}
