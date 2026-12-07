'use client';

import dynamic from 'next/dynamic';
import Link from 'next/link';
import { useEffect, useMemo, useState } from 'react';
import { api, ApiError, VARIEDADES, type Meta, type Nivel, type Productor, type Visita } from '@/lib/api';
import { Cargando, Error as Err, HeladaTag, Hero, NivelTag, Nota } from '@/components/ui';

const Mapa = dynamic(() => import('@/components/Mapa'), { ssr: false, loading: () => <Cargando texto="Cargando el mapa" /> });

const FILTROS: { id: 'todas' | 'visitar' | Nivel | 'helada'; label: string }[] = [
  { id: 'todas', label: 'Todas' }, { id: 'visitar', label: 'Para visitar' }, { id: 'APLICAR', label: '▲ Rancha ALTO' },
  { id: 'VIGILAR', label: '● Rancha MEDIO' }, { id: 'helada', label: 'Posible helada' }, { id: 'NO HACE FALTA', label: '✓ BAJO' }];
const hayHelada = (p: Visita) => p.helada?.nivel === 'ALERTA' || p.helada?.nivel === 'VIGILANCIA';
const TEND: Record<number, { s: string; t: string; cls: string }> = {
  1: { s: '↑', t: 'subió', cls: 'text-alto' }, [-1]: { s: '↓', t: 'bajó', cls: 'text-bajo' }, 0: { s: '', t: '', cls: '' } };

function leerRuta(): number[] {
  try { return JSON.parse(localStorage.getItem('ra_ruta_manana') ?? '[]'); } catch { return []; }
}

