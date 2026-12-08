import type { Nivel } from '@/lib/api';
import { NIVEL_UI } from '@/lib/api';

/** Marca: curvas de nivel de un nevado y la chacra al pie (azul hielo y turquesa). */
export function Marca({ className = 'h-8 w-8' }: { className?: string }) {
  return (
    <svg viewBox="0 0 32 32" className={className} aria-hidden="true">
      <path d="M3 26 C8 25 11 13 16 6 C21 13 24 25 29 26" fill="none" stroke="#7CC8FF" strokeWidth="1.6" strokeLinecap="round" />
      <path d="M8 26 C11 25 13 17 16 12 C19 17 21 25 24 26" fill="none" stroke="#7CC8FF" strokeWidth="1.3" strokeLinecap="round" opacity=".7" />
      <path d="M13 9.5 L16 6 L19 9.5" fill="none" stroke="#5EEAD4" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
      <circle cx="16" cy="24" r="2.2" fill="#34D399" />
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
  ALERTA: { txt: 'ALTO', cls: 'bg-helada text-nieve', forma: '▲' },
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

/** Franja principal: una sola cifra y la acción, sobre curvas de nivel animadas. */
export function Hero({ cifra, titulo, texto, children }: { cifra: number | string; titulo: string; texto?: string; children?: React.ReactNode }) {
  return (
    <section className="relative grid grid-cols-[auto_1fr] items-center gap-x-4 gap-y-3 overflow-hidden rounded-tarjeta border border-curva/20 bg-gradient-to-r from-curva/[0.10] via-papel/90 to-papel/80 px-5 py-4 shadow-hoja backdrop-blur-sm sm:flex sm:gap-6 sm:px-6 sm:py-5">
      <svg className="pointer-events-none absolute -right-6 -top-10 h-[220px] w-[420px] opacity-40" viewBox="0 0 420 220" aria-hidden="true">
        {[0, 1, 2, 3, 4, 5].map((k) => (
          <path key={k} d={`M0 ${200 - k * 8} C90 ${195 - k * 10} 150 ${90 + k * 14} 230 ${40 + k * 18} S360 ${150 - k * 6} 420 ${120 - k * 4}`}
            fill="none" stroke={k % 2 ? '#5EEAD4' : '#7CC8FF'} strokeWidth="1" opacity={0.25 + k * 0.08} />
        ))}
      </svg>
      <span className="font-rotulo text-[44px] font-bold leading-none text-curva tabular-nums [text-shadow:0_0_28px_rgba(124,200,255,.45)] sm:text-[56px]">{cifra}</span>
      <div className="relative min-w-0 flex-1">
        <p className="font-rotulo text-[18px] font-semibold leading-tight sm:text-[20px]">{titulo}</p>
        {texto && <p className="mt-1 hidden text-[14px] text-tinta-suave sm:block">{texto}</p>}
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
