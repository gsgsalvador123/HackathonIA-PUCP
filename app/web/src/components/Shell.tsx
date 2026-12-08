'use client';

import Link from 'next/link';
import { usePathname, useRouter } from 'next/navigation';
import { useEffect, useState } from 'react';
import { api } from '@/lib/api';
import { Marca } from './ui';

// Íconos de trazo simple (24×24) para la barra lateral y la barra inferior del celular.
const ICONO: Record<string, string> = {
  resumen: 'M4 13h6V4H4zM14 20h6v-9h-6zM4 20h6v-3H4zM14 7h6V4h-6z',
  chacras: 'M3 20h18M5 20V10l7-5 7 5v10M9 20v-5h6v5',
  reportes: 'M4 6h16v12H4zM4 15l4-4 4 4 3-3 5 5M15 9h.01',
  heladas: 'M12 3v18M4.2 7.5l15.6 9M4.2 16.5l15.6-9M9 4.5l3 2 3-2M9 19.5l3-2 3 2',
  productores: 'M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM2 21v-1a6 6 0 0 1 12 0v1M17 11a3 3 0 1 0 0-6M22 21v-1a5 5 0 0 0-4-4.9',
  mapa: 'M9 4 3 6v14l6-2 6 2 6-2V4l-6 2zM9 4v14M15 6v14',
  comparador: 'M12 3v18M5 8l-3 4 3 4M19 8l3 4-3 4',
  historial: 'M3 12a9 9 0 1 0 3-6.7L3 8M3 3v5h5M12 7v5l3 2',
  simulador: 'M4 20l1.3-3.9A8 8 0 1 1 8 19z M9 10h6M9 13h4',
  mas: 'M5 12h.01M12 12h.01M19 12h.01',
};

function Icono({ n, className = 'h-5 w-5' }: { n: string; className?: string }) {
  return (
    <svg viewBox="0 0 24 24" className={className} fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round"
      strokeLinejoin="round" aria-hidden="true"><path d={ICONO[n]} /></svg>
  );
}

const NAV = [
  { href: '/', label: 'Resumen', i: 'resumen' },
  { href: '/chacras', label: 'Chacras', i: 'chacras' },
  { href: '/reportes', label: 'Reportes de campo', i: 'reportes', contador: true },
  { href: '/heladas', label: 'Heladas', i: 'heladas' },
  { href: '/productores', label: 'Productores', i: 'productores' },
  { href: '/mapa', label: 'Mapa y relieve 3D', i: 'mapa' },
  { href: '/comparador', label: 'Comparador', i: 'comparador' },
  { href: '/historial', label: 'Historial', i: 'historial' },
  { href: '/simulador', label: 'Simulador WhatsApp', i: 'simulador' },
];
const INFERIOR = ['/', '/chacras', '/reportes'];
const ROL: Record<string, string> = { superadmin: 'Superadmin', admin: 'Coordinación', tecnico: 'Técnica de campo' };

