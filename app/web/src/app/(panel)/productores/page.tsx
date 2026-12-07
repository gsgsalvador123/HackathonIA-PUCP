'use client';

import Link from 'next/link';
import { useEffect, useMemo, useState } from 'react';
import { api, ApiError, VARIEDADES, type Productor } from '@/lib/api';
import { Cargando, Error as Err, Nota } from '@/components/ui';

export default function Productores() {
  const [lista, setLista] = useState<Productor[] | null>(null);
  const [q, setQ] = useState('');
  const [nuevo, setNuevo] = useState(false);
  const cargar = () => api.productores().then(setLista);
  useEffect(() => { cargar(); }, []);
  const filtrados = useMemo(() => (lista ?? []).filter((p) => p.nombre.toLowerCase().includes(q.trim().toLowerCase())), [lista, q]);

  const alternar = async (p: Productor) => { await api.editarProductor(p.id, { activo: !p.activo }); cargar(); };

  if (!lista) return <Cargando />;
  const activos = lista.filter((p) => p.activo).length;
  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end gap-3">
        <div className="mr-auto">
          <h1>Productores</h1>
          <p className="text-puna">{activos} reciben alertas de {lista.length} registrados. El teléfono se guarda cifrado; aquí solo se ven los últimos dígitos.</p>
        </div>
        <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Buscar por nombre" className="campo max-w-xs" aria-label="Buscar" />
        <button className="boton-tinta" onClick={() => setNuevo(!nuevo)}>{nuevo ? 'Cerrar' : 'Registrar productor'}</button>
      </div>
      {nuevo && <NuevoProductor alGuardar={() => { setNuevo(false); cargar(); }} />}
      <div className="hoja overflow-x-auto">
        <table className="tabla">
          <thead><tr><th>Productor</th><th>Teléfono</th><th>Idioma</th><th>Chacras</th><th>Registro</th><th>Estado</th><th /></tr></thead>
          <tbody>
            {filtrados.map((p) => (
              <tr key={p.id} className={p.activo ? '' : 'opacity-60'}>
                <td className="font-medium">{p.nombre}</td>
                <td className="dato">{p.telefono}</td>
                <td>{p.idioma === 'qu' ? 'Runasimi' : 'Castellano'}</td>
                <td>{p.parcelas.length ? p.parcelas.map((c) => (
                  <Link key={c.id} href={`/chacras/${c.id}`} className="topo mr-3 whitespace-nowrap hover:underline">{c.nombre}
                    <span className="not-italic text-[12px] text-puna"> {VARIEDADES[c.variedad]}, {c.altitud} m</span></Link>))
                  : <Link href="/chacras" className="text-[13px] text-glaciar hover:underline">Agregar chacra</Link>}</td>
                <td className="text-[13px] text-puna">{p.registrado.slice(0, 10)}<br />{p.consentimiento ? 'con consentimiento' : 'sin consentimiento'}</td>
                <td>{p.activo ? (p.estado_bot === 'activo' ? 'Recibe alertas' : 'Registrándose') : 'Dado de baja'}</td>
                <td className="text-right"><button className="text-[13px] text-glaciar hover:underline" onClick={() => alternar(p)}>{p.activo ? 'Pausar alertas' : 'Reactivar'}</button></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <Nota>Los productores también se registran solos por WhatsApp. Quien escribe BAJA deja de recibir alertas y se borran su nombre y su ubicación exacta.</Nota>
    </div>
  );
}

function NuevoProductor({ alGuardar }: { alGuardar: () => void }) {
  const [f, setF] = useState({ nombre: '', telefono: '', idioma: 'es', consentimiento: false });
  const [error, setError] = useState('');
  const guardar = async (e: React.FormEvent) => {
    e.preventDefault(); setError('');
    try { await api.crearProductor(f); alGuardar(); }
    catch (err) { setError(err instanceof ApiError ? err.message : 'No se pudo registrar.'); }
  };
  return (
    <form onSubmit={guardar} className="hoja grid max-w-3xl gap-3 p-5 sm:grid-cols-2">
      <h2 className="sm:col-span-2">Registrar productor</h2>
      <label className="block"><span className="font-rotulo font-medium">Nombre completo</span>
        <input className="campo mt-1" required minLength={2} maxLength={120} value={f.nombre} onChange={(e) => setF({ ...f, nombre: e.target.value })} /></label>
      <label className="block"><span className="font-rotulo font-medium">Celular con WhatsApp</span>
        <input className="campo mt-1" required inputMode="tel" placeholder="987 654 321" value={f.telefono} onChange={(e) => setF({ ...f, telefono: e.target.value })} /></label>
      <label className="block"><span className="font-rotulo font-medium">Idioma de los mensajes</span>
        <select className="campo mt-1" value={f.idioma} onChange={(e) => setF({ ...f, idioma: e.target.value })}>
          <option value="es">Castellano</option><option value="qu">Runasimi (quechua de Áncash)</option></select></label>
      <label className="flex items-start gap-2 self-end text-[14px] sm:col-span-2">
        <input type="checkbox" className="mt-1 accent-curva" checked={f.consentimiento} onChange={(e) => setF({ ...f, consentimiento: e.target.checked })} />
        El productor aceptó que guardemos su número y la ubicación de su chacra para enviarle alertas (Ley 29733). Puede darse de baja cuando quiera.
      </label>
      {error && <div className="sm:col-span-2"><Err texto={error} /></div>}
      <div className="sm:col-span-2"><button className="boton-tinta" disabled={!f.consentimiento}>Registrar</button></div>
    </form>
  );
}
