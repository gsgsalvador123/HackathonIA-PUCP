'use client';

import Link from 'next/link';
import { useCallback, useEffect, useMemo, useState } from 'react';
import { api, ApiError, NIVEL_UI, VARIEDADES } from '@/lib/api';
import { Barras, Leyenda, Serie } from '@/components/Graficos';
import { Cargando, Error as Err, NivelTag, Nota } from '@/components/ui';

type Detalle = Awaited<ReturnType<typeof api.parcela>>;
const DIAS = ['dom', 'lun', 'mar', 'mié', 'jue', 'vie', 'sáb'];

export default function Ficha({ params }: { params: { id: string } }) {
  const id = Number(params.id);
  const [d, setD] = useState<Detalle | null>(null);
  const [apl, setApl] = useState<{ fecha: string; fuente: string }[]>([]);
  const [error, setError] = useState('');
  const [base, setBase] = useState(false);
  const cargar = useCallback(() => {
    api.parcela(id).then(setD).catch((e) => setError(e.message));
    api.aplicaciones(id).then(setApl).catch(() => null);
  }, [id]);
  useEffect(() => { cargar(); }, [cargar]);
  const refIdx = useMemo(() => (d ? d.serie.findIndex((p) => p.t >= d.referencia) : -1), [d]);

  if (error) return <Nota>{error}</Nota>;
  if (!d) return <Cargando />;
  const { parcela: p, resultado: r, resultado_base: rb } = d;
  const t = d.serie.map((s) => s.t);
  const lluvia = d.serie.map((s) => s.lluvia ?? 0);

  return (
    <div className="space-y-5">
      <div>
        <Link href="/chacras" className="text-sm text-glaciar hover:underline">Chacras</Link>
        <div className="mt-1 flex flex-wrap items-end gap-x-6 gap-y-2">
          <h1 className="topo !font-topo !text-[32px] !font-normal">{p.nombre}</h1>
          <NivelTag nivel={r.rancha.nivel} />
        </div>
        <p className="mt-1 text-puna">{p.agricultor}. {p.caserio}, {p.distrito}. <span className="dato">{p.altitud} m</span>, variedad {VARIEDADES[p.variedad] ?? p.variedad} (clase {p.clase}).</p>
      </div>

      <div className="grid gap-5 lg:grid-cols-[1fr_360px]">
        <section className="hoja p-5">
          <p className="text-[18px] leading-relaxed">{r.porque}</p>
          <div className="mt-5 flex items-baseline justify-between gap-3">
            <h2 className="text-[16px]">Unidades de riesgo por día</h2>
            <p className="dato text-[14px] text-puna">{r.rancha.acumulado} de {r.rancha.umbral} acumuladas, {r.rancha.proyectado_3d} con el pronóstico</p>
          </div>
          <div className="mt-3"><Barras umbral={r.rancha.umbral} datos={r.dias.map((x) => {
            const f = new Date(x.fecha + 'T12:00:00');
            return { etiqueta: `${DIAS[f.getDay()]} ${x.fecha.slice(8, 10)}`, valor: x.bu, futuro: x.fecha >= d.referencia.slice(0, 10) };
          })} /></div>
          <div className="mt-2 flex gap-4 text-[13px] text-puna">
            <span className="flex items-center gap-1.5"><span className="h-2.5 w-2.5 rounded-[2px] bg-curva" />observado</span>
            <span className="flex items-center gap-1.5"><span className="h-2.5 w-2.5 rounded-[2px] bg-[#A9C7E8]" />pronóstico</span>
            <span>Cada periodo va de mediodía a mediodía (método de Fry, 1983).</span>
          </div>
        </section>

        <aside className="space-y-4">
          <section className="hoja p-4">
            <h2 className="text-[16px]">Mejor momento para aplicar</h2>
            {r.ventana.length ? (
              <ul className="mt-2 space-y-2">
                {r.ventana.map((v) => (
                  <li key={v.inicio} className="border-l-2 border-bajo pl-3">
                    <p className="font-rotulo text-[16px] font-semibold first-letter:uppercase">{v.texto}</p>
                    <p className="text-[13px] text-puna">Viento {v.viento_kmh} km/h, {v.t_media} °C, sin lluvia prevista.</p>
                  </li>
                ))}
              </ul>
            ) : <p className="mt-2 text-[14px] text-puna">En las próximas 72 h no hay un bloque con viento suave, sin lluvia y humedad adecuada.</p>}
            <p className="mt-3 text-[12px] text-puna">Siga la etiqueta del producto y a su técnico.</p>
          </section>
          <section className="hoja p-4">
            <h2 className="text-[16px]">Heladas</h2>
            <p className="mt-1 text-[14px]">{!r.helada || r.helada.nivel === 'SIN RIESGO'
              ? <>Sin riesgo; la mínima prevista es <span className="dato">{r.helada?.t_min ?? '—'} °C</span>.</>
              : <span className="text-helada">{r.helada.nivel === 'ALERTA' ? 'Helada' : 'Posible helada'} el {r.helada.texto}.</span>}</p>
          </section>
          <section className="hoja p-4">
            <h2 className="text-[16px]">Con el pronóstico global de 27 km</h2>
            <p className="mt-1 text-[14px]">Diría <strong className={NIVEL_UI[rb.rancha.nivel].color}>{NIVEL_UI[rb.rancha.nivel].texto.toLowerCase()}</strong> con {rb.rancha.acumulado} unidades. El modelo corrige por altitud y relieve.</p>
          </section>
        </aside>
      </div>

      <div className="grid gap-5 lg:grid-cols-[1fr_360px]">
        <section className="hoja space-y-5 p-5">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <h2>Clima de la chacra hora por hora</h2>
            <label className="flex items-center gap-2 text-[14px] text-puna">
              <input type="checkbox" checked={base} onChange={(e) => setBase(e.target.checked)} className="accent-curva" />
              Comparar con el pronóstico global sin modelo
            </label>
          </div>
          <div>
            <Leyenda items={[{ color: '#1B4C80', etiqueta: 'Humedad relativa (%); franja: 85 % o más' }, ...(base ? [{ color: '#8696A0', etiqueta: 'sin modelo', punteada: true }] : [])]} />
            <Serie tiempos={t} unidad="%" refIdx={refIdx} banda={[85, 100]} bandaColor="#1B4C80"
              lineas={[{ valores: d.serie.map((s) => s.rh), color: '#1B4C80', etiqueta: 'RH' }, ...(base ? [{ valores: d.serie_base.map((s) => s.rh), color: '#8696A0', etiqueta: 'RH base', punteada: true }] : [])]} />
          </div>
          <div>
            <Leyenda items={[{ color: '#D32F2F', etiqueta: 'Temperatura (°C)' }, ...(base ? [{ color: '#8696A0', etiqueta: 'sin modelo', punteada: true }] : [])]} />
            <Serie tiempos={t} unidad="°C" refIdx={refIdx}
              lineas={[{ valores: d.serie.map((s) => s.t_c), color: '#D32F2F', etiqueta: 'T' }, ...(base ? [{ valores: d.serie_base.map((s) => s.t_c), color: '#8696A0', etiqueta: 'T base', punteada: true }] : [])]} />
          </div>
          <div>
            <Leyenda items={[{ color: '#2E7D32', etiqueta: 'Viento (km/h); franja: 6 a 10 km/h, apto para aplicar' }]} />
            <Serie tiempos={t} unidad="km/h" refIdx={refIdx} banda={[6, 10]} lineas={[{ valores: d.serie.map((s) => s.viento), color: '#2E7D32', etiqueta: 'Viento' }]} alto={120} />
          </div>
          {lluvia.some((v) => v > 0) && (
            <div>
              <Leyenda items={[{ color: '#1565C0', etiqueta: 'Lluvia (mm/h), de Open-Meteo: el modelo no predice lluvia' }]} />
              <Serie tiempos={t} unidad="mm" refIdx={refIdx} lineas={[{ valores: lluvia, color: '#1565C0', etiqueta: 'Lluvia' }]} alto={100} />
            </div>
          )}
        </section>
        <aside className="space-y-4">
          <Aplicaciones id={id} lista={apl} alGuardar={cargar} />
          <Editar p={p} alGuardar={cargar} />
        </aside>
      </div>
    </div>
  );
}