export default function Shell({ children, ancho = true }: { children: React.ReactNode; ancho?: boolean }) {
  const path = usePathname();
  const router = useRouter();
  const [me, setMe] = useState<{ nombre: string; rol: string } | null>(null);
  const [pendientes, setPendientes] = useState(0);
  const [mas, setMas] = useState(false);

  useEffect(() => { api.me().then(setMe).catch(() => router.replace('/inicio')); }, [router]);
  useEffect(() => {
    setMas(false);
    api.kpis().then((k) => setPendientes(k.reportes_pendientes)).catch(() => null);
  }, [path]);
  const activo = (href: string) => (href === '/' ? path === '/' : path.startsWith(href));
  const salir = async () => { await api.logout().catch(() => null); router.replace('/inicio'); };
  const iniciales = (me?.nombre ?? '').replace('Ing. ', '').split(' ').map((x) => x[0]).slice(0, 2).join('');

  const Contador = ({ claro = false }: { claro?: boolean }) => pendientes > 0
    ? <span className={`ml-auto inline-flex h-5 min-w-5 items-center justify-center rounded-full px-1.5 text-[11px] font-bold ${claro ? 'bg-alto text-white' : 'bg-alto text-white'}`}
      aria-label={`${pendientes} por revisar`}>{pendientes}</span> : null;

  return (
    <div className="min-h-screen lg:pl-[248px]">
      {/* Barra lateral (escritorio) */}
      <aside className="fixed inset-y-0 left-0 z-30 hidden w-[248px] flex-col border-r border-puna-linea bg-papel/85 text-tinta backdrop-blur lg:flex">
        <Link href="/" className="flex items-center gap-2.5 px-5 pb-6 pt-5">
          <Marca />
          <span className="leading-none">
            <span className="block font-rotulo text-[18px] font-bold tracking-[-0.01em]">RanchaAlerta</span>
            <span className="block text-[12px] text-puna">Panel del técnico</span>
          </span>
        </Link>
        <nav className="flex-1 space-y-1 overflow-y-auto px-3" aria-label="Principal">
          {NAV.map((n) => (
            <Link key={n.href} href={n.href} aria-current={activo(n.href) ? 'page' : undefined}
              className={`flex min-h-[44px] items-center gap-3 rounded px-3 text-[14.5px] font-medium transition-colors ${activo(n.href)
                ? 'bg-curva/10 text-curva shadow-[inset_3px_0_0_#7CC8FF]' : 'text-tinta-suave hover:bg-curva/[0.05] hover:text-tinta'}`}>
              <Icono n={n.i} />{n.label}{n.contador && <Contador />}
            </Link>
          ))}
        </nav>
        <div className="m-3 flex items-center gap-3 rounded border border-puna-linea bg-nieve/60 p-3">
          <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-curva/15 font-rotulo text-[13px] font-bold text-curva">{iniciales}</span>
          <div className="min-w-0 flex-1 leading-tight">
            <p className="truncate text-[13.5px] font-semibold">{me?.nombre ?? ''}</p>
            <p className="truncate text-[12px] text-puna">{me ? ROL[me.rol] ?? me.rol : ''}</p>
          </div>
          <button onClick={salir} className="rounded px-2 py-1 text-[12px] text-puna hover:text-curva">Salir</button>
        </div>
      </aside>

      {/* Barra superior (celular) */}
      <header className="sticky top-0 z-30 flex h-14 items-center gap-2.5 border-b border-puna-linea bg-papel/90 px-4 text-tinta backdrop-blur lg:hidden">
        <Marca className="h-7 w-7" />
        <span className="font-rotulo text-[17px] font-bold">RanchaAlerta</span>
        <span className="ml-auto truncate text-[12px] text-puna">{me?.nombre ?? ''}</span>
      </header>

      <main className={ancho ? 'aparece mx-auto max-w-[1400px] overflow-x-clip px-4 pb-24 pt-5 lg:px-8 lg:pb-10 lg:pt-7' : 'pb-16 lg:pb-0'}>{children}</main>

      {/* Barra inferior (celular): Resumen, Chacras, Reportes y Más */}
      <nav className="fixed inset-x-0 bottom-0 z-30 grid h-[60px] grid-cols-4 border-t border-puna-linea bg-papel/95 pb-[env(safe-area-inset-bottom)] backdrop-blur lg:hidden" aria-label="Principal">
        {NAV.filter((n) => INFERIOR.includes(n.href)).map((n) => (
          <Link key={n.href} href={n.href} aria-current={activo(n.href) ? 'page' : undefined}
            className={`relative flex min-h-[52px] flex-col items-center justify-center gap-0.5 text-[11.5px] font-medium ${activo(n.href) ? 'text-curva' : 'text-puna'}`}>
            <span className={`flex h-7 w-12 items-center justify-center rounded-full ${activo(n.href) ? 'bg-curva/15' : ''}`}><Icono n={n.i} /></span>
            {n.href === '/reportes' ? 'Reportes' : n.label}
            {n.contador && pendientes > 0 && <span className="absolute right-[22%] top-1 h-4 min-w-4 rounded-full bg-alto px-1 text-[10px] font-bold leading-4 text-white">{pendientes}</span>}
          </Link>
        ))}
        <button onClick={() => setMas(!mas)} aria-expanded={mas} aria-controls="menu-mas"
          className={`flex min-h-[52px] flex-col items-center justify-center gap-0.5 text-[11.5px] font-medium ${mas ? 'text-curva' : 'text-puna'}`}>
          <span className={`flex h-7 w-12 items-center justify-center rounded-full ${mas ? 'bg-curva/15' : ''}`}><Icono n="mas" /></span>Más
        </button>
      </nav>
      {mas && (
        <div className="fixed inset-0 z-20 bg-nieve/70 lg:hidden" onClick={() => setMas(false)}>
          <nav id="menu-mas" className="absolute inset-x-0 bottom-[60px] rounded-t-tarjeta border border-puna-linea bg-papel p-3 shadow-hoja" aria-label="Más secciones" onClick={(e) => e.stopPropagation()}>
            {NAV.filter((n) => !INFERIOR.includes(n.href)).map((n) => (
              <Link key={n.href} href={n.href} className={`flex min-h-[52px] items-center gap-3 rounded px-3 text-[16px] ${activo(n.href) ? 'bg-curva/10 font-semibold text-curva' : 'text-tinta'}`}>
                <Icono n={n.i} />{n.label}
              </Link>
            ))}
            <button onClick={salir} className="mt-1 flex min-h-[52px] w-full items-center rounded px-3 text-[16px] font-medium text-alto">Salir</button>
          </nav>
        </div>
      )}
    </div>
  );
}
