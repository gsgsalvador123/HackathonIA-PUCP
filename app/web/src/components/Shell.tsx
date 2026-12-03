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

  useEffect(() => { api.me().then(setMe).catch(() => router.replace('/login')); }, [router]);
  useEffect(() => setMenu(false), [path]);
  const activo = (href: string) => (href === '/' ? path === '/' : path.startsWith(href));
  const salir = async () => { await api.logout().catch(() => null); router.replace('/login'); };

  return (
    <div className="min-h-screen">
      <header className="sticky top-0 z-30 border-b border-puna-linea bg-papel/95 backdrop-blur">
        <div className="mx-auto flex h-14 max-w-[1500px] items-center gap-6 px-4 lg:px-6">
          <Link href="/" className="flex shrink-0 items-center gap-2">
            <Marca />
            <span className="font-rotulo text-[21px] font-bold tracking-[-0.01em]">RanchaAlerta</span>
          </Link>
          <nav className="hidden flex-1 items-stretch gap-1 self-stretch lg:flex" aria-label="Principal">
            {NAV.map((n) => (
              <Link key={n.href} href={n.href} aria-current={activo(n.href) ? 'page' : undefined}
                className={`flex items-center border-b-2 px-2.5 font-rotulo text-[16px] font-medium transition-colors ${activo(n.href)
                  ? 'border-curva text-tinta' : 'border-transparent text-puna hover:text-tinta'}`}>
                {n.label}
              </Link>
            ))}
          </nav>
          <div className="ml-auto hidden items-center gap-3 text-right lg:flex">
            <div className="leading-tight">
              <p className="text-sm font-medium">{me?.nombre ?? ''}</p>
              <p className="text-xs text-puna">{me ? ROL[me.rol] ?? me.rol : ''}</p>
            </div>
            <button onClick={salir} className="boton-linea !px-2.5 !py-1 text-sm">Salir</button>
          </div>
          <button className="ml-auto rounded border border-puna-linea px-2.5 py-1 font-rotulo lg:hidden" onClick={() => setMenu(!menu)}
            aria-expanded={menu} aria-controls="menu-movil">Menú</button>
        </div>
        {menu && (
          <nav id="menu-movil" className="border-t border-puna-linea bg-papel px-4 py-2 lg:hidden" aria-label="Principal">
            {NAV.map((n) => (
              <Link key={n.href} href={n.href} className={`block py-2 font-rotulo text-lg ${activo(n.href) ? 'text-tinta' : 'text-puna'}`}>{n.label}</Link>
            ))}
            <button onClick={salir} className="mt-2 py-2 font-rotulo text-lg text-alto">Salir</button>
          </nav>
        )}
      </header>
      <main className={ancho ? 'mx-auto max-w-[1500px] px-4 py-6 lg:px-6' : ''}>{children}</main>
    </div>
  );
}