function Aplicaciones({ id, lista, alGuardar }: { id: number; lista: { fecha: string; fuente: string }[]; alGuardar: () => void }) {
  const hoy = new Date().toISOString().slice(0, 10);
  const [fecha, setFecha] = useState(hoy);
  const [error, setError] = useState('');
  const guardar = async () => {
    setError('');
    try { await api.registrarAplicacion(id, fecha); alGuardar(); }
    catch (e) { setError(e instanceof ApiError ? e.message : 'No se pudo registrar.'); }
  };
  return (
    <section className="hoja p-4">
      <h2 className="text-[16px]">Aplicaciones</h2>
      <p className="text-[13px] text-puna">Al registrar una aplicación, el riesgo se vuelve a contar desde esa fecha.</p>
      <div className="mt-3 flex gap-2">
        <input type="date" max={hoy} value={fecha} onChange={(e) => setFecha(e.target.value)} className="campo !py-1.5" aria-label="Fecha de la aplicación" />
        <button className="boton-tinta shrink-0" onClick={guardar}>Registrar</button>
      </div>
      {error && <div className="mt-2"><Err texto={error} /></div>}
      <ul className="mt-3 divide-y divide-puna-linea text-[14px]">
        {lista.map((a, k) => <li key={k} className="flex justify-between py-1.5"><span className="dato">{a.fecha}</span><span className="text-puna">{a.fuente === 'whatsapp' ? 'por WhatsApp' : 'por el técnico'}</span></li>)}
        {lista.length === 0 && <li className="py-1.5 text-puna">Sin aplicaciones registradas.</li>}
      </ul>
    </section>
  );
}

function Editar({ p, alGuardar }: { p: Detalle['parcela']; alGuardar: () => void }) {
  const [nombre, setNombre] = useState(p.nombre);
  const [variedad, setVariedad] = useState(p.variedad);
  const [msg, setMsg] = useState('');
  const guardar = async (e: React.FormEvent) => {
    e.preventDefault(); setMsg('');
    try { await api.editarChacra(p.id, { nombre, variedad }); setMsg('Cambios guardados; el riesgo se recalculó.'); alGuardar(); }
    catch (err) { setMsg(err instanceof ApiError ? err.message : 'No se pudo guardar.'); }
  };
  return (
    <form onSubmit={guardar} className="hoja space-y-2 p-4">
      <h2 className="text-[16px]">Datos de la chacra</h2>
      <label className="block text-[14px]">Nombre<input className="campo mt-1" value={nombre} minLength={2} maxLength={80} onChange={(e) => setNombre(e.target.value)} /></label>
      <label className="block text-[14px]">Variedad<select className="campo mt-1" value={variedad} onChange={(e) => setVariedad(e.target.value)}>
        {Object.entries(VARIEDADES).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
      <button className="boton-linea" type="submit">Guardar cambios</button>
      {msg && <p className="text-[13px] text-glaciar-oscuro" role="status">{msg}</p>}
    </form>
  );
}
