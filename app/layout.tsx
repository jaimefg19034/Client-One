import type { Metadata, Viewport } from 'next';
import './globals.css';

export const metadata: Metadata = {
  metadataBase: new URL('https://clientone.ai'),
  title: 'Client One — Cada llamada. Cada solicitud. Bajo control.',
  description: 'Recepción inteligente para empresas de servicios. Atiende llamadas, recoge solicitudes y conecta cada conversación con agenda y operaciones.',
  applicationName: 'Client One',
  keywords: ['Client One', 'recepcionista IA', 'atención telefónica', 'gestión de citas', 'empresas de servicios', 'automatización'],
  openGraph: {
    title: 'Client One — Cada llamada. Cada solicitud. Bajo control.',
    description: 'La recepción inteligente que conecta conversaciones, clientes y operaciones.',
    type: 'website',
    locale: 'es_ES',
  },
  robots: { index: true, follow: true },
};

export const viewport: Viewport = {
  themeColor: '#030305',
  colorScheme: 'dark',
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return <html lang="es"><body>{children}</body></html>;
}
