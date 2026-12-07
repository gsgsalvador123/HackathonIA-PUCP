import type { Nivel } from '@/lib/api';
import { NIVEL_UI } from '@/lib/api';

/** Marca: cuadro lima con un nevado de curvas de nivel y la chacra al pie. */
export function Marca({ className = 'h-8 w-8' }: { className?: string }) {
  return (
    <svg viewBox="0 0 32 32" className={className} aria-hidden="true">
      <rect width="32" height="32" rx="9" fill="#C6F25E" />
      <path d="M5 24 C9 23 12 13 16 7.5 C20 13 23 23 27 24" fill="none" stroke="#0E2A1F" strokeWidth="1.9" strokeLinecap="round" />
      <path d="M10 24 C12.5 23 14 17 16 13.5 C18 17 19.5 23 22 24" fill="none" stroke="#0E2A1F" strokeWidth="1.5" strokeLinecap="round" opacity=".55" />
      <circle cx="16" cy="22.6" r="2" fill="#0E2A1F" />
    </svg>
  );
}

/** Nivel con forma + color + palabra (▲ ALTO, ● MEDIO, ✓ BAJO): se entiende también sin color. */
export function NivelTag({ nivel, corto = false }: { nivel: Nivel | null; corto?: boolean }) {
  if (!nivel) return <span className="text-sm text-puna">Sin datos</span>;
  const u = NIVEL_UI[nivel];
  return (
    <span className={`inline-flex items-center gap-1.5 whitespace-nowrap rounded-full px-2.5 py-0.5 text-[13px] font-bold ${u.color} ${u.fondo}`}>
      <span aria-hidden="true">{u.forma}</span>{corto ? u.corto : u.texto}
    </span>
  );
}

const HELADA_UI: Record<string, { txt: string; cls: string; forma: string }> = {
  ALERTA: { txt: 'ALTO', cls: 'bg-helada text-white', forma: '▲' },
  VIGILANCIA: { txt: 'MEDIO', cls: 'bg-helada-claro text-helada', forma: '●' },
};

/** Helada: ALTO bajo 0 °C, MEDIO entre 0 y 2 °C. */
export function HeladaTag({ nivel }: { nivel?: string | null }) {
  const u = nivel ? HELADA_UI[nivel] : undefined;
  if (!u) return <span className="inline-flex items-center gap-1 text-[13px] text-puna"><span aria-hidden="true">✓</span>Sin helada</span>;
  return (
    <span className={`inline-flex items-center gap-1.5 whitespace-nowrap rounded-full px-2.5 py-0.5 text-[13px] font-bold ${u.cls}`}>
      <span aria-hidden="true">{u.forma}</span>{u.txt}
    </span>
  );
}

/** Franja oscura con una sola cifra y la acción principal. */
export function Hero({ cifra, titulo, texto, children }: { cifra: number | string; titulo: string; texto?: string; children?: React.ReactNode }) {
  return (
    <section className="relative grid grid-cols-[auto_1fr] items-center gap-x-4 gap-y-3 overflow-hidden rounded-tarjeta bg-marca px-5 py-4 text-marca-fondo sm:flex sm:gap-5 sm:px-6 sm:py-5">
      <div className="pointer-events-none absolute -right-10 -top-16 h-56 w-56 rounded-full border-[18px] border-marca-lima/10" />
      <span className="font-rotulo text-[44px] font-bold leading-none text-marca-lima tabular-nums sm:text-[56px]">{cifra}</span>
      <div className="relative min-w-0 flex-1">
        <p className="font-rotulo text-[18px] font-semibold leading-tight sm:text-[20px]">{titulo}</p>
        {texto && <p className="mt-1 hidden text-[14px] text-marca-fondo/70 sm:block">{texto}</p>}
      </div>
      {children && <div className="relative col-span-2 sm:col-span-1 [&>*]:w-full sm:[&>*]:w-auto">{children}</div>}
    </section>
  );
}

export function Cargando({ texto = 'Cargando' }: { texto?: string }) {
  return (
    <div className="flex items-center gap-3 p-6 text-puna" role="status">
      <svg viewBox="0 0 24 24" className="h-5 w-5 animate-spin" aria-hidden="true">
        <circle cx="12" cy="12" r="9" fill="none" stroke="#ECE6DA" strokeWidth="2" />
        <path d="M21 12a9 9 0 0 0-9-9" fill="none" stroke="#0E2A1F" strokeWidth="2" strokeLinecap="round" />
      </svg>
      {texto}…
    </div>
  );
}

export function Nota({ children }: { children: React.ReactNode }) {
  return <p className="border-l-2 border-marca-lima pl-3 text-[13px] leading-relaxed text-puna">{children}</p>;
}

export function Vacio({ titulo, children }: { titulo: string; children?: React.ReactNode }) {
  return (
    <div className="relative overflow-hidden rounded-tarjeta border border-dashed border-puna-clara bg-papel px-6 py-10 text-center">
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
    <div className="flex w-full overflow-hidden rounded-full bg-puna-linea" style={{ height: alto }} role="img"
      aria-label={`${n.APLICAR} aplicar, ${n.VIGILAR} vigilar, ${n['NO HACE FALTA']} sin riesgo`}>
      <span style={seg('APLICAR')} /><span style={seg('VIGILAR')} /><span style={seg('NO HACE FALTA')} />
    </div>
  );
}
