'use client';

import { useEffect, useState } from 'react';
import { api, ApiError } from '@/lib/api';

// Operación del sistema (solo superadmin/admin): nueva corrida del modelo y envío de alertas.
export default function Operacion({ alTerminar }: { alTerminar: () => void }) {
  const [rol, setRol] = useState<string | null>(null);
  const [ocupado, setOcupado] = useState<string | null>(null);
  const [msg, setMsg] = useState('');
  const [fecha, setFecha] = useState('2026-02-01');

  useEffect(() => { api.me().then((m) => setRol(m.rol)).catch(() => null); }, []);
  if (rol !== 'admin' && rol !== 'superadmin') return null;

  const hacer = async (clave: string, f: () => Promise<string>) => {
    setOcupado(clave); setMsg('');
    try { setMsg(await f()); alTerminar(); }
    catch (e) { setMsg(e instanceof ApiError ? e.message : 'Error de conexión'); }
    finally { setOcupado(null); }
  };

  return (
    <section className="tarjeta flex flex-wrap items-center gap-3 p-4">
      <div className="mr-auto">
        <p className="text-sm font-medium">Operación</p>
        <p className="text-xs text-stone-500">Corre el modelo con el GFS de hoy o de una fecha pasada (≈3 min, en segundo plano) o vuelve al episodio de demostración.</p>
      </div>
      <button className="btn-sec" disabled={!!ocupado}
        onClick={() => hacer('actual', async () => {
          const antes = (await api.corridas())[0]?.id ?? 0;
          const r = await api.nuevaCorrida('actual');
          if (!r.en_proceso) return r.nota;
          for (let k = 0; k < 40; k++) {                 // espera hasta ~7 min consultando cada 10 s
            await new Promise((ok) => setTimeout(ok, 10000));
            const c = (await api.corridas())[0];
            if (c && c.id > antes) return c.nota;
          }
          return 'La corrida sigue en proceso; recarga en unos minutos.';
        })}>
        {ocupado === 'actual' ? 'Corriendo el modelo…' : 'Pronóstico de hoy'}
      </button>
      <div className="flex items-center gap-2">
        <input type="date" value={fecha} max={new Date().toISOString().slice(0, 10)} onChange={(e) => setFecha(e.target.value)}
          className="rounded-xl border-0 px-3 py-2 text-sm ring-1 ring-stone-200 focus:ring-2 focus:ring-chacra-500" aria-label="Fecha pasada" />
        <button className="btn-sec" disabled={!!ocupado || !fecha}
          onClick={() => hacer('historico', async () => {
            const fin = new Date(fecha + 'T00:00:00'); fin.setDate(fin.getDate() + 6);
            const antes = (await api.corridas())[0]?.id ?? 0;
            const r = await api.nuevaCorrida('historico', fecha, fin.toISOString().slice(0, 10));
            for (let k = 0; k < 40 && r.en_proceso; k++) {
              await new Promise((ok) => setTimeout(ok, 10000));
              const c = (await api.corridas())[0];
              if (c && c.id > antes) return c.nota;
            }
            return r.nota;
          })}>
          {ocupado === 'historico' ? 'Corriendo…' : 'Fecha pasada (7 días)'}
        </button>
      </div>
      <button className="btn-sec" disabled={!!ocupado}
        onClick={() => hacer('demo', async () => (await api.nuevaCorrida('demo')).nota)}>
        {ocupado === 'demo' ? 'Cargando…' : 'Episodio de demo'}
      </button>
      <button className="btn-primario" disabled={!!ocupado}
        onClick={() => hacer('alertas', async () => `Alertas enviadas: ${(await api.enviarAlertas(true)).enviadas}`)}>
        {ocupado === 'alertas' ? 'Enviando…' : 'Enviar alertas'}
      </button>
      {msg && <p className="w-full text-xs text-chacra-800">{msg}</p>}
    </section>
  );
}
