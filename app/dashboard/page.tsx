'use client';

import '../../src/styles.css';

import dynamic from 'next/dynamic';

const Workspace = dynamic(() => import('../../src/App'), {
  ssr: false,
  loading: () => <main style={{ minHeight: '100vh', display: 'grid', placeItems: 'center', background: '#080d15', color: '#b9c7d9', fontFamily: 'Arial, sans-serif' }}>Preparando tu espacio de Client One…</main>,
});

export default function DashboardPage() {
  return <Workspace />;
}
