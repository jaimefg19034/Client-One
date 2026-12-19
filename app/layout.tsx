import type { Metadata, Viewport } from 'next';
import './globals.css';

export const metadata: Metadata = {
  title: 'Client One — La recepción que mueve tu negocio',
  description: 'Recepción inteligente para empresas de servicios. Atiende llamadas, recoge solicitudes y coordina citas con un flujo conectado a tus operaciones.',
  applicationName: 'Client One',
  keywords: ['recepcionista IA', 'atención telefónica', 'gestión de citas', 'empresas de servicios', 'automatización'],
  openGraph: {
    title: 'Client One — La recepción que mueve tu negocio',
    description: 'Cada conversación, conectada con la operación de tu empresa.',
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
  return (
    <html lang="es">
      <body>{children}</body>
    </html>
  );
}
