'use client';

import { useEffect, useState } from 'react';
import { api, ApiError } from '@/lib/api';

// Operación del sistema (solo superadmin/admin): nueva corrida del modelo y envío de alertas.
export default function Operacion({ alTerminar }: { alTerminar: () => void }) {
  const [rol, setRol] = useState<string | null>(null);
  const [ocupado, setOcupado] = useState<string | null>(null);
  const [msg, setMsg] = useState('');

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
        <p className="text-xs text-stone-500">Corre el modelo con el GFS de hoy (≈2 min) o vuelve al episodio de demostración.</p>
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