export default function Chacras() {
  const [parcelas, setParcelas] = useState<Visita[] | null>(null);
  const [meta, setMeta] = useState<Meta | null>(null);
  const [filtro, setFiltro] = useState<(typeof FILTROS)[number]['id']>('todas');
  const [q, setQ] = useState('');
  const [nueva, setNueva] = useState(false);
  const [ruta, setRuta] = useState<number[]>([]);
  const cargar = () => Promise.all([api.visitas(), api.meta()]).then(([p, m]) => { setParcelas(p); setMeta(m); });
  useEffect(() => { cargar(); setRuta(leerRuta()); }, []);
  const planificar = (id: number) => {
    const r = ruta.includes(id) ? ruta.filter((x) => x !== id) : [...ruta, id];
    setRuta(r);
    try { localStorage.setItem('ra_ruta_manana', JSON.stringify(r)); } catch { /* sin almacenamiento */ }
  };

  const lista = useMemo(() => (parcelas ?? []).filter((p) =>
    (filtro === 'todas' || (filtro === 'visitar' ? p.motivos.length > 0 : filtro === 'helada' ? hayHelada(p) : p.nivel === filtro))
    && `${p.nombre} ${p.agricultor} ${p.caserio ?? ''}`.toLowerCase().includes(q.trim().toLowerCase())), [parcelas, filtro, q]);

  if (!parcelas || !meta) return <Cargando />;
  const visitar = parcelas.filter((p) => p.motivos.length > 0 && (p.pidio_hablar || p.reportes_pendientes > 0 || p.nivel === 'APLICAR' || hayHelada(p))).slice(0, 6).length;
  const ind = [
    { n: parcelas.filter((p) => p.activo).length, t: 'chacras activas', cls: '' },
    { n: parcelas.filter((p) => p.nivel === 'APLICAR').length, t: '▲ rancha ALTO', cls: 'text-alto' },
    { n: parcelas.filter(hayHelada).length, t: 'posible helada', cls: 'text-helada' },
    { n: parcelas.reduce((a, p) => a + p.reportes_pendientes, 0), t: 'fotos por revisar', cls: 'text-medio' },
  ];

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end gap-3">
        <div className="mr-auto">
          <h1>Chacras por prioridad</h1>
          <p className="text-puna">{parcelas.length} chacras registradas · riesgo de la corrida del {meta.referencia_lima}</p>
        </div>
        <a href="/api/export/chacras.csv" className="boton-linea hidden sm:inline-flex">Descargar CSV</a>
        <button className="boton-tinta" onClick={() => setNueva(true)}>Registrar chacra</button>
      </div>

      {nueva && <NuevaChacra meta={meta} alCerrar={(ok) => { setNueva(false); if (ok) cargar(); }} />}

      <Hero cifra={visitar} titulo={visitar === 1 ? 'chacra conviene visitar mañana' : 'chacras conviene visitar mañana'}
        texto="Las primeras de la lista: pedidos de hablar con la técnica, fotos sin revisar, rancha ALTO y posible helada.">
        {ruta.length > 0 && <span className="rounded-full bg-marca-lima px-3 py-1 text-[13px] font-bold text-marca">{ruta.length} en tu ruta de mañana</span>}
      </Hero>
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        {ind.map((x) => (
          <div key={x.t} className="hoja px-4 py-3"><p className={`font-rotulo text-[28px] font-bold leading-none ${x.cls}`}>{x.n}</p><p className="mt-1 text-[13px] text-puna">{x.t}</p></div>
        ))}
      </div>

      <div className="flex flex-wrap items-center gap-2">
        <div className="-mx-4 flex gap-2 overflow-x-auto px-4 pb-1 lg:mx-0 lg:px-0">
          {FILTROS.map((f) => <button key={f.id} className="filtro shrink-0" aria-pressed={filtro === f.id} onClick={() => setFiltro(f.id)}>{f.label}</button>)}
        </div>
        <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Buscar por productor o caserío" className="campo !min-h-[40px] lg:ml-auto lg:max-w-xs" aria-label="Buscar" />
      </div>

      <div className="grid gap-5 2xl:grid-cols-[1fr_440px]">
        {/* Escritorio: tabla */}
        <div className="hoja hidden overflow-x-auto md:block">
          <table className="tabla">
            <thead><tr><th>#</th><th>Productor y chacra</th><th>Altitud</th><th>Rancha</th><th>Helada</th><th>Por qué está en este lugar</th><th /></tr></thead>
            <tbody>
              {lista.map((p) => (
                <tr key={p.id} className="cursor-pointer" onClick={() => { window.location.href = `/chacras/${p.id}`; }}>
                  <td className="dato text-puna">{parcelas.indexOf(p) + 1}</td>
                  <td><Link href={`/chacras/${p.id}`} className="font-semibold hover:underline" onClick={(e) => e.stopPropagation()}>{p.agricultor.replace(' (ficticio)', '')}</Link>
                    <p className="text-[13px] text-puna">{p.caserio}{p.distrito ? `, ${p.distrito}` : ''}</p></td>
                  <td className="dato">{p.altitud.toLocaleString('es-PE')} m</td>
                  <td className="whitespace-nowrap"><NivelTag nivel={p.nivel} corto />
                    {TEND[p.tendencia]?.s && <span className={`ml-1 font-bold ${TEND[p.tendencia].cls}`} title={`El riesgo ${TEND[p.tendencia].t}`}>{TEND[p.tendencia].s}<span className="sr-only">{TEND[p.tendencia].t}</span></span>}</td>
                  <td><HeladaTag nivel={p.helada?.nivel} /></td>
                  <td><div className="flex flex-wrap gap-1">{p.motivos.map((m) => <span key={m} className={`rounded-full px-2 py-0.5 text-[12px] font-semibold ${m.startsWith('Pidió') ? 'bg-alto text-white' : 'bg-nieve text-tinta-suave'}`}>{m}</span>)}
                    {p.motivos.length === 0 && <span className="text-[13px] text-puna">Sin novedades</span>}</div></td>
                  <td onClick={(e) => e.stopPropagation()}>
                    <button className={`${ruta.includes(p.id) ? 'boton-tinta' : 'boton-linea'} !min-h-[40px] !px-3 text-[13px]`} onClick={() => planificar(p.id)} aria-pressed={ruta.includes(p.id)}>
                      {ruta.includes(p.id) ? '✓ En la ruta' : 'Planificar'}</button></td>
                </tr>
              ))}
              {lista.length === 0 && <tr><td colSpan={7} className="py-8 text-center text-puna">Ninguna chacra coincide con el filtro.</td></tr>}
            </tbody>
          </table>
        </div>
        {/* Celular: tarjetas */}
        <ul className="space-y-3 md:hidden">
          {lista.map((p) => (
            <li key={p.id} className="hoja p-4">
              <div className="flex items-start gap-2">
                <div className="min-w-0 flex-1">
                  <Link href={`/chacras/${p.id}`} className="text-[16px] font-semibold">{p.agricultor.replace(' (ficticio)', '')}</Link>
                  <p className="text-[13px] text-puna">{p.caserio} · {p.altitud.toLocaleString('es-PE')} m</p>
                </div>
                <span className="dato text-[13px] text-puna">#{parcelas.indexOf(p) + 1}</span>
              </div>
              <div className="mt-2 flex flex-wrap items-center gap-2"><NivelTag nivel={p.nivel} corto /><HeladaTag nivel={p.helada?.nivel} /></div>
              {p.motivos.length > 0 && <p className="mt-2 text-[13px] text-tinta-suave">{p.motivos.join(' · ')}</p>}
              <button className={`${ruta.includes(p.id) ? 'boton-tinta' : 'boton-linea'} mt-3 w-full`} onClick={() => planificar(p.id)}>{ruta.includes(p.id) ? '✓ En la ruta de mañana' : 'Planificar'}</button>
            </li>
          ))}
        </ul>
        <div className="hidden 2xl:block"><Mapa meta={meta} capa={null} parcelas={lista} onSelect={(id) => { window.location.href = `/chacras/${id}`; }} className="h-[560px]" /></div>
      </div>
    </div>
  );
}

