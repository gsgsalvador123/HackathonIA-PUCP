'use client';

import Link from 'next/link';
import { useEffect, useMemo, useState } from 'react';
import { api } from '@/lib/api';
import { Barras, Leyenda, Serie } from '@/components/Graficos';
import { Aviso, Cargando, NivelBadge } from '@/components/ui';

type Detalle = Awaited<ReturnType<typeof api.parcela>>;
const DIAS = ['dom', 'lun', 'mar', 'mié', 'jue', 'vie', 'sáb'];

export default function FichaParcela({ params }: { params: { id: string } }) {
  const [d, setD] = useState<Detalle | null>(null);
  const [error, setError] = useState('');
  const [verBase, setVerBase] = useState(false);

  useEffect(() => { api.parcela(Number(params.id)).then(setD).catch((e) => setError(e.message)); }, [params.id]);

  const refIdx = useMemo(() => d ? d.serie.findIndex((p) => p.t >= d.referencia) : -1, [d]);
  if (error) return <Aviso>{error}</Aviso>;
  if (!d) return <Cargando />;

  const { parcela: p, resultado: r, resultado_base: rb } = d;
  const t = d.serie.map((s) => s.t);
  const lluvia = d.serie.map((s) => s.lluvia ?? 0);
  const hayLluvia = lluvia.some((v) => v > 0);

  return (
    <div className="space-y-6">
      <div>
        <Link href="/" className="text-sm text-chacra-700 hover:underline">← Volver al panel</Link>
        <div className="mt-2 flex flex-wrap items-start justify-between gap-4">
          <div>
            <h1 className="text-2xl font-semibold tracking-tight">{p.nombre}</h1>
            <p className="mt-1 text-sm text-stone-500">
              {p.agricultor} · {p.caserio}, {p.distrito} · {p.altitud} m · variedad {p.variedad} (clase {p.clase}) · {p.idioma === 'qu' ? 'Runasimi' : 'Castellano'}
            </p>
          </div>
          <NivelBadge nivel={r.rancha.nivel} />
        </div>
      </div>

      <div className="grid gap-4 lg:grid-cols-3">
        <section className="tarjeta p-5 lg:col-span-2">
          <p className="etiqueta">¿Por qué?</p>
          <p className="mt-2 text-[15px] leading-relaxed">{r.porque}</p>
          <div className="mt-5">
            <div className="mb-2 flex items-baseline justify-between">
              <p className="text-sm font-medium">Unidades de riesgo por día (mediodía a mediodía)</p>
              <p className="text-xs text-stone-500">acumulado {r.rancha.acumulado} / umbral {r.rancha.umbral} · proyectado 3 días: {r.rancha.proyectado_3d}</p>
            </div>
            <Barras datos={r.dias.map((x) => {
              const f = new Date(x.fecha + 'T12:00:00');
              return { etiqueta: `${DIAS[f.getDay()]} ${x.fecha.slice(8, 10)}`, valor: x.bu, futuro: x.fecha >= d.referencia.slice(0, 10) };
            })} />
            <div className="mt-2 flex gap-4 text-xs text-stone-500">
              <span className="flex items-center gap-1.5"><span className="h-2.5 w-2.5 rounded-sm bg-chacra-500" />observado (modelo sobre GFS pasado)</span>
              <span className="flex items-center gap-1.5"><span className="h-2.5 w-2.5 rounded-sm bg-cielo-400/60" />pronóstico</span>
            </div>
          </div>
        </section>
        <section className="space-y-4">
          <div className="tarjeta p-5">
            <p className="etiqueta">Mejor momento para aplicar (72 h)</p>
            {r.ventana.length ? (
              <ul className="mt-3 space-y-2">
                {r.ventana.map((v) => (
                  <li key={v.inicio} className="rounded-xl bg-chacra-50 px-3 py-2 ring-1 ring-chacra-100">
                    <p className="text-sm font-medium capitalize text-chacra-900">{v.texto}</p>
                    <p className="text-xs text-chacra-700">viento {v.viento_kmh} km/h · {v.t_media} °C · sin lluvia</p>
                  </li>
                ))}
              </ul>
            ) : <p className="mt-3 text-sm text-stone-600">No hay un bloque apto en las próximas 72 h (viento fuera de 6–10 km/h, lluvia o humedad).</p>}
            <p className="mt-3 text-[11px] text-stone-500">Siga la etiqueta del producto y a su técnico.</p>
          </div>
          <div className="tarjeta p-5">
            <p className="etiqueta">Heladas</p>
            <p className="mt-2 text-sm">{r.helada?.nivel === 'SIN RIESGO' || !r.helada
              ? `Sin riesgo de helada (mínima ${r.helada?.t_min ?? '—'} °C).`
              : `${r.helada.nivel}: ${r.helada.texto}`}</p>
          </div>
          <div className="tarjeta p-5">
            <p className="etiqueta">Sin el modelo (GFS 27 km)</p>
            <div className="mt-2 flex items-center justify-between">
              <NivelBadge nivel={rb.rancha.nivel} peq />
              <span className="text-xs text-stone-500">{rb.rancha.acumulado} unidades</span>
            </div>
            <p className="mt-2 text-xs text-stone-500">El pronóstico global ve un solo valor para toda la celda de 27 km; el modelo ajusta por altitud y relieve.</p>
          </div>
        </section>
      </div>

      <section className="tarjeta space-y-6 p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 className="font-semibold">Clima horario de la chacra</h2>
          <label className="flex items-center gap-2 text-sm text-stone-600">
            <input type="checkbox" checked={verBase} onChange={(e) => setVerBase(e.target.checked)} className="accent-chacra-700" />
            Comparar con GFS 27 km sin modelo
          </label>
        </div>
        <div>
          <Leyenda items={[{ color: '#2470bb', etiqueta: 'Humedad relativa (modelo 3 km)' }, ...(verBase ? [{ color: '#a8a29e', etiqueta: 'GFS sin modelo', punteada: true }] : [])]} />
          <Serie tiempos={t} unidad="%" refIdx={refIdx} banda={[85, 100]}
            lineas={[{ valores: d.serie.map((s) => s.rh), color: '#2470bb', etiqueta: 'RH' },
              ...(verBase ? [{ valores: d.serie_base.map((s) => s.rh), color: '#a8a29e', etiqueta: 'RH base', punteada: true }] : [])]} />
        </div>
        <div>
          <Leyenda items={[{ color: '#c2410c', etiqueta: 'Temperatura (°C)' }, ...(verBase ? [{ color: '#a8a29e', etiqueta: 'GFS sin modelo', punteada: true }] : [])]} />
          <Serie tiempos={t} unidad="°C" refIdx={refIdx}
            lineas={[{ valores: d.serie.map((s) => s.t_c), color: '#c2410c', etiqueta: 'T' },
              ...(verBase ? [{ valores: d.serie_base.map((s) => s.t_c), color: '#a8a29e', etiqueta: 'T base', punteada: true }] : [])]} />
        </div>
        <div>
          <Leyenda items={[{ color: '#23532e', etiqueta: 'Viento (km/h) · franja verde = apto para aplicar (6–10 km/h)' }]} />
          <Serie tiempos={t} unidad="km/h" refIdx={refIdx} banda={[6, 10]}
            lineas={[{ valores: d.serie.map((s) => s.viento), color: '#23532e', etiqueta: 'Viento' }]} alto={130} />
        </div>
        {hayLluvia && (
          <div>
            <Leyenda items={[{ color: '#348ddb', etiqueta: 'Lluvia (mm/h) · Open-Meteo, complemento: el modelo no predice lluvia' }]} />
            <Serie tiempos={t} unidad="mm" refIdx={refIdx} lineas={[{ valores: lluvia, color: '#348ddb', etiqueta: 'Lluvia' }]} alto={110} />
          </div>
        )}
      </section>
    </div>
  );
}
