'use client';

import Link from 'next/link';
import { usePathname, useRouter } from 'next/navigation';
import { useEffect, useState } from 'react';
import { api } from '@/lib/api';
import { Marca } from './ui';

const NAV = [
  { href: '/', label: 'Panel' },
  { href: '/chacras', label: 'Chacras' },
  { href: '/productores', label: 'Productores' },
  { href: '/heladas', label: 'Heladas' },
  { href: '/reportes', label: 'Reportes de campo' },
  { href: '/comparador', label: 'Comparador' },
  { href: '/historial', label: 'Historial' },
  { href: '/simulador', label: 'WhatsApp' },
];
const ROL: Record<string, string> = { superadmin: 'Superadmin', admin: 'Coordinación', tecnico: 'Técnico de campo' };

export default function Shell({ children, ancho = true }: { children: React.ReactNode; ancho?: boolean }) {
  const path = usePathname();
  const router = useRouter();
  const [me, setMe] = useState<{ nombre: string; rol: string } | null>(null);
  const [menu, setMenu] = useState(false);

  useEffect(() => { api.me().then(setMe).catch(() => router.replace('/inicio')); }, [router]);
  useEffect(() => setMenu(false), [path]);
  const activo = (href: string) => (href === '/' ? path === '/' : path.startsWith(href));
  const salir = async () => { await api.logout().catch(() => null); router.replace('/inicio'); };

  return (
    <div className="min-h-screen">
      <header className="sticky top-0 z-30 border-b border-puna-linea bg-nieve/85 backdrop-blur-md">
        <div className="mx-auto flex h-14 max-w-[1500px] items-center gap-6 px-4 lg:px-6">
          <Link href="/" className="flex shrink-0 items-center gap-2">
            <Marca />
            <span className="leading-none">
              <span className="block font-rotulo text-[18px] font-extrabold tracking-[-0.02em]">RanchaAlerta</span>
              <span className="block text-[11px] text-puna">Alertas para tu chacra</span>
            </span>
          </Link>
          <nav className="hidden flex-1 items-center gap-1 lg:flex" aria-label="Principal">
            {NAV.map((n) => (
              <Link key={n.href} href={n.href} aria-current={activo(n.href) ? 'page' : undefined}
                className={`rounded-[3px] px-2.5 py-1.5 text-[14px] font-medium transition-colors ${activo(n.href)
                  ? 'bg-curva text-nieve' : 'text-puna hover:text-curva'}`}>
                {n.label}
              </Link>
            ))}
          </nav>
          <div className="ml-auto hidden items-center gap-3 text-right lg:flex">
            <div className="leading-tight">
              <p className="text-sm font-medium">{me?.nombre ?? ''}</p>
              <p className="text-[12px] text-puna">{me ? ROL[me.rol] ?? me.rol : ''}</p>
            </div>
            <button onClick={salir} className="boton-linea !px-2.5 !py-1 text-sm">Salir</button>
          </div>
          <button className="ml-auto rounded border border-puna-linea px-2.5 py-1 text-sm lg:hidden" onClick={() => setMenu(!menu)}
            aria-expanded={menu} aria-controls="menu-movil">Menú</button>
        </div>
        {menu && (
          <nav id="menu-movil" className="border-t border-puna-linea bg-nieve px-4 py-2 lg:hidden" aria-label="Principal">
            {NAV.map((n) => (
              <Link key={n.href} href={n.href} className={`block py-2 text-[16px] ${activo(n.href) ? 'text-curva' : 'text-puna'}`}>{n.label}</Link>
            ))}
            <button onClick={salir} className="mt-2 py-2 font-rotulo text-lg text-alto">Salir</button>
          </nav>
        )}
      </header>
      <main className={ancho ? 'aparece mx-auto max-w-[1500px] px-4 py-6 lg:px-6' : ''}>{children}</main>
    </div>
  );
}
