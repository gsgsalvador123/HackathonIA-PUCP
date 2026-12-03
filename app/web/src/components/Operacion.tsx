'use client';

import { useEffect, useState } from 'react';
import { api, ApiError } from '@/lib/api';

/** Operación del sistema (coordinación): correr el modelo y enviar alertas. */
export default function Operacion({ alTerminar }: { alTerminar: () => void }) {
  const [rol, setRol] = useState<string | null>(null);
  const [ocupado, setOcupado] = useState<string | null>(null);
  const [msg, setMsg] = useState('');
  const [fecha, setFecha] = useState('2026-02-01');

  useEffect(() => { api.me().then((m) => setRol(m.rol)).catch(() => null); }, []);
  if (rol !== 'admin' && rol !== 'superadmin') return null;

  const esperarCorrida = async (antes: number, nota: string) => {
    for (let k = 0; k < 42; k++) {                       // consulta cada 10 s, hasta 7 min
      await new Promise((ok) => setTimeout(ok, 10000));
      const c = (await api.corridas())[0];
      if (c && c.id > antes) return c.nota;
    }
    return `${nota} Sigue en proceso; vuelve a cargar en unos minutos.`;
  };
  const hacer = async (clave: string, f: () => Promise<string>) => {
    setOcupado(clave); setMsg('');
    try { setMsg(await f()); alTerminar(); }
    catch (e) { setMsg(e instanceof ApiError ? e.message : 'No hubo conexión con el servidor.'); }
    finally { setOcupado(null); }
  };
  const correr = (modo: 'actual' | 'historico') => hacer(modo, async () => {
    const antes = (await api.corridas())[0]?.id ?? 0;
    const fin = new Date(fecha + 'T00:00:00'); fin.setDate(fin.getDate() + 6);
    const r = modo === 'actual' ? await api.nuevaCorrida('actual') : await api.nuevaCorrida('historico', fecha, fin.toISOString().slice(0, 10));
    return r.en_proceso ? esperarCorrida(antes, r.nota) : r.nota;
  });

  return (
    <section className="hoja flex flex-wrap items-center gap-2 px-4 py-3">
      <div className="mr-auto min-w-[220px]">
        <h2 className="text-[17px]">Operación</h2>
        <p className="text-[13px] text-puna">Corre el modelo con el pronóstico de hoy o con 7 días pasados (unos 3 minutos).</p>
      </div>
      <button className="boton-linea" disabled={!!ocupado} onClick={() => correr('actual')}>
        {ocupado === 'actual' ? 'Corriendo el modelo' : 'Pronóstico de hoy'}
      </button>
      <input type="date" value={fecha} max={new Date().toISOString().slice(0, 10)} onChange={(e) => setFecha(e.target.value)}
        className="campo !w-auto !py-1.5" aria-label="Inicio del periodo pasado" />
      <button className="boton-linea" disabled={!!ocupado || !fecha} onClick={() => correr('historico')}>
        {ocupado === 'historico' ? 'Corriendo el modelo' : 'Cargar esas fechas'}
      </button>
      <button className="boton-linea" disabled={!!ocupado} onClick={() => hacer('demo', async () => (await api.nuevaCorrida('demo')).nota)}>
        Volver a la demo
      </button>
      <button className="boton-tinta" disabled={!!ocupado}
        onClick={() => hacer('alertas', async () => `Alertas enviadas: ${(await api.enviarAlertas(true)).enviadas}.`)}>
        {ocupado === 'alertas' ? 'Enviando' : 'Enviar alertas'}
      </button>
      {msg && <p className="w-full text-[13px] text-glaciar-oscuro" role="status">{msg}</p>}
    </section>
  );
}
