import type { Nivel } from '@/lib/api';
import { NIVEL_UI } from '@/lib/api';

export function Logo({ className = 'h-8 w-8' }: { className?: string }) {
  return (
    <svg viewBox="0 0 40 40" className={className} aria-hidden="true">
      <rect width="40" height="40" rx="11" fill="#23532e" />
      <path d="M8 27c5-1 8-4 10-9 2 5 6 8 14 9" fill="none" stroke="#b9d9be" strokeWidth="1.6" strokeLinecap="round" />
      <path d="M11 30h18" stroke="#8bbf94" strokeWidth="1.6" strokeLinecap="round" />
      <path d="M21 9c4 0 7 3 7 7-4 0-7-3-7-7z" fill="#5a9f67" />
      <path d="M21 9c-3 1-5 4-4 8 3-1 5-4 4-8z" fill="#8bbf94" />
      <circle cx="27.5" cy="25.5" r="3.2" fill="#d2b28c" />
    </svg>
  );
}

export function NivelBadge({ nivel, peq = false }: { nivel: Nivel | null; peq?: boolean }) {
  if (!nivel) return <span className="chip bg-stone-50 text-stone-500 ring-stone-200">Sin datos</span>;
  const u = NIVEL_UI[nivel];
  return (
    <span className={`chip ${u.fondo} ${u.color} ${peq ? '!px-2 !py-0.5' : ''}`}>
      <span className="h-2 w-2 rounded-full" style={{ background: u.punto }} />
      {u.etiqueta}
    </span>
  );
}

export function Kpi({ titulo, valor, sub, acento }: { titulo: string; valor: string | number; sub?: string; acento?: string }) {
  return (
    <div className="tarjeta p-4">
      <p className="etiqueta">{titulo}</p>
      <p className="mt-2 text-3xl font-semibold tabular-nums tracking-tight" style={acento ? { color: acento } : undefined}>{valor}</p>
      {sub && <p className="mt-1 text-xs text-stone-500">{sub}</p>}
    </div>
  );
}

export function Cargando({ texto = 'Cargando…' }: { texto?: string }) {
  return (
    <div className="flex items-center gap-3 p-6 text-sm text-stone-500">
      <span className="h-4 w-4 animate-spin rounded-full border-2 border-chacra-200 border-t-chacra-600" />
      {texto}
    </div>
  );
}

export function Aviso({ children }: { children: React.ReactNode }) {
  return (
    <p className="rounded-xl bg-tierra-50 px-3 py-2 text-xs leading-relaxed text-tierra-800 ring-1 ring-tierra-200">{children}</p>
  );
}