function NuevaChacra({ meta, alCerrar }: { meta: Meta; alCerrar: (ok: boolean) => void }) {
  const [productores, setProductores] = useState<Productor[]>([]);
  const [f, setF] = useState({ agricultor_id: 0, nombre: '', variedad: 'yungay', fecha_siembra: '' });
  const [pos, setPos] = useState<{ lat: number | null; lon: number | null }>({ lat: null, lon: null });
  const [error, setError] = useState('');
  const [guardando, setGuardando] = useState(false);
  useEffect(() => { api.productores().then((p) => { setProductores(p); if (p[0]) setF((x) => ({ ...x, agricultor_id: p[0].id })); }); }, []);
  const elegir = useMemo(() => ({ ...pos, onPick: (lat: number, lon: number) => setPos({ lat, lon }) }), [pos]);

  const guardar = async (e: React.FormEvent) => {
    e.preventDefault(); setError('');
    if (pos.lat == null || pos.lon == null) { setError('Marca la chacra en el mapa con un clic.'); return; }
    setGuardando(true);
    try {
      await api.crearChacra({ agricultor_id: f.agricultor_id, nombre: f.nombre, lat: pos.lat, lon: pos.lon, variedad: f.variedad,
        ...(f.fecha_siembra ? { fecha_siembra: f.fecha_siembra } : {}) });
      alCerrar(true);
    } catch (err) { setError(err instanceof ApiError ? err.message : 'No se pudo guardar.'); }
    finally { setGuardando(false); }
  };

  return (
    <form onSubmit={guardar} className="hoja grid gap-5 p-5 lg:grid-cols-[340px_1fr]">
      <div className="space-y-3">
        <h2>Registrar chacra</h2>
        <label className="block"><span className="font-rotulo font-medium">Productor</span>
          <select className="campo mt-1" value={f.agricultor_id} onChange={(e) => setF({ ...f, agricultor_id: +e.target.value })}>
            {productores.map((p) => <option key={p.id} value={p.id}>{p.nombre} ({p.telefono})</option>)}
          </select></label>
        <p className="text-[13px] text-puna">¿No está en la lista? <Link className="text-glaciar hover:underline" href="/productores">Regístralo primero</Link>.</p>
        <label className="block"><span className="font-rotulo font-medium">Nombre de la chacra</span>
          <input className="campo mt-1" required minLength={2} maxLength={80} value={f.nombre} onChange={(e) => setF({ ...f, nombre: e.target.value })} placeholder="Por ejemplo, Chacra de abajo" /></label>
        <label className="block"><span className="font-rotulo font-medium">Variedad sembrada</span>
          <select className="campo mt-1" value={f.variedad} onChange={(e) => setF({ ...f, variedad: e.target.value })}>
            {Object.entries(VARIEDADES).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select></label>
        <label className="block"><span className="font-rotulo font-medium">Fecha de siembra (opcional)</span>
          <input type="date" className="campo mt-1" value={f.fecha_siembra} onChange={(e) => setF({ ...f, fecha_siembra: e.target.value })} /></label>
        <p className="dato text-[14px]">{pos.lat != null ? `Ubicación: ${pos.lat}, ${pos.lon}` : 'Haz clic en el mapa para ubicar la chacra.'}</p>
        {error && <Err texto={error} />}
        <div className="flex gap-2 pt-1">
          <button type="submit" className="boton-tinta" disabled={guardando || !productores.length}>{guardando ? 'Guardando' : 'Guardar chacra'}</button>
          <button type="button" className="boton-linea" onClick={() => alCerrar(false)}>Cancelar</button>
        </div>
        <Nota>Al guardar, el sistema asigna la celda de 3 km, la altitud y el caserío más cercano, y calcula su riesgo con la última corrida.</Nota>
      </div>
      <Mapa meta={meta} capa={null} elegir={elegir} className="h-[440px]" />
    </form>
  );
}
