'use client';

import Link from 'next/link';
import { useEffect, useState } from 'react';
import { api, type Resumen } from '@/lib/api';
import { Cargando, Hero, NivelTag } from '@/components/ui';

const ICONO_PEND: Record<string, { fondo: string; trazo: string; d: string }> = {
  fotos: { fondo: 'bg-alto-claro', trazo: 'text-alto', d: 'M4 7h3l2-2h6l2 2h3v12H4zM12 16a3 3 0 1 0 0-6 3 3 0 0 0 0 6z' },
  helada: { fondo: 'bg-helada-claro', trazo: 'text-helada', d: 'M12 3v18M4.2 7.5l15.6 9M4.2 16.5l15.6-9' },
  visitas: { fondo: 'bg-glaciar-claro', trazo: 'text-curva', d: 'M4 5h16v15H4zM4 10h16M9 3v4M15 3v4' },
};

function saludo() {
  const h = Number(new Date().toLocaleString('en-US', { timeZone: 'America/Lima', hour: 'numeric', hour12: false }));
  return h < 12 ? 'Buenos días' : h < 19 ? 'Buenas tardes' : 'Buenas noches';
}

export default function ResumenPagina() {
  const [r, setR] = useState<Resumen | null>(null);
  const [me, setMe] = useState<{ nombre: string } | null>(null);
  useEffect(() => { api.resumen().then(setR); api.me().then(setMe).catch(() => null); }, []);
  if (!r) return <Cargando />;

  const nombre = (me?.nombre ?? '').replace('Ing. ', '').split(' ')[0];
  const fecha = new Date().toLocaleDateString('es-PE', { timeZone: 'America/Lima', weekday: 'long', day: 'numeric', month: 'long' });
  const total = r.pendientes.length + (r.bot.pidieron_hablar ? 1 : 0);
  const max = Math.max(1, ...r.dias.map((d) => d.ALTO + d.MEDIO + d.BAJO));
  const primera = r.pendientes[0];

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end gap-3">
        <div className="mr-auto">
          <h1>{saludo()}{nombre ? `, ${nombre}` : ''}</h1>
          <p className="mt-1 text-puna first-letter:uppercase">{fecha}{r.corrida_lima ? ` · corrida del modelo de las ${r.corrida_lima}` : ''}</p>
        </div>
      </div>

      <Hero cifra={total} titulo={total === 1 ? 'cosa para hacer hoy' : 'cosas para hacer hoy'}
        texto={total ? 'Lo urgente primero: los agricultores esperan tu respuesta y la helada se avisa en la tarde.' : 'No hay pendientes. El bot avisará si cambia el riesgo.'}>
        {primera && <Link href={primera.href} className="boton-lima">{primera.tipo === 'fotos' ? 'Empezar por las fotos' : primera.accion} →</Link>}
      </Hero>

      <div className="grid gap-5 xl:grid-cols-[1.25fr_1fr]">
        <section className="hoja p-5">
          <h2>Pendientes de hoy</h2>
          <p className="text-[13px] text-puna">Ordenados por urgencia</p>
          <ul className="mt-3 divide-y divide-puna-linea">
            {r.bot.pidieron_hablar > 0 && (
              <li className="flex items-center gap-3 py-3">
                <span className="relative flex h-10 w-10 shrink-0 items-center justify-center rounded bg-alto-claro text-alto">
                  <span className="absolute -right-0.5 -top-0.5 h-3 w-3 rounded-full border-2 border-papel bg-alto" />☎
                </span>
                <div className="min-w-0 flex-1">
                  <p className="font-semibold">{r.bot.pidieron_hablar} {r.bot.pidieron_hablar === 1 ? 'persona pidió' : 'personas pidieron'} hablar contigo</p>
                  <p className="text-[13px] text-puna">Por WhatsApp, hoy</p>
                </div>
                <Link href="/chacras" className="boton-linea">Ver</Link>
              </li>
            )}
            {r.pendientes.map((p) => {
              const ic = ICONO_PEND[p.tipo];
              return (
                <li key={p.tipo} className="flex items-center gap-3 py-3">
                  <span className={`flex h-10 w-10 shrink-0 items-center justify-center rounded ${ic.fondo} ${ic.trazo}`}>
                    <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" aria-hidden="true"><path d={ic.d} /></svg>
                  </span>
                  <div className="min-w-0 flex-1">
                    <p className="font-semibold">{p.titulo}</p>
                    <p className="truncate text-[13px] text-puna">{p.texto}</p>
                  </div>
                  <Link href={p.href} className="boton-linea">{p.accion}</Link>
                </li>
              );
            })}
            {total === 0 && <li className="py-6 text-center text-puna">Todo al día.</li>}
          </ul>
        </section>

        <section className="hoja p-5">
          <div className="flex items-baseline gap-2">
            <h2 className="mr-auto">Riesgo de rancha · próximos 3 días</h2>
            <Link href="/chacras" className="text-[13px] font-semibold text-glaciar hover:underline">Ver chacras</Link>
          </div>
          <div className="mt-4 flex h-[190px] items-end justify-around gap-4">
            {r.dias.map((d) => {
              const seg = (n: number, cls: string, txt: string) => n > 0 && (
                <div className={`flex items-center justify-center text-[13px] font-bold ${cls}`} style={{ height: `${(150 * n) / max}px`, minHeight: 20 }}>{n}<span className="sr-only"> {txt}</span></div>);
              return (
                <div key={d.etiqueta} className="flex w-full max-w-[90px] flex-col items-center gap-2">
                  <div className="flex w-full flex-col overflow-hidden rounded-[10px]">
                    {seg(d.ALTO, 'bg-alto text-white', 'en ALTO')}{seg(d.MEDIO, 'bg-medio text-white', 'en MEDIO')}{seg(d.BAJO, 'bg-bajo text-white', 'en BAJO')}
                  </div>
                  <span className="text-[13px] font-semibold">{d.etiqueta}</span>
                </div>
              );
            })}
          </div>
          <div className="mt-3 flex flex-wrap gap-3 text-[12.5px] font-semibold">
            <span className="text-alto">▲ ALTO</span><span className="text-medio">● MEDIO</span><span className="text-bajo">✓ BAJO</span>
          </div>
          <p className="mt-2 text-[13px] text-puna">{r.frase}</p>
        </section>
      </div>

      <div className="grid gap-5 xl:grid-cols-[1.25fr_1fr]">
        <section className="hoja p-5">
          <div className="flex items-baseline gap-2">
            <h2 className="mr-auto">Visitas de mañana · {r.visitas.length}</h2>
            <Link href="/chacras" className="text-[13px] font-semibold text-glaciar hover:underline">Planificar</Link>
          </div>
          <p className="text-[13px] text-puna">Ruta sugerida por prioridad</p>
          <ol className="mt-3 space-y-2">
            {r.visitas.map((v, k) => (
              <li key={v.id} className="flex items-center gap-3 rounded border border-puna-linea px-3 py-2.5">
                <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-curva text-[13px] font-bold text-nieve">{k + 1}</span>
                <div className="min-w-0 flex-1">
                  <Link href={`/chacras/${v.id}`} className="font-semibold hover:underline">{v.agricultor.replace(' (ficticio)', '')}</Link>
                  <p className="truncate text-[13px] text-puna">{v.caserio} · {v.motivos.join(' · ')}</p>
                </div>
                <NivelTag nivel={v.nivel} corto />
              </li>
            ))}
            {r.visitas.length === 0 && <li className="py-4 text-center text-puna">No hay visitas sugeridas.</li>}
          </ol>
        </section>

        <section className="hoja p-5">
          <div className="flex items-baseline gap-2">
            <h2 className="mr-auto">Lo que hizo el bot hoy</h2>
            <Link href="/simulador" className="text-[13px] font-semibold text-glaciar hover:underline">Ver mensajes</Link>
          </div>
          <div className="mt-3 grid grid-cols-2 gap-3">
            <div><p className="font-rotulo text-[30px] font-bold leading-none">{r.bot.alertas}</p><p className="text-[13px] text-puna">alertas enviadas</p></div>
            <div><p className="font-rotulo text-[30px] font-bold leading-none">{r.bot.pidieron_hablar}</p><p className="text-[13px] text-puna">pidieron hablar contigo</p></div>
          </div>
          <ul className="mt-4 space-y-2 text-[14px]">
            {r.bot.eventos.map((e, i) => (
              <li key={i} className="flex items-center gap-2">
                <span className={`h-2 w-2 shrink-0 rounded-full ${e.urgente ? 'bg-alto' : 'bg-puna-clara'}`} aria-hidden="true" />
                <span className={`min-w-0 flex-1 truncate ${e.urgente ? 'font-semibold' : ''}`}>{e.texto}</span>
                <span className="dato text-[12px] text-puna">{e.t}</span>
              </li>
            ))}
            {r.bot.eventos.length === 0 && <li className="text-puna">Hoy todavía no hubo movimiento.</li>}
          </ul>
        </section>
      </div>
    </div>
  );
}
