'use client';

import Link from 'next/link';
import { useEffect, useState } from 'react';
import { api } from '@/lib/api';
import { Aviso, Cargando, NivelBadge } from '@/components/ui';

type Visita = Awaited<ReturnType<typeof api.visitas>>[number];
type Reporte = Awaited<ReturnType<typeof api.reportes>>[number];

export default function Tecnico() {
  const [visitas, setVisitas] = useState<Visita[] | null>(null);
  const [reportes, setReportes] = useState<Reporte[]>([]);
  const [msg, setMsg] = useState('');

  const cargar = () => Promise.all([api.visitas(), api.reportes()]).then(([v, r]) => { setVisitas(v); setReportes(r); });
  useEffect(() => { cargar(); }, []);

  const validar = async (id: number, estado: 'confirmado' | 'descartado') => {
    const r = await api.validar(id, estado);
    setMsg(estado === 'confirmado'
      ? `Reporte confirmado. Alerta vecinal enviada a ${r.alertas_vecinales.length} chacra(s) a sotavento.`
      : 'Reporte descartado.');
    cargar();
  };

  if (!visitas) return <Cargando />;
  const pendientes = reportes.filter((r) => r.estado === 'pendiente');

  return (
    <div className="space-y-6">
      <div>
        <p className="etiqueta">Técnico de campo</p>
        <h1 className="mt-1 text-2xl font-semibold tracking-tight">Chacras para visitar mañana</h1>
        <p className="mt-1 text-sm text-stone-500">Prioridad = nivel de riesgo × reportes pendientes × cercanía a la base (Huaraz).</p>
      </div>
      {msg && <p className="rounded-xl bg-chacra-50 px-4 py-2 text-sm text-chacra-800 ring-1 ring-chacra-200">{msg}</p>}
      <div className="grid gap-6 xl:grid-cols-[1fr_360px]">
        <section className="tarjeta overflow-hidden">
          <table className="w-full text-sm">
            <thead className="bg-stone-50 text-left text-xs uppercase tracking-wide text-stone-500">
              <tr><th className="px-4 py-3">#</th><th className="px-4 py-3">Chacra</th><th className="px-4 py-3">Riesgo</th>
                <th className="hidden px-4 py-3 md:table-cell">Reportes</th><th className="hidden px-4 py-3 md:table-cell">Distancia</th></tr>
            </thead>
            <tbody className="divide-y divide-stone-100">
              {visitas.map((v, k) => (
                <tr key={v.id} className="hover:bg-stone-50">
                  <td className="px-4 py-3 tabular-nums text-stone-400">{k + 1}</td>
                  <td className="px-4 py-3"><Link href={`/parcelas/${v.id}`} className="font-medium hover:underline">{v.nombre}</Link>
                    <p className="text-xs text-stone-500">{v.agricultor} · {v.altitud} m</p></td>
                  <td className="px-4 py-3"><NivelBadge nivel={v.nivel} peq /></td>
                  <td className="hidden px-4 py-3 tabular-nums md:table-cell">{v.reportes_pendientes}</td>
                  <td className="hidden px-4 py-3 tabular-nums md:table-cell">{v.distancia_km} km</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
        <section className="tarjeta p-4">
          <h2 className="font-semibold">Reportes por validar</h2>
          <p className="text-xs text-stone-500">Fotos y avisos enviados por los agricultores</p>
          {pendientes.length === 0 && <p className="mt-4 text-sm text-stone-500">No hay reportes pendientes. Prueba enviar "2" y una foto desde el simulador.</p>}
          <ul className="mt-3 space-y-3">
            {pendientes.map((r) => (
              <li key={r.id} className="rounded-xl bg-stone-50 p-3 ring-1 ring-stone-200">
                <p className="text-sm font-medium">Reporte #{r.id} · {r.tipo}</p>
                <p className="text-xs text-stone-500">{new Date(r.creado).toLocaleString('es-PE', { timeZone: 'America/Lima' })} · {r.foto ? 'con foto' : 'sin foto'}</p>
                <div className="mt-2 flex gap-2">
                  <button onClick={() => validar(r.id, 'confirmado')} className="btn-primario !px-3 !py-1.5 text-xs">Confirmar rancha</button>
                  <button onClick={() => validar(r.id, 'descartado')} className="btn-sec !px-3 !py-1.5 text-xs">Descartar</button>
                </div>
              </li>
            ))}
          </ul>
          <div className="mt-4"><Aviso>Al confirmar, se avisa a las chacras a sotavento según el viento del modelo (heurística, no un modelo epidemiológico validado).</Aviso></div>
        </section>
      </div>
    </div>
  );
}
