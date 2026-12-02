'use client';

import dynamic from 'next/dynamic';
import { useEffect, useState } from 'react';
import { api, type Meta, type Parcela, type Resultado } from '@/lib/api';
import { Aviso, Cargando, NivelBadge } from '@/components/ui';

const Mapa = dynamic(() => import('@/components/Mapa'), { ssr: false, loading: () => <Cargando texto="Cargando mapa…" /> });

export default function Comparador() {
  const [meta, setMeta] = useState<Meta | null>(null);
  const [pares, setPares] = useState<{ parcela: Parcela; modelo: Resultado; base: Resultado }[] | null>(null);
  const [parcelas, setParcelas] = useState<Parcela[]>([]);
  const [capa, setCapa] = useState('T');
  const [hora, setHora] = useState(0);

  useEffect(() => {
    Promise.all([api.meta(), api.comparador(), api.parcelas()]).then(([m, c, p]) => {
      setMeta(m); setPares(c.pares); setParcelas(p);
      // mañana temprano (hora de Lima ~06:00) del primer día de pronóstico: se ve bien el contraste por altitud
      const ref = m.horas.findIndex((h) => h.utc === m.referencia);
      const k = m.horas.findIndex((h, i) => i > ref && h.utc.endsWith('11'));
      setHora(k > 0 ? k : Math.max(0, ref));
    });
  }, []);

  if (!meta || !pares) return <Cargando />;
  const nivelBase = (p: Parcela) => p.nivel_base;

  return (
    <div className="space-y-6">
      <div>
        <p className="etiqueta">Comparador</p>
        <h1 className="mt-1 text-2xl font-semibold tracking-tight">GFS 27 km sin modelo vs. nuestro modelo a 3 km</h1>
        <p className="mt-1 max-w-3xl text-sm text-stone-500">
          El pronóstico global da un solo valor por celda de ~27 km: el mismo para el valle, la puna y el nevado.
          Nuestro modelo de IA, entrenado con simulaciones WRF de la PUCP, reconstruye el detalle a 3 km y cambia la recomendación.
        </p>
      </div>
      <div className="flex flex-wrap items-center gap-3">
        {[['T', 'Temperatura'], ['RH', 'Humedad'], ['viento', 'Viento'], ['riesgo', 'Riesgo de rancha']].map(([id, l]) => (
          <button key={id} onClick={() => setCapa(id)}
            className={`rounded-full px-3 py-1.5 text-sm ${capa === id ? 'bg-chacra-700 text-white' : 'bg-white text-stone-600 ring-1 ring-stone-200'}`}>{l}</button>
        ))}
        {capa !== 'riesgo' && (
          <label className="flex flex-1 items-center gap-3 text-sm text-stone-600">
            <input type="range" min={0} max={meta.horas.length - 1} value={hora} onChange={(e) => setHora(+e.target.value)} className="w-full max-w-md accent-chacra-700" />
            {meta.horas[hora]?.lima}
          </label>
        )}
      </div>
      <div className="grid gap-4 lg:grid-cols-2">
        <section className="tarjeta p-3">
          <p className="px-1 pb-2 text-sm font-medium text-stone-600">GFS 27 km (interpolado, sin modelo)</p>
          <Mapa meta={meta} capa={capa} hora={hora} fuente="base" parcelas={parcelas} nivelDe={nivelBase} className="h-[440px]" />
        </section>
        <section className="tarjeta p-3 ring-2 ring-chacra-600/40">
          <p className="px-1 pb-2 text-sm font-medium text-chacra-800">RanchaAlerta · modelo de IA a 3 km</p>
          <Mapa meta={meta} capa={capa} hora={hora} fuente="modelo" parcelas={parcelas} className="h-[440px]" />
        </section>
      </div>
      {pares.length === 2 && (
        <section className="tarjeta p-5">
          <h2 className="font-semibold">Dos chacras cercanas, dos recomendaciones distintas</h2>
          <div className="mt-4 grid gap-4 md:grid-cols-2">
            {pares.map(({ parcela: p, modelo, base }) => (
              <div key={p.id} className="rounded-2xl bg-stone-50 p-4 ring-1 ring-stone-200">
                <p className="font-medium">{p.nombre}</p>
                <p className="text-xs text-stone-500">{p.altitud} m · variedad {p.variedad}</p>
                <div className="mt-3 grid grid-cols-2 gap-3 text-sm">
                  <div>
                    <p className="etiqueta">Sin modelo</p>
                    <div className="mt-1"><NivelBadge nivel={base.rancha.nivel} peq /></div>
                    <p className="mt-1 text-xs text-stone-500">{base.rancha.acumulado} unidades</p>
                  </div>
                  <div>
                    <p className="etiqueta text-chacra-700">Con el modelo</p>
                    <div className="mt-1"><NivelBadge nivel={modelo.rancha.nivel} peq /></div>
                    <p className="mt-1 text-xs text-stone-500">{modelo.rancha.acumulado} unidades</p>
                  </div>
                </div>
                <p className="mt-3 text-xs leading-relaxed text-stone-600">{modelo.porque}</p>
              </div>
            ))}
          </div>
        </section>
      )}
      <Aviso>La base "sin modelo" es el mismo pronóstico GFS interpolado a 3 km, sin corrección por relieve. Ambas usan las mismas reglas de riesgo.</Aviso>
    </div>
  );
}
