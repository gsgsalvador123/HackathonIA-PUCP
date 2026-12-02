'use client';

import Link from 'next/link';
import { usePathname, useRouter } from 'next/navigation';
import { useEffect, useState } from 'react';
import { api } from '@/lib/api';
import { Logo } from './ui';

const NAV = [
  { href: '/', label: 'Panel', icon: 'M3 12l9-8 9 8M5 10v10h14V10' },
  { href: '/comparador', label: 'Comparador', icon: 'M4 5h7v14H4zM13 5h7v14h-7z' },
  { href: '/tecnico', label: 'Técnico de campo', icon: 'M12 21s-7-6.2-7-11a7 7 0 0114 0c0 4.8-7 11-7 11zM12 12.5a2.5 2.5 0 100-5 2.5 2.5 0 000 5z' },
  { href: '/simulador', label: 'Simulador WhatsApp', icon: 'M5 18l-1 3 3.2-1A9 9 0 1012 3a9 9 0 00-7 15z' },
];

const ROL: Record<string, string> = { superadmin: 'Superadmin', admin: 'Administración', tecnico: 'Técnico' };

export default function Shell({ children }: { children: React.ReactNode }) {
  const path = usePathname();
  const router = useRouter();
  const [me, setMe] = useState<{ nombre: string; rol: string } | null>(null);
  const [abierto, setAbierto] = useState(false);

  useEffect(() => { api.me().then(setMe).catch(() => router.replace('/login')); }, [router]);
  useEffect(() => setAbierto(false), [path]);

  const salir = async () => { await api.logout().catch(() => null); router.replace('/login'); };

  const nav = (
    <nav className="flex flex-col gap-1">
      {NAV.map((n) => {
        const activo = n.href === '/' ? path === '/' : path.startsWith(n.href);
        return (
          <Link key={n.href} href={n.href}
            className={`flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm transition ${activo
              ? 'bg-chacra-800 text-white' : 'text-chacra-100/80 hover:bg-chacra-800/60 hover:text-white'}`}>
            <svg viewBox="0 0 24 24" className="h-5 w-5 shrink-0" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round"><path d={n.icon} /></svg>
            {n.label}
          </Link>
        );
      })}
    </nav>
  );

  return (
    <div className="min-h-screen lg:pl-64">
      <aside className={`fixed inset-y-0 left-0 z-40 w-64 transform bg-chacra-950 p-4 transition lg:translate-x-0 ${abierto ? 'translate-x-0' : '-translate-x-full'}`}>
        <div className="mb-8 flex items-center gap-3 px-2 pt-1">
          <Logo />
          <div>
            <p className="text-[15px] font-semibold text-white">RanchaAlerta</p>
            <p className="text-[11px] text-chacra-300">Callejón de Huaylas · 3 km</p>
          </div>
        </div>
        {nav}
        <div className="absolute inset-x-4 bottom-4 rounded-xl bg-chacra-900/70 p-3">
          <p className="truncate text-sm text-white">{me?.nombre ?? '…'}</p>
          <p className="text-xs text-chacra-300">{me ? ROL[me.rol] ?? me.rol : ''}</p>
          <button onClick={salir} className="mt-2 text-xs text-chacra-200 underline-offset-2 hover:underline">Cerrar sesión</button>
        </div>
      </aside>
      {abierto && <div className="fixed inset-0 z-30 bg-black/30 lg:hidden" onClick={() => setAbierto(false)} />}
      <header className="sticky top-0 z-20 flex items-center gap-3 border-b border-stone-200/70 bg-[#f6f5f0]/90 px-4 py-3 backdrop-blur lg:hidden">
        <button aria-label="Menú" onClick={() => setAbierto(true)} className="rounded-lg p-1.5 ring-1 ring-stone-200">
          <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="2"><path d="M4 7h16M4 12h16M4 17h16" /></svg>
        </button>
        <Logo className="h-7 w-7" /><span className="font-semibold">RanchaAlerta</span>
      </header>
      <main className="mx-auto max-w-[1400px] p-4 lg:p-8">{children}</main>
    </div>
  );
}
