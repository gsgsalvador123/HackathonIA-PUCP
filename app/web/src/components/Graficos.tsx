// Gráficos SVG livianos (sin dependencias) para series horarias y barras diarias.

interface Linea { valores: number[]; color: string; etiqueta: string; punteada?: boolean }

export function Serie({ tiempos, lineas, unidad, alto = 160, refIdx, banda }: {
  tiempos: string[]; lineas: Linea[]; unidad: string; alto?: number; refIdx?: number; banda?: [number, number];
}) {
  const W = 760, H = alto, pl = 40, pr = 10, pt = 10, pb = 22;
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
      {banda && <rect x={pl} width={W - pl - pr} y={y(banda[1])} height={y(banda[0]) - y(banda[1])} fill="#2f855a" opacity="0.07" />}
      {ticks.map((v) => (
        <g key={v}>
          <line x1={pl} x2={W - pr} y1={y(v)} y2={y(v)} stroke="#e7e5e4" />
          <text x={pl - 6} y={y(v) + 3} textAnchor="end" fontSize="10" fill="#78716c">{v.toFixed(0)}</text>
        </g>
      ))}
      {dias.map(({ t, i }) => (
        <g key={t}>
          <line x1={x(i)} x2={x(i)} y1={pt} y2={H - pb} stroke="#f0efed" />
          <text x={x(i) + 3} y={H - 6} fontSize="10" fill="#a8a29e">{t.slice(8, 10)}/{t.slice(5, 7)}</text>
        </g>
      ))}
      {refIdx !== undefined && refIdx >= 0 && (
        <g>
          <rect x={x(refIdx)} y={pt} width={W - pr - x(refIdx)} height={H - pt - pb} fill="#348ddb" opacity="0.05" />
          <line x1={x(refIdx)} x2={x(refIdx)} y1={pt} y2={H - pb} stroke="#2470bb" strokeDasharray="3 3" />
          <text x={x(refIdx) + 4} y={pt + 10} fontSize="10" fill="#2470bb">ahora → pronóstico</text>
        </g>
      )}
      {lineas.map((l) => (
        <polyline key={l.etiqueta} fill="none" stroke={l.color} strokeWidth={l.punteada ? 1.4 : 2}
          strokeDasharray={l.punteada ? '4 3' : undefined} strokeLinejoin="round"
          points={l.valores.map((v, i) => `${x(i).toFixed(1)},${y(v).toFixed(1)}`).join(' ')} />
      ))}
      <text x={4} y={pt + 4} fontSize="10" fill="#a8a29e">{unidad}</text>
    </svg>
  );
}

export function Barras({ datos, umbral }: { datos: { etiqueta: string; valor: number; futuro?: boolean }[]; umbral?: number }) {
  const max = Math.max(7, ...datos.map((d) => d.valor));
  return (
    <div className="flex h-28 items-end gap-1.5">
      {datos.map((d) => (
        <div key={d.etiqueta} className="flex flex-1 flex-col items-center gap-1">
          <span className="text-[10px] tabular-nums text-stone-500">{d.valor}</span>
          <div className={`w-full rounded-t-md ${d.futuro ? 'bg-cielo-400/60' : 'bg-chacra-500'}`}
            style={{ height: `${Math.max(3, (d.valor / max) * 80)}px` }} title={`${d.valor} unidades`} />
          <span className="text-[10px] text-stone-500">{d.etiqueta}</span>
        </div>
      ))}
      {umbral !== undefined && <span className="sr-only">Umbral {umbral}</span>}
    </div>
  );
}

export function Leyenda({ items }: { items: { color: string; etiqueta: string; punteada?: boolean }[] }) {
  return (
    <div className="flex flex-wrap gap-4 text-xs text-stone-600">
      {items.map((i) => (
        <span key={i.etiqueta} className="flex items-center gap-1.5">
          <span className="inline-block h-0.5 w-5" style={{ background: i.color, borderTop: i.punteada ? `2px dashed ${i.color}` : undefined, height: i.punteada ? 0 : 2 }} />
          {i.etiqueta}
        </span>
      ))}
    </div>
  );
}
