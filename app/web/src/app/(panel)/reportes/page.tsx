'use client';

import dynamic from 'next/dynamic';
import Link from 'next/link';
import { useEffect, useMemo, useRef, useState } from 'react';
import { api, type Meta, type Reporte, type Visita } from '@/lib/api';
import { Cargando, Hero, NivelTag, Nota } from '@/components/ui';
import { Formato } from '@/components/WhatsApp';

const Mapa = dynamic(() => import('@/components/Mapa'), { ssr: false, loading: () => <Cargando texto="Cargando el mapa" /> });

type Ve = 'confirmado' | 'descartado' | 'otra_foto';
type Resp = 'visita' | 'recomendar';
const ESTADO: Record<string, { txt: string; cls: string }> = {
  pendiente: { txt: 'Por revisar', cls: 'bg-medio-claro text-medio' },
  confirmado: { txt: 'Es rancha', cls: 'bg-alto-claro text-alto' },
  descartado: { txt: 'No es rancha', cls: 'bg-bajo-claro text-bajo' },
  otra_foto: { txt: 'Pidió otra foto', cls: 'bg-nieve text-puna' },
};
const OPC_VE: { id: Ve; titulo: string; ayuda: string }[] = [
  { id: 'confirmado', titulo: 'Es rancha', ayuda: 'Activa la alerta vecinal' },
  { id: 'descartado', titulo: 'No es rancha', ayuda: 'Se responde sin alarma' },
  { id: 'otra_foto', titulo: 'No se puede saber', ayuda: 'Se pide otra foto' },
];
const OPC_RESP: { id: Resp; titulo: string; ayuda: string }[] = [
  { id: 'visita', titulo: 'Programar visita', ayuda: 'Elige la fecha' },
  { id: 'recomendar', titulo: 'Solo recomendar', ayuda: 'Aplicar en el próximo buen momento' },
];
const RESULTADO: Record<Ve, string> = {
  confirmado: '🔴 *Sí es rancha.* Aplica en el próximo buen momento y revisa las plantas vecinas.',
  descartado: '🟢 *No es rancha.* Lo que se ve en la foto no es rancha. Sigue revisando tus plantas.',
  otra_foto: '📸 *No se puede saber con esta foto.* Envíame otra de cerca, con luz de día, con *FOTO*.',
};
const fechaLarga = (iso: string) => new Date(`${iso}T12:00:00`).toLocaleDateString('es-PE', { weekday: 'long', day: 'numeric', month: 'long' });
const hora = (iso: string) => new Date(iso).toLocaleString('es-PE', { timeZone: 'America/Lima', weekday: 'short', day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });

/** Opción grande sin marcar por defecto (56 px en celular). */
function Opcion({ activo, deshabilitado, titulo, ayuda, onClick }: { activo: boolean; deshabilitado?: boolean; titulo: string; ayuda: string; onClick: () => void }) {
  return (
    <button type="button" role="radio" aria-checked={activo} disabled={deshabilitado} onClick={onClick}
      className={`flex min-h-[56px] w-full items-center gap-3 rounded border px-3 py-2 text-left transition-colors disabled:opacity-50 ${activo ? 'border-curva bg-curva/10' : 'border-puna-linea bg-papel hover:border-curva/40'}`}>
      <span className={`flex h-5 w-5 shrink-0 items-center justify-center rounded-full border-2 ${activo ? 'border-curva' : 'border-puna-clara'}`}>
        {activo && <span className="h-2.5 w-2.5 rounded-full bg-curva" />}
      </span>
      <span><span className="block font-semibold leading-tight">{titulo}</span><span className="block text-[12.5px] text-puna">{ayuda}</span></span>
    </button>
  );
}

