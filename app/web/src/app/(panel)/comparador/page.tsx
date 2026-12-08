'use client';

import dynamic from 'next/dynamic';
import { useEffect, useState } from 'react';
import { api, NIVEL_UI, type Meta, type Parcela, type Resultado } from '@/lib/api';
import { Cargando, NivelTag, Nota } from '@/components/ui';

const Mapa = dynamic(() => import('@/components/Mapa'), { ssr: false, loading: () => <Cargando texto="Cargando el mapa" /> });
const CAPAS: [string, string][] = [['T', 'Temperatura'], ['RH', 'Humedad'], ['viento', 'Viento'], ['riesgo', 'Rancha']];

export default function Comparador() {
  const [meta, setMeta] = useState<Meta | null>(null);
  const [pares, setPares] = useState<{ parcela: Parcela; modelo: Resultado; base: Resultado }[] | null>(null);
  const [parcelas, setParcelas] = useState<Parcela[]>([]);
  const [capa, setCapa] = useState('T');
  const [hora, setHora] = useState(0);

  useEffect(() => {
    Promise.all([api.meta(), api.comparador(), api.parcelas()]).then(([m, c, p]) => {
      setMeta(m); setPares(c.pares); setParcelas(p);
      const ref = m.horas.findIndex((h) => h.utc === m.referencia);
      const k = m.horas.findIndex((h, i) => i > ref && h.utc.endsWith('11'));   // 06:00 en Lima: contraste por altitud
      setHora(k > 0 ? k : Math.max(0, ref));
    });
  }, []);
  if (!meta || !pares) return <Cargando />;

  return (
    <div className="space-y-5">
      <div className="max-w-3xl">
        <h1>Pronóstico global contra nuestro modelo</h1>
        <p className="mt-1 text-[16px] leading-relaxed text-tinta-suave">
          El pronóstico global da un solo valor por celda de 27 km, el mismo para el valle, la puna y el nevado.
          Nuestro modelo, entrenado con simulaciones WRF de la PUCP, lo baja a celdas de 3 km siguiendo el relieve.
        </p>
      </div>
      <div className="flex flex-wrap items-center gap-3">
        <div className="inline-flex rounded border border-puna-linea bg-papel p-0.5">
          {CAPAS.map(([id, l]) => (
            <button key={id} onClick={() => setCapa(id)} aria-pressed={capa === id}
              className={`rounded-[3px] px-3 py-1.5 font-rotulo text-[15px] ${capa === id ? 'bg-curva text-nieve font-semibold' : 'text-puna hover:text-tinta'}`}>{l}</button>
          ))}
        </div>
        {capa !== 'riesgo' && (
          <label className="flex flex-1 items-center gap-3">
            <input type="range" min={0} max={meta.horas.length - 1} value={hora} onChange={(e) => setHora(+e.target.value)} className="w-full max-w-md accent-curva" aria-label="Hora" />
            <span className="dato">{meta.horas[hora]?.lima}</span>
          </label>
        )}
      </div>
      <div className="grid gap-4 lg:grid-cols-2">
        <figure>
          <Mapa meta={meta} capa={capa} hora={hora} fuente="base" parcelas={parcelas} nivelDe={(p) => p.nivel_base} className="h-[460px]" />
          <figcaption className="mt-2 font-rotulo text-[16px] text-puna">Pronóstico global (GFS), 27 km</figcaption>
        </figure>
        <figure>
          <Mapa meta={meta} capa={capa} hora={hora} fuente="modelo" parcelas={parcelas} className="h-[460px]" />
          <figcaption className="mt-2 font-rotulo text-[16px] font-semibold">RanchaAlerta, 3 km</figcaption>
        </figure>
      </div>
      {pares.length === 2 && (
        <section>
          <h2>Dos chacras cercanas, dos recomendaciones</h2>
          <div className="mt-3 grid gap-4 md:grid-cols-2">
            {pares.map(({ parcela: p, modelo, base }) => (
              <article key={p.id} className="hoja p-4">
                <p className="topo text-[20px]">{p.nombre}</p>
                <p className="dato text-[13px] text-puna">{p.altitud} m, {p.variedad}</p>
                <dl className="mt-3 grid grid-cols-2 gap-3 border-t border-puna-linea pt-3">
                  <div><dt className="text-[13px] text-puna">Sin modelo</dt><dd><NivelTag nivel={base.rancha.nivel} corto /></dd>
                    <dd className="dato text-[12px] text-puna">{base.rancha.acumulado} unidades</dd></div>
                  <div><dt className="text-[13px] text-puna">Con el modelo</dt><dd><NivelTag nivel={modelo.rancha.nivel} corto /></dd>
                    <dd className="dato text-[12px] text-puna">{modelo.rancha.acumulado} unidades</dd></div>
                </dl>
                <p className={`mt-3 text-[14px] leading-relaxed ${NIVEL_UI[modelo.rancha.nivel].color === 'text-bajo' ? 'text-tinta-suave' : ''}`}>{modelo.porque}</p>
              </article>
            ))}
          </div>
        </section>
      )}
      <Nota>Ambos lados usan las mismas reglas de riesgo; lo único que cambia es si el clima pasa o no por el modelo.</Nota>
    </div>
  );
}
