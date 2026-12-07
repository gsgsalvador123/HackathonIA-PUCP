'use client';

import dynamic from 'next/dynamic';
import Link from 'next/link';
import { useCallback, useEffect, useState } from 'react';
import { api, type Heladas, type Meta, type Parcela } from '@/lib/api';
import { Cargando, Hero, Nota } from '@/components/ui';

const Mapa = dynamic(() => import('@/components/Mapa'), { ssr: false, loading: () => <Cargando texto="Cargando el mapa" /> });

const color = (t: number | null | undefined) => t == null ? '#8696A0' : t <= 0 ? '#1565C0' : t <= 2 ? '#A9C7E8' : '#8696A0';

export default function PaginaHeladas() {
  const [h, setH] = useState<Heladas | null>(null);
  const [meta, setMeta] = useState<Meta | null>(null);
  const [noche, setNoche] = useState(0);
  const [fuente, setFuente] = useState<'modelo' | 'base'>('modelo');
  useEffect(() => { Promise.all([api.heladas(), api.meta()]).then(([a, b]) => { setH(a); setMeta(b); }); }, []);
  const colorDe = useCallback((p: Parcela) => {
    const c = h?.chacras.find((x) => x.id === p.id);
    return color(c?.noches[noche]?.tmin);
  }, [h, noche]);

  if (!h || !meta) return <Cargando />;
  if (!h.noches.length) return <Nota>Esta corrida no tiene noches de pronóstico.</Nota>;
  const n = h.noches[noche];
  const enAlerta = h.chacras.filter((c) => c.noches[noche]?.nivel === 'ALERTA').length;
  const enVigilancia = h.chacras.filter((c) => c.noches[noche]?.nivel === 'VIGILANCIA').length;

  const fria = [...h.chacras].sort((a, b) => (a.noches[noche]?.tmin ?? 99) - (b.noches[noche]?.tmin ?? 99))[0];
  return (
    <div className="space-y-5">
    <Hero cifra={enAlerta + enVigilancia} titulo={enAlerta + enVigilancia === 1 ? 'chacra con posible helada esta noche' : 'chacras con posible helada esta noche'}
      texto={`La más fría: ${fria?.nombre ?? '—'} (${fria?.noches[noche]?.tmin?.toFixed(1) ?? '—'} °C). El bot avisa solo a las 4:30 p. m. con la plantilla ALERTA_HELADA.`}>
      <Link href="/simulador" className="boton-lima">Ver mensaje</Link>
    </Hero>
    <div className="grid gap-5 xl:grid-cols-[1fr_420px]">
      <section className="space-y-3">
        <div className="flex flex-wrap items-end gap-3">
          <div className="mr-auto">
            <h1>Heladas</h1>
            <p className="text-puna">Temperatura mínima de cada noche, de 18:00 a 08:00, a 3 km.</p>
          </div>
          <div className="flex gap-2 overflow-x-auto">
            {h.noches.map((x) => (
              <button key={x.indice} onClick={() => setNoche(x.indice)} aria-pressed={noche === x.indice} className="filtro shrink-0">
                {x.etiqueta.replace('Noche del ', '')}
              </button>
            ))}
          </div>
          <label className="flex items-center gap-2 text-[14px] text-puna">
            <input type="checkbox" className="accent-curva" checked={fuente === 'base'} onChange={(e) => setFuente(e.target.checked ? 'base' : 'modelo')} />
            Ver sin modelo (27 km)
          </label>
        </div>
        <Mapa meta={meta} capa={`helada:${noche}`} fuente={fuente} parcelas={h.chacras} colorDe={colorDe} className="h-[calc(100vh-230px)] min-h-[460px]"
          onSelect={(id) => { window.location.href = `/chacras/${id}`; }} />
        <div className="flex flex-wrap items-center gap-6">
          <div className="w-72">
            <div className="h-2 rounded-[2px]" style={{ background: 'linear-gradient(90deg,#3f007d 0%,#3150be 30%,#4c8cdc 33%,#96cdeb 42%,#eeecdc 55%,#ebaa6e 80%,#be5a32 100%)' }} />
            <div className="mt-1 flex justify-between text-[12px] text-puna"><span>−8 °C</span><span>0 °C</span><span>16 °C</span></div>
          </div>
          <p className="text-[13px] text-puna">Cuadros: chacras. Morado, helada (0 °C o menos). Azul, vigilancia (hasta 2 °C).</p>
        </div>
      </section>

      <aside className="space-y-4">
        <section className="hoja p-4">
          <h2>{n.etiqueta}</h2>
          <p className="mt-2 text-[17px] leading-relaxed">
            {enAlerta ? <><strong className="text-helada">{enAlerta} chacras</strong> con helada</> : 'Ninguna chacra con helada'}
            {enVigilancia ? <>, {enVigilancia} en vigilancia.</> : '.'}
          </p>
          <dl className="mt-3 grid grid-cols-3 gap-3 border-t border-puna-linea pt-3">
            <div><dt className="text-[12px] text-puna">Zona con helada</dt><dd className="dato text-xl font-semibold">{n.area_helada_pct}%</dd></div>
            <div><dt className="text-[12px] text-puna">Hiela desde</dt><dd className="dato text-xl font-semibold">{n.altitud_helada_m ? `${n.altitud_helada_m} m` : '—'}</dd></div>
            <div><dt className="text-[12px] text-puna">Mínima</dt><dd className="dato text-xl font-semibold">{n.tmin_dominio} °C</dd></div>
          </dl>
        </section>
        <section className="hoja">
          <h2 className="border-b border-puna-linea px-4 py-3 text-[16px]">Chacras, de la más fría a la menos fría</h2>
          <table className="tabla">
            <thead><tr><th>Chacra</th><th className="text-right">Mínima</th><th className="text-right">Sin modelo</th><th>Hora</th></tr></thead>
            <tbody>
              {[...h.chacras].sort((a, b) => (a.noches[noche]?.tmin ?? 99) - (b.noches[noche]?.tmin ?? 99)).map((c) => {
                const x = c.noches[noche];
                return (
                  <tr key={c.id}>
                    <td><Link href={`/chacras/${c.id}`} className="topo hover:underline">{c.nombre}</Link><p className="dato text-[12px] text-puna">{c.altitud} m</p></td>
                    <td className="dato text-right font-semibold" style={{ color: color(x?.tmin) }}>{x?.tmin} °C</td>
                    <td className="dato text-right text-puna">{x?.tmin_sin_modelo} °C</td>
                    <td className="dato text-puna">{x?.hora}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </section>
        <Nota>En la temporada seca (mayo a setiembre) las heladas son el riesgo principal. El aviso de helada sale a las 4:30 p. m., antes de que caiga la temperatura; entre las 9 p. m. y las 6 a. m. el bot no escribe.</Nota>
      </aside>
    </div>
    </div>
  );
}
