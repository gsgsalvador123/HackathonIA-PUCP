'use client';

import dynamic from 'next/dynamic';
import Link from 'next/link';
import { useEffect, useState } from 'react';
import { api, type Meta } from '@/lib/api';
import { Cargando, NivelTag, Nota } from '@/components/ui';

const Mapa = dynamic(() => import('@/components/Mapa'), { ssr: false, loading: () => <Cargando texto="Cargando el mapa" /> });

type Reporte = Awaited<ReturnType<typeof api.reportes>>[number];
type Visita = Awaited<ReturnType<typeof api.visitas>>[number];
const ESTADO: Record<string, string> = { pendiente: 'Por revisar', confirmado: 'Rancha confirmada', descartado: 'Descartado' };

export default function Reportes() {
  const [meta, setMeta] = useState<Meta | null>(null);
  const [reportes, setReportes] = useState<Reporte[]>([]);
  const [visitas, setVisitas] = useState<Visita[]>([]);
  const [geo, setGeo] = useState<GeoJSON.FeatureCollection | null>(null);
  const [msg, setMsg] = useState('');
  const cargar = () => Promise.all([api.meta(), api.reportes(), api.visitas(), api.reportesGeo()])
    .then(([m, r, v, g]) => { setMeta(m); setReportes(r); setVisitas(v); setGeo(g); });
  useEffect(() => { cargar(); }, []);

  const validar = async (id: number, estado: 'confirmado' | 'descartado') => {
    const r = await api.validar(id, estado);
    setMsg(estado === 'confirmado'
      ? `Reporte ${id} confirmado. Se avisó a ${r.alertas_vecinales.length} chacra(s) a favor del viento.`
      : `Reporte ${id} descartado.`);
    cargar();
  };

  if (!meta) return <Cargando />;
  const pendientes = reportes.filter((r) => r.estado === 'pendiente');
  return (
    <div className="space-y-5">
      <div>
        <h1>Reportes de campo</h1>
        <p className="text-puna">Lo que reportan los agricultores por WhatsApp y las chacras que conviene visitar.</p>
      </div>
      {msg && <p className="rounded border border-glaciar/30 bg-glaciar-claro px-3 py-2 text-[14px] text-glaciar-oscuro" role="status">{msg}</p>}
      <div className="grid gap-5 xl:grid-cols-[1fr_440px]">
        <section className="space-y-2">
          <Mapa meta={meta} capa={null} geo={geo} parcelas={visitas} className="h-[520px]" onSelect={(id) => { window.location.href = `/chacras/${id}`; }} />
          <p className="text-[13px] text-puna">Círculos: reportes (ocre, por revisar; rojo, confirmados). Líneas rojas: alertas enviadas a las chacras a favor del viento.</p>
        </section>
        <aside className="space-y-4">
          <section className="hoja p-4">
            <h2>Por revisar <span className="dato text-puna">{pendientes.length}</span></h2>
            {pendientes.length === 0 && <p className="mt-2 text-[14px] text-puna">No hay reportes pendientes. Cuando un agricultor responde «2» y envía una foto, aparece aquí.</p>}
            <ul className="mt-2 divide-y divide-puna-linea">
              {pendientes.map((r) => (
                <li key={r.id} className="py-3">
                  <p className="font-medium">Reporte {r.id}: posible rancha {r.foto ? 'con foto' : 'sin foto'}</p>
                  <p className="text-[13px] text-puna">{new Date(r.creado).toLocaleString('es-PE', { timeZone: 'America/Lima' })}{r.parcela_id ? <>, <Link className="text-glaciar hover:underline" href={`/chacras/${r.parcela_id}`}>ver chacra</Link></> : null}</p>
                  <div className="mt-2 flex gap-2">
                    <button className="boton-tinta !py-1.5 text-sm" onClick={() => validar(r.id, 'confirmado')}>Confirmar rancha</button>
                    <button className="boton-linea !py-1.5 text-sm" onClick={() => validar(r.id, 'descartado')}>Descartar</button>
                  </div>
                </li>
              ))}
            </ul>
          </section>
          <section className="hoja">
            <h2 className="border-b border-puna-linea px-4 py-3 text-[16px]">Visitas sugeridas para mañana</h2>
            <ol className="divide-y divide-puna-linea">
              {visitas.slice(0, 8).map((v, k) => (
                <li key={v.id} className="flex items-center gap-3 px-4 py-2.5">
                  <span className="dato w-5 text-puna">{k + 1}</span>
                  <div className="min-w-0 flex-1">
                    <Link href={`/chacras/${v.id}`} className="topo hover:underline">{v.nombre}</Link>
                    <p className="text-[12px] text-puna">{v.distancia_km} km de Huaraz{v.reportes_pendientes ? `, ${v.reportes_pendientes} reporte(s)` : ''}</p>
                  </div>
                  <NivelTag nivel={v.nivel} corto />
                </li>
              ))}
            </ol>
          </section>
        </aside>
      </div>
      <section className="hoja overflow-x-auto">
        <h2 className="border-b border-puna-linea px-4 py-3 text-[16px]">Todos los reportes</h2>
        <table className="tabla">
          <thead><tr><th>Reporte</th><th>Fecha</th><th>Tipo</th><th>Foto</th><th>Estado</th></tr></thead>
          <tbody>{reportes.map((r) => (
            <tr key={r.id}><td className="dato">{r.id}</td><td>{new Date(r.creado).toLocaleString('es-PE', { timeZone: 'America/Lima' })}</td>
              <td>{r.tipo}</td><td>{r.foto ? 'Sí' : 'No'}</td><td>{ESTADO[r.estado] ?? r.estado}</td></tr>))}
            {reportes.length === 0 && <tr><td colSpan={5} className="py-6 text-center text-puna">Aún no hay reportes.</td></tr>}</tbody>
        </table>
      </section>
      <Nota>La alerta vecinal es una heurística: usa el viento medio del modelo en las 36 h siguientes, un radio de 5 km y un sector de ±45° a favor del viento. No es un modelo epidemiológico validado.</Nota>
    </div>
  );
}
