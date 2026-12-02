'use client';

import dynamic from 'next/dynamic';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { useCallback, useEffect, useMemo, useState } from 'react';
import { api, type Kpis, type Meta, type Parcela } from '@/lib/api';
import { Aviso, Cargando, Kpi, NivelBadge } from '@/components/ui';
import Operacion from '@/components/Operacion';

const Mapa = dynamic(() => import('@/components/Mapa'), { ssr: false, loading: () => <Cargando texto="Cargando mapa…" /> });

const CAPAS = [
  { id: 'riesgo', label: 'Riesgo de rancha', leyenda: 'Unidades de riesgo en las próximas 72 h', grad: 'linear-gradient(90deg,#2ea043,#eab308,#ea580c,#b91c1c)', rango: '0 – 14+' },
  { id: 'T', label: 'Temperatura', leyenda: '°C a 2 m', grad: 'linear-gradient(90deg,#313695,#4575b4,#faf8dc,#f46d43,#a50026)', rango: '−6 – 24 °C' },
  { id: 'RH', label: 'Humedad', leyenda: '% a 2 m', grad: 'linear-gradient(90deg,#b4783c,#ebe1be,#78bedc,#0840a0)', rango: '20 – 100 %' },
  { id: 'viento', label: 'Viento', leyenda: 'm/s a 10 m', grad: 'linear-gradient(90deg,#f0f9e8,#7bccc4,#2b8cbe,#081d58)', rango: '0 – 8 m/s' },
];

export default function Panel() {
  const router = useRouter();
  const [kpis, setKpis] = useState<Kpis | null>(null);
  const [parcelas, setParcelas] = useState<Parcela[] | null>(null);
  const [meta, setMeta] = useState<Meta | null>(null);
  const [capa, setCapa] = useState('riesgo');
  const [hora, setHora] = useState(0);
  const [error, setError] = useState('');

  const cargar = useCallback(() => {
    Promise.all([api.kpis(), api.parcelas(), api.meta()])
      .then(([k, p, m]) => {
        setKpis(k); setParcelas(p); setMeta(m);
        setHora(Math.max(0, m.horas.findIndex((h) => h.utc === m.referencia)));
      })
      .catch((e) => setError(e.message));
  }, []);
  useEffect(() => { cargar(); }, [cargar]);

  const irA = useCallback((id: number) => router.push(`/parcelas/${id}`), [router]);
  const capaInfo = CAPAS.find((c) => c.id === capa)!;
  const refIdx = useMemo(() => meta ? meta.horas.findIndex((h) => h.utc === meta.referencia) : 0, [meta]);

  if (error) return <Aviso>{error === 'No hay corridas todavía' ? 'Aún no hay corridas del modelo. Corre la semilla de la demo (make demo).' : error}</Aviso>;
  if (!kpis || !parcelas || !meta) return <Cargando />;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="etiqueta">Panel institucional</p>
          <h1 className="mt-1 text-2xl font-semibold tracking-tight">Riesgo de rancha en tus chacras</h1>
          <p className="mt-1 text-sm text-stone-500">
            Corrida del {kpis.corrida?.referencia_lima} (hora de Lima) · {meta.fuente === 'demo' ? 'episodio de demostración (lluvias, fin de enero 2026)' : meta.fuente === 'actual' ? 'pronóstico GFS de hoy' : meta.nota}
          </p>
        </div>
        <span className="chip bg-cielo-50 text-cielo-700 ring-cielo-100">Modelo de IA · 3 km sobre GFS 27 km</span>
      </div>

      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <Kpi titulo="Productores activos" valor={kpis.productores_activos} sub={`${kpis.parcelas} chacras registradas`} />
        <Kpi titulo="En riesgo alto" valor={`${kpis.pct_riesgo_alto}%`} sub={`${kpis.riesgo_alto} chacras · ${kpis.vigilar} en vigilancia`} acento="#c2410c" />
        <Kpi titulo="Alertas enviadas" valor={kpis.alertas_enviadas} sub={`${kpis.fumigaciones_reportadas} fumigaciones reportadas`} />
        <Kpi titulo="Aplicaciones evitadas (estim.)" valor={kpis.fumigaciones_evitadas_estimadas} sub="vs. calendario fijo semanal" acento="#23532e" />
      </div>

      <div className="grid gap-6 xl:grid-cols-[1fr_380px]">
        <section className="tarjeta p-4">
          <div className="mb-3 flex flex-wrap items-center gap-2">
            {CAPAS.map((c) => (
              <button key={c.id} onClick={() => setCapa(c.id)}
                className={`rounded-full px-3 py-1.5 text-sm transition ${capa === c.id ? 'bg-chacra-700 text-white' : 'bg-stone-100 text-stone-600 hover:bg-stone-200'}`}>
                {c.label}
              </button>
            ))}
          </div>
          <Mapa meta={meta} capa={capa} hora={hora} parcelas={parcelas} onSelect={irA} />
          <div className="mt-3 flex flex-wrap items-center gap-4">
            <div className="min-w-[220px] flex-1">
              {capa === 'riesgo' ? (
                <p className="text-sm text-stone-600">Riesgo acumulado en las próximas 72 h desde el {meta.referencia_lima}</p>
              ) : (
                <>
                  <div className="flex justify-between text-xs text-stone-500">
                    <span>{meta.horas[hora]?.lima} (Lima)</span>
                    <span>{hora < refIdx ? 'pasado' : hora === refIdx ? 'ahora' : `+${hora - refIdx} h`}</span>
                  </div>
                  <input type="range" min={0} max={meta.horas.length - 1} value={hora} onChange={(e) => setHora(+e.target.value)}
                    className="mt-1 w-full accent-chacra-700" aria-label="Hora del pronóstico" />
                </>
              )}
            </div>
            <div className="w-56">
              <div className="h-2 rounded-full" style={{ background: capaInfo.grad }} />
              <div className="mt-1 flex justify-between text-[11px] text-stone-500"><span>{capaInfo.leyenda}</span><span>{capaInfo.rango}</span></div>
            </div>
          </div>
        </section>

        <section className="tarjeta flex max-h-[640px] flex-col">
          <div className="border-b border-stone-100 p-4">
            <h2 className="font-semibold">Chacras por prioridad</h2>
            <p className="text-xs text-stone-500">Ordenadas por nivel y unidades de riesgo acumuladas</p>
          </div>
          <ul className="divide-y divide-stone-100 overflow-y-auto">
            {parcelas.map((p) => (
              <li key={p.id}>
                <Link href={`/parcelas/${p.id}`} className="flex items-center gap-3 px-4 py-3 transition hover:bg-stone-50">
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-sm font-medium">{p.nombre}</p>
                    <p className="truncate text-xs text-stone-500">{p.agricultor} · {p.altitud} m · {p.variedad}</p>
                  </div>
                  <div className="text-right">
                    <NivelBadge nivel={p.nivel} peq />
                    <p className="mt-1 text-[11px] tabular-nums text-stone-400">{p.acumulado ?? 0} unidades</p>
                  </div>
                </Link>
              </li>
            ))}
          </ul>
        </section>
      </div>
      <Operacion alTerminar={cargar} />
      <Aviso>
        Índice de riesgo agronómico calculado con el modelo de downscaling (RH, T y viento a 3 km). No es un aviso meteorológico:
        consulta los avisos oficiales del Senamhi. RanchaAlerta indica el momento de aplicar, nunca productos ni dosis.
      </Aviso>
    </div>
  );
}
