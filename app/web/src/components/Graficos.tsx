// Gráficos SVG livianos (sin dependencias) para series horarias y barras diarias.

interface Linea { valores: number[]; color: string; etiqueta: string; punteada?: boolean }

export function Serie({ tiempos, lineas, unidad, alto = 150, refIdx, banda, bandaColor = '#34D399' }: {
  tiempos: string[]; lineas: Linea[]; unidad: string; alto?: number; refIdx?: number; banda?: [number, number]; bandaColor?: string;
}) {
  const W = 760, H = alto, pl = 40, pr = 10, pt = 12, pb = 22;
  const todos = lineas.flatMap((l) => l.valores).filter((v) => Number.isFinite(v));
  let lo = Math.min(...todos), hi = Math.max(...todos);
  if (banda) { lo = Math.min(lo, banda[0]); hi = Math.max(hi, banda[1]); }
  const pad = (hi - lo) * 0.08 || 1; lo -= pad; hi += pad;
  const n = tiempos.length;
  const x = (i: number) => pl + (i / Math.max(1, n - 1)) * (W - pl - pr);
  const y = (v: number) => pt + (1 - (v - lo) / (hi - lo)) * (H - pt - pb);
  const ticks = Array.from({ length: 4 }, (_, k) => lo + ((k + 0.5) * (hi - lo)) / 4);
  const dias = tiempos.map((t, i) => ({ t, i })).filter(({ t }) => t.endsWith('T00:00'));
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="w-full" role="img" aria-label={lineas.map((l) => l.etiqueta).join(', ')}>
      {banda && <rect x={pl} width={W - pl - pr} y={y(banda[1])} height={y(banda[0]) - y(banda[1])} fill={bandaColor} opacity="0.09" />}
      {ticks.map((v) => (
        <g key={v}>
          <line x1={pl} x2={W - pr} y1={y(v)} y2={y(v)} stroke="#1A2235" strokeDasharray="2 3" />
          <text x={pl - 6} y={y(v) + 3} textAnchor="end" fontSize="10" fill="#8290A8">{v.toFixed(0)}</text>
        </g>
      ))}
      {dias.map(({ t, i }) => (
        <g key={t}>
          <line x1={x(i)} x2={x(i)} y1={pt} y2={H - pb} stroke="#1A2235" />
          <text x={x(i) + 3} y={H - 6} fontSize="10" fill="#8290A8">{t.slice(8, 10)}/{t.slice(5, 7)}</text>
        </g>
      ))}
      {refIdx !== undefined && refIdx >= 0 && (
        <g>
          <rect x={x(refIdx)} y={pt} width={W - pr - x(refIdx)} height={H - pt - pb} fill="#5EEAD4" opacity="0.05" />
          <line x1={x(refIdx)} x2={x(refIdx)} y1={pt} y2={H - pb} stroke="#5EEAD4" strokeWidth="1.2" />
          <text x={x(refIdx) + 4} y={pt + 9} fontSize="10" fill="#5EEAD4">pronóstico</text>
        </g>
      )}
      {lineas.map((l) => (
        <polyline key={l.etiqueta} fill="none" stroke={l.color} strokeWidth={l.punteada ? 1.3 : 1.9}
          strokeDasharray={l.punteada ? '4 3' : undefined} strokeLinejoin="round"
          points={l.valores.map((v, i) => `${x(i).toFixed(1)},${y(v).toFixed(1)}`).join(' ')} />
      ))}
      <text x={4} y={pt + 2} fontSize="10" fill="#8290A8">{unidad}</text>
    </svg>
  );
}

export function Barras({ datos, umbral }: { datos: { etiqueta: string; valor: number; futuro?: boolean }[]; umbral?: number }) {
  const max = Math.max(7, ...datos.map((d) => d.valor));
  return (
    <div className="flex h-28 items-end gap-1.5" role="img" aria-label={`Unidades de riesgo por día${umbral ? `, umbral ${umbral}` : ''}`}>
      {datos.map((d) => (
        <div key={d.etiqueta} className="flex flex-1 flex-col items-center gap-1">
          <span className="dato text-[12px] text-puna">{d.valor}</span>
          <div className="w-full rounded-t-[2px]" title={`${d.valor} unidades`}
            style={{ height: `${Math.max(3, (d.valor / max) * 78)}px`, background: d.futuro ? '#2F5560' : '#7CC8FF' }} />
          <span className="text-[11px] text-puna">{d.etiqueta}</span>
        </div>
      ))}
    </div>
  );
}

export function Leyenda({ items }: { items: { color: string; etiqueta: string; punteada?: boolean }[] }) {
  return (
    <div className="flex flex-wrap gap-4 text-[13px] text-puna">
      {items.map((i) => (
        <span key={i.etiqueta} className="flex items-center gap-1.5">
          <svg width="20" height="6" aria-hidden="true"><line x1="0" y1="3" x2="20" y2="3" stroke={i.color} strokeWidth="2" strokeDasharray={i.punteada ? '4 3' : undefined} /></svg>
          {i.etiqueta}
        </span>
      ))}
    </div>
  );
}
