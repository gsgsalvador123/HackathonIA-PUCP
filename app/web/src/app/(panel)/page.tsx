'use client';

import dynamic from 'next/dynamic';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { useCallback, useEffect, useMemo, useState } from 'react';
import { api, type Kpis, type Meta, type Nivel, type Parcela } from '@/lib/api';
import { BarraNiveles, Cargando, NivelTag, Nota, Vacio } from '@/components/ui';
import Operacion from '@/components/Operacion';

const Mapa = dynamic(() => import('@/components/Mapa'), { ssr: false, loading: () => <Cargando texto="Cargando el mapa" /> });

const CAPAS = [
  { id: 'riesgo', label: 'Rancha', leyenda: 'Unidades de riesgo en 72 h', grad: 'linear-gradient(90deg,#2ea043,#eab308,#ea580c,#b91c1c)', rango: ['0', '14+'] },
  { id: 'T', label: 'Temperatura', leyenda: '°C a 2 m', grad: 'linear-gradient(90deg,#313695,#4575b4,#faf8dc,#f46d43,#a50026)', rango: ['−6', '24'] },
  { id: 'RH', label: 'Humedad', leyenda: '% a 2 m', grad: 'linear-gradient(90deg,#b4783c,#ebe1be,#78bedc,#0840a0)', rango: ['20', '100'] },
  { id: 'viento', label: 'Viento', leyenda: 'm/s a 10 m', grad: 'linear-gradient(90deg,#f0f9e8,#7bccc4,#2b8cbe,#081d58)', rango: ['0', '8'] },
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
    Promise.all([api.kpis(), api.parcelas(), api.meta()]).then(([k, p, m]) => {
      setKpis(k); setParcelas(p); setMeta(m);
      setHora(Math.max(0, m.horas.findIndex((h) => h.utc === m.referencia)));
    }).catch((e) => setError(e.message));
  }, []);
  useEffect(() => { cargar(); }, [cargar]);

  const irA = useCallback((id: number) => router.push(`/chacras/${id}`), [router]);
  const refIdx = useMemo(() => (meta ? meta.horas.findIndex((h) => h.utc === meta.referencia) : 0), [meta]);
  const cuenta = useMemo(() => {
    const c: Record<Nivel, number> = { APLICAR: 0, VIGILAR: 0, 'NO HACE FALTA': 0 };
    parcelas?.forEach((p) => { if (p.nivel) c[p.nivel] += 1; });
    return c;
  }, [parcelas]);

  if (error) return error === 'No hay corridas todavía'
    ? <Vacio titulo="Todavía no hay una corrida del modelo">Pide a un coordinador que corra el pronóstico de hoy desde Operación, o carga la demo con <code>python scripts/seed.py</code>.</Vacio>
    : <Nota>{error}</Nota>;
  if (!kpis || !parcelas || !meta) return <Cargando />;
  const info = CAPAS.find((c) => c.id === capa)!;
  const fuente = meta.fuente === 'demo' ? 'episodio de lluvias de fin de enero de 2026 (demo)' : meta.fuente === 'actual' ? 'pronóstico GFS de hoy' : meta.nota;

  return (
    <div className="grid gap-5 xl:grid-cols-[380px_1fr]">
      <aside className="space-y-5">
        <section>
          <h1>Hoy en tus chacras</h1>
          <p className="mt-2 text-[17px] leading-relaxed">
            {cuenta.APLICAR > 0
              ? <>En <strong className="text-alto">{cuenta.APLICAR} de {parcelas.length}</strong> chacras conviene aplicar y {cuenta.VIGILAR} hay que vigilarlas.</>
              : cuenta.VIGILAR > 0 ? <>Ninguna chacra necesita aplicar; {cuenta.VIGILAR} hay que vigilarlas.</>
                : <>El clima no favorece la rancha en ninguna chacra.</>}
          </p>
          <div className="mt-3"><BarraNiveles n={cuenta} /></div>
          <p className="mt-2 text-[13px] text-puna">Corrida del {kpis.corrida?.referencia_lima} (hora de Lima), {fuente}.</p>
        </section>
        <dl className="grid grid-cols-2 gap-x-4 gap-y-3 border-y border-puna-linea py-4">
          {[['Productores activos', kpis.productores_activos], ['Alertas enviadas', kpis.alertas_enviadas],
            ['Aplicaciones registradas', kpis.fumigaciones_reportadas], ['Reportes por revisar', kpis.reportes_pendientes]].map(([k, v]) => (
            <div key={k as string}><dt className="text-[13px] text-puna">{k}</dt><dd className="dato text-[26px] font-semibold leading-none">{v}</dd></div>
          ))}
        </dl>
        <section className="hoja">
          <div className="flex items-baseline justify-between border-b border-puna-linea px-4 py-3">
            <h2>Chacras por prioridad</h2>
            <Link href="/chacras" className="text-sm text-glaciar hover:underline">Ver todas</Link>
          </div>
          <ul className="max-h-[420px] divide-y divide-puna-linea overflow-y-auto">
            {parcelas.map((p) => (
              <li key={p.id}>
                <Link href={`/chacras/${p.id}`} className="flex items-center gap-3 px-4 py-2.5 hover:bg-white">
                  <div className="min-w-0 flex-1">
                    <p className="topo truncate text-[16px]">{p.nombre}</p>
                    <p className="truncate text-[13px] text-puna">{p.agricultor}, {p.altitud} m</p>
                  </div>
                  <div className="text-right"><NivelTag nivel={p.nivel} corto /><p className="dato text-[12px] text-puna">{p.acumulado ?? 0} u.</p></div>
                </Link>
              </li>
            ))}
          </ul>
        </section>
      </aside>

      <section className="space-y-3">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div className="inline-flex rounded border border-puna-linea bg-papel p-0.5" role="tablist" aria-label="Capa del mapa">
            {CAPAS.map((c) => (
              <button key={c.id} role="tab" aria-selected={capa === c.id} onClick={() => setCapa(c.id)}
                className={`rounded-[3px] px-3 py-1.5 font-rotulo text-[15px] font-medium ${capa === c.id ? 'bg-tinta text-papel' : 'text-puna hover:text-tinta'}`}>
                {c.label}
              </button>
            ))}
          </div>
          <div className="w-60">
            <div className="h-2 rounded-[2px]" style={{ background: info.grad }} />
            <div className="mt-1 flex justify-between text-[12px] text-puna"><span>{info.rango[0]}</span><span>{info.leyenda}</span><span>{info.rango[1]}</span></div>
          </div>
        </div>
        <Mapa meta={meta} capa={capa} hora={hora} parcelas={parcelas} onSelect={irA} className="h-[calc(100vh-220px)] min-h-[460px]" />
        {capa === 'riesgo' ? (
          <p className="text-[13px] text-puna">Unidades de riesgo de rancha acumuladas en las 72 h siguientes al {meta.referencia_lima}, para una variedad susceptible. Las curvas pardas marcan cada 250 m de altitud.</p>
        ) : (
          <div className="flex items-center gap-4">
            <input type="range" min={0} max={meta.horas.length - 1} value={hora} onChange={(e) => setHora(+e.target.value)}
              className="flex-1 accent-tinta" aria-label="Hora del pronóstico" />
            <span className="dato w-44 text-right text-[15px]">{meta.horas[hora]?.lima}
              <span className="ml-2 text-puna">{hora < refIdx ? 'pasado' : hora === refIdx ? 'ahora' : `+${hora - refIdx} h`}</span></span>
          </div>
        )}
        <Operacion alTerminar={cargar} />
      </section>
    </div>
  );
}
