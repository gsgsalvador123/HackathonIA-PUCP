'use client';

import { useEffect, useState } from 'react';
import { api, type CorridaHist } from '@/lib/api';
import { BarraNiveles, Cargando, Nota } from '@/components/ui';

const FUENTE: Record<string, string> = { actual: 'Pronóstico del día', historico: 'Fechas pasadas', demo: 'Demo (lluvias de enero)', cache: 'Respaldo en caché' };

export default function Historial() {
  const [h, setH] = useState<CorridaHist[] | null>(null);
  useEffect(() => { api.historial().then(setH); }, []);
  if (!h) return <Cargando />;
  return (
    <div className="space-y-5">
      <div>
        <h1>Historial de corridas</h1>
        <p className="text-puna">Cada corrida baja el pronóstico global, lo pasa por el modelo y recalcula el riesgo de todas las chacras.</p>
      </div>
      <div className="hoja overflow-x-auto">
        <table className="tabla">
          <thead><tr><th>Corrida</th><th>Fuente</th><th>Periodo</th><th className="w-[30%]">Con el modelo (3 km)</th><th className="w-[22%]">Sin modelo (27 km)</th><th className="text-right">Heladas</th></tr></thead>
          <tbody>
            {h.map((c) => (
              <tr key={c.id}>
                <td><span className="dato">{c.id}</span><p className="text-[12px] text-puna">{c.creado}</p></td>
                <td>{FUENTE[c.fuente] ?? c.fuente}<p className="text-[12px] text-puna">{c.nota}</p></td>
                <td className="dato whitespace-nowrap">{c.desde} a {c.hasta}<p className="text-[12px] text-puna">ref. {c.referencia}</p></td>
                <td><BarraNiveles n={c.niveles} />
                  <p className="dato mt-1 text-[12px] text-puna">{c.niveles.APLICAR} aplicar, {c.niveles.VIGILAR} vigilar, {c.niveles['NO HACE FALTA']} sin riesgo</p></td>
                <td><BarraNiveles n={c.niveles_sin_modelo} alto={6} />
                  <p className="dato mt-1 text-[12px] text-puna">{c.niveles_sin_modelo.APLICAR} / {c.niveles_sin_modelo.VIGILAR} / {c.niveles_sin_modelo['NO HACE FALTA']}</p></td>
                <td className="dato text-right">{c.heladas}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <Nota>La columna «sin modelo» aplica las mismas reglas al pronóstico global de 27 km. La diferencia entre ambas es el aporte del modelo de downscaling.</Nota>
    </div>
  );
}
