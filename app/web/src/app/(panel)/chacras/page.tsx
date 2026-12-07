'use client';

import dynamic from 'next/dynamic';
import Link from 'next/link';
import { useEffect, useMemo, useState } from 'react';
import { api, ApiError, NIVEL_UI, VARIEDADES, type Meta, type Nivel, type Parcela, type Productor } from '@/lib/api';
import { Cargando, Error as Err, NivelTag, Nota } from '@/components/ui';

const Mapa = dynamic(() => import('@/components/Mapa'), { ssr: false, loading: () => <Cargando texto="Cargando el mapa" /> });

const FILTROS: { id: 'todas' | Nivel; label: string }[] = [
  { id: 'todas', label: 'Todas' }, { id: 'APLICAR', label: 'Aplicar' }, { id: 'VIGILAR', label: 'Vigilar' }, { id: 'NO HACE FALTA', label: 'Sin riesgo' }];

export default function Chacras() {
  const [parcelas, setParcelas] = useState<Parcela[] | null>(null);
  const [meta, setMeta] = useState<Meta | null>(null);
  const [filtro, setFiltro] = useState<'todas' | Nivel>('todas');
  const [q, setQ] = useState('');
  const [nueva, setNueva] = useState(false);
  const cargar = () => Promise.all([api.parcelas(), api.meta()]).then(([p, m]) => { setParcelas(p); setMeta(m); });
  useEffect(() => { cargar(); }, []);

  const lista = useMemo(() => (parcelas ?? []).filter((p) =>
    (filtro === 'todas' || p.nivel === filtro)
    && `${p.nombre} ${p.agricultor} ${p.caserio ?? ''}`.toLowerCase().includes(q.trim().toLowerCase())), [parcelas, filtro, q]);

  if (!parcelas || !meta) return <Cargando />;
  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end gap-3">
        <div className="mr-auto">
          <h1>Chacras</h1>
          <p className="text-puna">{parcelas.length} chacras registradas. El riesgo es de la última corrida ({meta.referencia_lima}).</p>
        </div>
        <a href="/api/export/chacras.csv" className="boton-linea">Descargar CSV</a>
        <a href="/api/export/aplicaciones.csv" className="boton-linea">Bitácora de aplicaciones</a>
        <button className="boton-tinta" onClick={() => setNueva(true)}>Registrar chacra</button>
      </div>

      {nueva && <NuevaChacra meta={meta} alCerrar={(ok) => { setNueva(false); if (ok) cargar(); }} />}

      <div className="flex flex-wrap items-center gap-3">
        <div className="inline-flex rounded border border-puna-linea bg-papel p-0.5">
          {FILTROS.map((f) => {
            const n = f.id === 'todas' ? parcelas.length : parcelas.filter((p) => p.nivel === f.id).length;
            return (
              <button key={f.id} onClick={() => setFiltro(f.id)} aria-pressed={filtro === f.id}
                className={`rounded-[3px] px-3 py-1.5 font-rotulo text-[15px] ${filtro === f.id ? 'bg-curva text-nieve font-semibold' : 'text-puna hover:text-tinta'}`}>
                {f.label} <span className="dato opacity-70">{n}</span>
              </button>
            );
          })}
        </div>
        <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Buscar por chacra, productor o caserío" className="campo max-w-xs" aria-label="Buscar" />
      </div>

      <div className="grid gap-5 xl:grid-cols-[1fr_480px]">
        <div className="hoja overflow-x-auto">
          <table className="tabla">
            <thead><tr><th>Chacra</th><th>Productor</th><th>Altitud</th><th>Variedad</th><th>Riesgo de rancha</th><th className="text-right">Unidades</th><th>Sin modelo</th></tr></thead>
            <tbody>
              {lista.map((p) => (
                <tr key={p.id}>
                  <td><Link href={`/chacras/${p.id}`} className="topo text-[16px] hover:underline">{p.nombre}</Link>
                    <p className="text-[13px] text-puna">{p.caserio}, {p.distrito}</p></td>
                  <td>{p.agricultor}<p className="text-[13px] text-puna">{p.idioma === 'qu' ? 'Runasimi' : 'Castellano'}</p></td>
                  <td className="dato">{p.altitud} m</td>
                  <td>{VARIEDADES[p.variedad] ?? p.variedad} <span className="text-puna">({p.clase})</span></td>
                  <td><NivelTag nivel={p.nivel} /></td>
                  <td className="dato text-right">{p.acumulado ?? 0}</td>
                  <td className="text-[13px] text-puna">{p.nivel_base ? NIVEL_UI[p.nivel_base].corto : '—'}</td>
                </tr>
              ))}
              {lista.length === 0 && <tr><td colSpan={7} className="py-8 text-center text-puna">Ninguna chacra coincide con el filtro.</td></tr>}
            </tbody>
          </table>
        </div>
        <Mapa meta={meta} capa={null} parcelas={lista} onSelect={(id) => { window.location.href = `/chacras/${id}`; }} className="h-[560px]" />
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