export default function Reportes() {
  const [reportes, setReportes] = useState<Reporte[] | null>(null);
  const [filtro, setFiltro] = useState<'pendiente' | 'revisados' | 'todos'>('pendiente');
  const [sel, setSel] = useState<number | null>(null);
  const [ve, setVe] = useState<Ve | null>(null);
  const [resp, setResp] = useState<Resp | null>(null);
  const [fecha, setFecha] = useState('');
  const [nota, setNota] = useState('');
  const [vecinos, setVecinos] = useState(true);
  const [nVecinos, setNVecinos] = useState<number | null>(null);
  const [confirmar, setConfirmar] = useState(false);
  const [enviando, setEnviando] = useState(false);
  const [paso, setPaso] = useState<1 | 2>(1);                    // celular: un paso por pantalla
  const [msg, setMsg] = useState('');
  const [mapa, setMapa] = useState<{ meta: Meta; geo: GeoJSON.FeatureCollection; visitas: Visita[] } | null>(null);
  const volver = useRef<HTMLButtonElement>(null);

  const cargar = () => api.reportes().then((r) => { setReportes(r); return r; });
  useEffect(() => {
    cargar().then((r) => setSel(r.find((x) => x.estado === 'pendiente')?.id ?? r[0]?.id ?? null));
    Promise.all([api.meta(), api.reportesGeo(), api.visitas()]).then(([meta, geo, visitas]) => setMapa({ meta, geo, visitas })).catch(() => null);
  }, []);
  useEffect(() => {
    setVe(null); setResp(null); setFecha(''); setNota(''); setVecinos(true); setPaso(1); setNVecinos(null);
    if (sel != null) api.vecinos(sel).then((v) => setNVecinos(v.n)).catch(() => setNVecinos(0));
  }, [sel]);
  useEffect(() => {
    if (!confirmar) return;
    volver.current?.focus();                                     // el foco empieza en "Volver y revisar"
    const esc = (e: KeyboardEvent) => { if (e.key === 'Escape') setConfirmar(false); };
    window.addEventListener('keydown', esc);
    return () => window.removeEventListener('keydown', esc);
  }, [confirmar]);

  const lista = useMemo(() => (reportes ?? []).filter((r) => filtro === 'todos' || (filtro === 'pendiente' ? r.estado === 'pendiente' : r.estado !== 'pendiente')), [reportes, filtro]);
  if (!reportes) return <Cargando />;
  const pendientes = reportes.filter((r) => r.estado === 'pendiente');
  const r = reportes.find((x) => x.id === sel) ?? null;
  const idx = r ? lista.findIndex((x) => x.id === r.id) : -1;
  const revisable = r?.estado === 'pendiente';
  const listo = ve != null && resp != null && (resp !== 'visita' || fecha !== '');
  const avisaVecinos = ve === 'confirmado' && vecinos;
  const personas = 1 + (avisaVecinos ? nVecinos ?? 0 : 0);
  const tecnica = 'Rosa';

  const vista = !ve || !resp ? null
    : `🔎 *${tecnica}, tu técnica, revisó tu foto*\n${RESULTADO[ve]}${nota ? `\n_${nota}_` : ''}`
      + `${resp === 'visita' && fecha ? `\n📅 *Visita a tu chacra:* ${fechaLarga(fecha)}` : ''}`;

  const enviar = async () => {
    if (!r || !ve) return;
    setEnviando(true);
    try {
      const out = await api.validar(r.id, ve, { nota: nota || undefined, visita: resp === 'visita' && fecha ? fechaLarga(fecha) : undefined, avisar_vecinos: avisaVecinos });
      setMsg(`Respuesta enviada a ${r.agricultor ?? 'el agricultor'}${out.alertas_vecinales.length ? ` y alerta a ${out.alertas_vecinales.length} chacra(s) vecinas` : ''}.`);
      setConfirmar(false);
      const nuevos = await cargar();
      setSel(nuevos.find((x) => x.estado === 'pendiente')?.id ?? r.id);
    } finally { setEnviando(false); }
  };

  return (
    <div className="space-y-5">
      <div>
        <h1>Reportes de campo</h1>
        <p className="text-puna">Fotos enviadas por los agricultores. El bot no diagnostica; tú lo confirmas.</p>
      </div>
      <Hero cifra={pendientes.length} titulo={pendientes.length === 1 ? 'foto espera tu revisión' : 'fotos esperan tu revisión'}
        texto={pendientes.length ? 'Al confirmar una rancha, avisas a las chacras vecinas a favor del viento.' : 'No hay fotos por revisar.'}>
        {pendientes.length > 0 && <button className="boton-lima" onClick={() => { setFiltro('pendiente'); setSel(pendientes[pendientes.length - 1].id); }}>Revisar la primera</button>}
      </Hero>
      {msg && <p className="rounded border border-bajo/30 bg-bajo-claro px-3 py-2 text-[14px] font-medium text-bajo" role="status">{msg}</p>}

      <div className="grid gap-5 lg:grid-cols-[320px_1fr]">
        {/* Lista */}
        <section className={`space-y-3 ${r ? 'hidden lg:block' : ''}`}>
          <div className="flex gap-2 overflow-x-auto pb-1">
            {([['pendiente', `Por revisar ${pendientes.length}`], ['revisados', 'Revisados'], ['todos', 'Todos']] as const).map(([id, t]) => (
              <button key={id} className="filtro shrink-0" aria-pressed={filtro === id} onClick={() => setFiltro(id)}>{t}</button>
            ))}
          </div>
          <ul className="space-y-2">
            {lista.map((x) => (
              <li key={x.id}>
                <button onClick={() => setSel(x.id)} aria-current={x.id === sel ? 'true' : undefined}
                  className={`flex w-full items-center gap-3 rounded-tarjeta border bg-papel p-3 text-left transition-colors ${x.id === sel ? 'border-curva ring-2 ring-curva/30' : 'border-puna-linea hover:border-curva/40'}`}>
                  {x.foto
                    ? <img src={`/api/reportes/${x.id}/foto`} alt="" className="h-12 w-12 shrink-0 rounded object-cover" />
                    : <span className="flex h-12 w-12 shrink-0 items-center justify-center rounded bg-nieve text-puna">—</span>}
                  <span className="min-w-0 flex-1">
                    <span className="block truncate font-semibold">{x.agricultor ?? 'Sin nombre'}</span>
                    <span className="block truncate text-[12.5px] text-puna">{x.caserio ?? '—'}{x.altitud ? ` · ${x.altitud.toLocaleString('es-PE')} m` : ''}</span>
                    <span className="block text-[12px] text-puna">{hora(x.creado)}</span>
                  </span>
                  <span className={`shrink-0 rounded-full px-2 py-0.5 text-[11.5px] font-bold ${ESTADO[x.estado]?.cls}`}>{ESTADO[x.estado]?.txt ?? x.estado}</span>
                </button>
              </li>
            ))}
            {lista.length === 0 && <li className="rounded-tarjeta border border-dashed border-puna-clara p-6 text-center text-[14px] text-puna">Nada aquí. Cuando un agricultor envía una FOTO por WhatsApp, aparece en esta lista.</li>}
          </ul>
        </section>

        {/* Detalle */}
        {r && (
          <section className="hoja p-5 pb-24 lg:pb-5">
            <div className="mb-3 flex items-center gap-2 lg:hidden">
              <button className="boton-linea !min-h-[40px] !px-3" onClick={() => setSel(null)}>← Lista</button>
              <span className="text-[13px] text-puna">Reporte {idx + 1} de {lista.length}</span>
            </div>
            <div className="flex flex-wrap items-start gap-3">
              <div className="mr-auto">
                <h2 className="text-[22px]">{r.agricultor ?? 'Sin nombre'}</h2>
                <p className="text-[13px] text-puna">WhatsApp {r.telefono ?? '—'}</p>
              </div>
              <span className={`rounded-full px-2.5 py-1 text-[12.5px] font-bold ${ESTADO[r.estado]?.cls}`}>{ESTADO[r.estado]?.txt}</span>
            </div>
            <div className="mt-4 grid gap-5 md:grid-cols-[260px_1fr]">
              {r.foto
                ? <img src={`/api/reportes/${r.id}/foto`} alt={`Foto enviada por ${r.agricultor ?? 'el agricultor'}`} className="aspect-[4/3] w-full rounded-tarjeta object-cover" />
                : <div className="flex aspect-[4/3] items-center justify-center rounded-tarjeta bg-nieve text-puna">Sin foto</div>}
              <div className="space-y-3">
                <dl className="grid grid-cols-2 gap-x-4 gap-y-2 text-[14px]">
                  <div><dt className="text-[12px] text-puna">Caserío</dt><dd className="font-semibold">{r.caserio ?? '—'}{r.distrito ? `, ${r.distrito}` : ''}</dd></div>
                  <div><dt className="text-[12px] text-puna">Altitud · celda</dt><dd className="font-semibold">{r.altitud?.toLocaleString('es-PE') ?? '—'} m{r.celda ? ` · (${r.celda[0]}, ${r.celda[1]})` : ''}</dd></div>
                  <div><dt className="text-[12px] text-puna">Enviado</dt><dd className="font-semibold first-letter:uppercase">{hora(r.creado)}</dd></div>
                  <div><dt className="text-[12px] text-puna">Chacra</dt>
                    <dd className="font-semibold">{r.parcela_id ? <Link className="text-glaciar hover:underline" href={`/chacras/${r.parcela_id}`}>Ver ficha</Link> : '—'}</dd></div>
                </dl>
                <div className="rounded bg-nieve p-3">
                  <p className="text-[12px] font-bold uppercase tracking-wide text-puna">Según el modelo, esta chacra</p>
                  <div className="mt-1 flex flex-wrap items-center gap-2"><NivelTag nivel={r.nivel} /></div>
                  {r.porque && <p className="mt-1 text-[13px] text-tinta-suave">{r.porque}</p>}
                </div>
                {r.mensaje && <p className="text-[14px]"><span className="text-puna">Mensaje del agricultor:</span> “{r.mensaje}”</p>}
              </div>
            </div>

            {revisable ? (
              <div className="mt-6 space-y-5">
                <fieldset className={`${paso === 2 ? 'hidden lg:block' : ''}`}>
                  <legend className="font-rotulo text-[16px] font-semibold">1. ¿Qué ves en la foto?</legend>
                  <div role="radiogroup" className="mt-2 grid gap-2 sm:grid-cols-3">
                    {OPC_VE.map((o) => <Opcion key={o.id} activo={ve === o.id} titulo={o.titulo} ayuda={o.ayuda} onClick={() => setVe(o.id)} />)}
                  </div>
                </fieldset>
                <fieldset className={`${paso === 1 ? 'hidden lg:block' : ''}`}>
                  <legend className="font-rotulo text-[16px] font-semibold">2. ¿Qué le respondemos?</legend>
                  <div role="radiogroup" className="mt-2 grid gap-2 sm:grid-cols-2">
                    {OPC_RESP.map((o) => <Opcion key={o.id} activo={resp === o.id} titulo={o.titulo} ayuda={o.ayuda} onClick={() => setResp(o.id)} />)}
                  </div>
                  {resp === 'visita' && (
                    <label className="mt-3 block max-w-xs text-[14px] font-medium">Fecha de la visita
                      <input type="date" className="campo mt-1" value={fecha} min={new Date().toISOString().slice(0, 10)} onChange={(e) => setFecha(e.target.value)} />
                    </label>
                  )}
                  <label className="mt-3 block text-[14px] font-medium">Nota para el agricultor (opcional)
                    <input className="campo mt-1" maxLength={200} value={nota} onChange={(e) => setNota(e.target.value)} placeholder="Ej.: Retira las hojas con manchas" />
                  </label>
                  <label className={`mt-3 flex min-h-[44px] items-center gap-3 rounded border border-puna-linea px-3 ${ve !== 'confirmado' ? 'opacity-50' : ''}`}>
                    <input type="checkbox" className="h-5 w-5 accent-[#7CC8FF]" disabled={ve !== 'confirmado'} checked={ve === 'confirmado' && vecinos} onChange={(e) => setVecinos(e.target.checked)} />
                    <span><span className="block font-semibold">Avisar a las chacras vecinas</span>
                      <span className="block text-[12.5px] text-puna">{ve === 'confirmado' ? `${nVecinos ?? '…'} chacra(s) a favor del viento` : 'Se activa si eliges «Es rancha»'}</span></span>
                  </label>
                </fieldset>

                <div className={`${paso === 1 ? 'hidden lg:block' : ''}`}>
                  <p className="text-[12px] font-bold uppercase tracking-wide text-puna">Vista previa en WhatsApp</p>
                  <div className="mt-2 rounded-tarjeta bg-wa-fondo p-3">
                    {vista
                      ? <div className="max-w-[420px] whitespace-pre-line rounded-xl rounded-tl-sm bg-white px-3 py-2 text-[14px] shadow-sm"><Formato texto={vista} /></div>
                      : <p className="py-3 text-center text-[13px] text-puna">La vista previa aparece cuando respondas las 2 preguntas.</p>}
                  </div>
                </div>

                {/* Escritorio */}
                <div className="hidden items-center justify-end gap-3 lg:flex">
                  {!listo && <span className="text-[13px] text-puna">Responde las 2 preguntas para enviar</span>}
                  <button className="boton-tinta" disabled={!listo} onClick={() => setConfirmar(true)}>Enviar respuesta</button>
                </div>
                {/* Celular: botón fijo abajo */}
                <div className="fixed inset-x-0 bottom-[60px] z-20 border-t border-puna-linea bg-papel p-3 lg:hidden">
                  {paso === 1
                    ? <button className="boton-tinta w-full !min-h-[52px]" disabled={!ve} onClick={() => setPaso(2)}>Siguiente</button>
                    : <div className="flex gap-2"><button className="boton-linea !min-h-[52px]" onClick={() => setPaso(1)}>Atrás</button>
                      <button className="boton-tinta flex-1 !min-h-[52px]" disabled={!listo} onClick={() => setConfirmar(true)}>Enviar respuesta</button></div>}
                </div>
              </div>
            ) : (
              <p className="mt-6 rounded bg-nieve px-3 py-2 text-[14px] text-puna">Este reporte ya fue revisado{r.diagnostico ? `: ${r.diagnostico}` : ''}.</p>
            )}
          </section>
        )}
      </div>

      {mapa && (
        <details className="hoja p-4">
          <summary className="cursor-pointer font-rotulo font-semibold">Ver reportes y alertas vecinales en el mapa</summary>
          <div className="mt-3">
            <Mapa meta={mapa.meta} capa={null} geo={mapa.geo} parcelas={mapa.visitas} className="h-[440px]" onSelect={(id) => { window.location.href = `/chacras/${id}`; }} />
            <p className="mt-2 text-[13px] text-puna">Círculos: reportes (ocre, por revisar; rojo, rancha confirmada). Líneas rojas: alertas enviadas a las chacras a favor del viento.</p>
          </div>
        </details>
      )}
      <Nota>La alerta vecinal es una regla simple: viento medio del modelo en las 36 h siguientes, radio de 5 km y ±45° a favor del viento. No es un modelo epidemiológico validado.</Nota>

      {/* P3b · Confirmación antes de enviar */}
      {confirmar && r && ve && (
        <div className="fixed inset-0 z-50 flex items-end justify-center bg-nieve/80 p-0 backdrop-blur-sm sm:items-center sm:p-4" onClick={() => setConfirmar(false)}>
          <div role="dialog" aria-modal="true" aria-labelledby="conf-t" className="w-full max-w-md rounded-t-tarjeta bg-papel p-5 shadow-hoja sm:rounded-tarjeta" onClick={(e) => e.stopPropagation()}>
            <h2 id="conf-t" className="text-[20px]">¿Enviar la respuesta?</h2>
            <ul className="mt-3 space-y-2 text-[14.5px]">
              <li>✉️ Se escribe a <b>{r.agricultor ?? 'el agricultor'}</b> por WhatsApp: «{OPC_VE.find((o) => o.id === ve)?.titulo}».</li>
              {avisaVecinos && <li>⚠️ <b>{nVecinos ?? 0} chacra(s) vecinas</b> reciben la alerta de rancha cercana.</li>}
              {resp === 'visita' && fecha && <li>📅 Se agenda la visita para el <b>{fechaLarga(fecha)}</b>.</li>}
            </ul>
            <p className="mt-3 rounded bg-medio-claro px-3 py-2 text-[13px] font-medium text-medio">Los mensajes de WhatsApp no se pueden borrar después de enviados.</p>
            <div className="mt-5 flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
              <button ref={volver} className="boton-linea" onClick={() => setConfirmar(false)}>Volver y revisar</button>
              <button className="boton-tinta" disabled={enviando} onClick={enviar}>
                {enviando ? 'Enviando…' : `Sí, enviar a ${personas} ${personas === 1 ? 'persona' : 'personas'}`}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
