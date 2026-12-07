import type { Nivel } from '@/lib/api';
import { NIVEL_UI } from '@/lib/api';

/** Marca: tres curvas de nivel que forman un nevado, con la chacra al pie. */
export function Marca({ className = 'h-7 w-7' }: { className?: string }) {
  return (
    <svg viewBox="0 0 32 32" className={className} aria-hidden="true">
      <path d="M3 26 C8 25 11 13 16 6 C21 13 24 25 29 26" fill="none" stroke="#7CC8FF" strokeWidth="1.6" strokeLinecap="round" />
      <path d="M8 26 C11 25 13 17 16 12 C19 17 21 25 24 26" fill="none" stroke="#7CC8FF" strokeWidth="1.3" strokeLinecap="round" opacity=".7" />
      <path d="M13 9.5 L16 6 L19 9.5" fill="none" stroke="#5EEAD4" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
      <circle cx="16" cy="24" r="2.2" fill="#34D399" />
    </svg>
  );
}

/** Nivel de riesgo como cuadro de leyenda de mapa. */
export function NivelTag({ nivel, corto = false }: { nivel: Nivel | null; corto?: boolean }) {
  if (!nivel) return <span className="text-sm text-puna">Sin datos</span>;
  const u = NIVEL_UI[nivel];
  return (
    <span className={`inline-flex items-center gap-1.5 font-rotulo text-[15px] font-semibold ${u.color}`}>
      <span className="h-2.5 w-2.5 rounded-[2px]" style={{ background: u.hex }} aria-hidden="true" />
      {corto ? u.corto : u.texto}
    </span>
  );
}

export function Cargando({ texto = 'Cargando' }: { texto?: string }) {
  return (
    <div className="flex items-center gap-3 p-6 text-puna" role="status">
      <svg viewBox="0 0 24 24" className="h-5 w-5 animate-spin" aria-hidden="true">
        <circle cx="12" cy="12" r="9" fill="none" stroke="#1A2235" strokeWidth="2" />
        <path d="M21 12a9 9 0 0 0-9-9" fill="none" stroke="#5EEAD4" strokeWidth="2" strokeLinecap="round" />
      </svg>
      {texto}…
    </div>
  );
}

export function Nota({ children }: { children: React.ReactNode }) {
  return <p className="border-l-2 border-curva-clara pl-3 text-[13px] leading-relaxed text-puna">{children}</p>;
}

export function Vacio({ titulo, children }: { titulo: string; children?: React.ReactNode }) {
  return (
    <div className="relative overflow-hidden rounded border border-dashed border-puna-clara bg-papel px-6 py-10 text-center">
      <div className="pointer-events-none absolute inset-0 opacity-30" style={{ backgroundImage: 'url(/relieve.svg)', backgroundSize: 'cover' }} />
      <p className="relative font-rotulo text-lg font-semibold">{titulo}</p>
      {children && <div className="relative mx-auto mt-2 max-w-md text-sm text-puna">{children}</div>}
    </div>
  );
}

export function Error({ texto }: { texto: string }) {
  return <p role="alert" className="rounded border border-alto/30 bg-alto-claro px-3 py-2 text-sm text-alto">{texto}</p>;
}

/** Barra apilada de niveles (aplicar / vigilar / sin riesgo). */
export function BarraNiveles({ n, alto = 8 }: { n: Record<Nivel, number>; alto?: number }) {
  const total = Math.max(1, n.APLICAR + n.VIGILAR + n['NO HACE FALTA']);
  const seg = (k: Nivel) => ({ width: `${(100 * n[k]) / total}%`, background: NIVEL_UI[k].hex });
  return (
    <div className="flex w-full overflow-hidden rounded-[2px] bg-puna-linea" style={{ height: alto }} role="img"
      aria-label={`${n.APLICAR} aplicar, ${n.VIGILAR} vigilar, ${n['NO HACE FALTA']} sin riesgo`}>
      <span style={seg('APLICAR')} /><span style={seg('VIGILAR')} /><span style={seg('NO HACE FALTA')} />
    </div>
  );
}
