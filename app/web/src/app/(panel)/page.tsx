'use client';

import dynamic from 'next/dynamic';
import Link from 'next/link';
import { useEffect, useMemo, useState } from 'react';
import { api, NIVEL_UI, type Escena, type Parcela, type Resumen } from '@/lib/api';
import { Cargando, Hero, NivelTag } from '@/components/ui';

const Relieve3D = dynamic(() => import('@/components/Relieve3D'), { ssr: false, loading: () => <Cargando texto="Cargando el relieve 3D" /> });
const CAPAS_3D = [{ id: 'riesgo', l: 'Rancha' }, { id: 't', l: 'Temperatura' }, { id: 'rh', l: 'Humedad' }] as const;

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
  const [escena, setEscena] = useState<Escena | null>(null);
  const [parcelas, setParcelas] = useState<Parcela[]>([]);
  const [capa, setCapa] = useState<(typeof CAPAS_3D)[number]['id']>('riesgo');
  useEffect(() => {
    api.resumen().then(setR); api.me().then(setMe).catch(() => null);
    api.escena().then(setEscena).catch(() => null); api.parcelas().then(setParcelas).catch(() => null);
  }, []);
  const marcas = useMemo(() => parcelas.map((p) => ({ lat: p.lat, lon: p.lon, color: p.nivel ? NIVEL_UI[p.nivel].hex : '#8290A8' })), [parcelas]);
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

      <div className="grid gap-5 xl:grid-cols-[minmax(0,1fr)_minmax(0,1.05fr)]">
        <div className="min-w-0 space-y-5">
          <Hero cifra={total} titulo={total === 1 ? 'cosa para hacer hoy' : 'cosas para hacer hoy'}
            texto={total ? 'Lo urgente primero: los agricultores esperan tu respuesta y la helada se avisa en la tarde.' : 'No hay pendientes. El bot avisará si cambia el riesgo.'}>
            {primera && <Link href={primera.href} className="boton-lima">{primera.tipo === 'fotos' ? 'Empezar por las fotos' : primera.accion} →</Link>}
          </Hero>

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

        </div>
        <section className="hoja relative min-w-0 overflow-hidden p-0">
          <div className="absolute left-4 top-4 z-10 flex flex-wrap items-center gap-2">
            <span className="rotulo-mono text-curva">El valle hoy · 3 km</span>
            <div className="flex max-w-full overflow-x-auto rounded border border-puna-linea bg-nieve/70 p-0.5 backdrop-blur">
              {CAPAS_3D.map((c) => (
                <button key={c.id} onClick={() => setCapa(c.id)} aria-pressed={capa === c.id}
                  className={`rounded-[4px] px-2.5 py-1 text-[13px] font-medium ${capa === c.id ? 'bg-curva text-nieve' : 'text-puna hover:text-tinta'}`}>{c.l}</button>
              ))}
            </div>
            <p className="w-full max-w-[360px] text-[12.5px] leading-snug text-tinta-suave">
              Clima del modelo sobre los cerros reales; cada poste es una chacra, del color de su riesgo. <Link href="/mapa" className="font-semibold text-curva hover:underline">Abrir el mapa completo</Link>
            </p>
          </div>
          {escena
            ? <Relieve3D escena={escena} capa={capa} marcas={marcas} autoRotar className="h-[460px] xl:h-full xl:min-h-[520px]" />
            : <div className="flex h-[460px] items-center justify-center"><Cargando texto="Cargando el relieve 3D" /></div>}

        </section>
      </div>

      <div className="grid gap-5 xl:grid-cols-3 [&>*]:min-w-0">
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
                  <div className="flex w-full flex-col overflow-hidden rounded-[6px]">
                    {seg(d.ALTO, 'bg-alto text-nieve', 'en ALTO')}{seg(d.MEDIO, 'bg-medio text-nieve', 'en MEDIO')}{seg(d.BAJO, 'bg-bajo text-nieve', 'en BAJO')}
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
        <section className="hoja p-5">
          <div className="flex items-baseline gap-2">
            <h2 className="mr-auto">Visitas de mañana · {r.visitas.length}</h2>
            <Link href="/chacras" className="text-[13px] font-semibold text-glaciar hover:underline">Planificar</Link>
          </div>
          <p className="text-[13px] text-puna">Ruta sugerida por prioridad</p>
          <ol className="mt-3 space-y-2">
            {r.visitas.map((v, k) => (
              <li key={v.id} className="flex items-center gap-3 rounded border border-puna-linea px-3 py-2.5">
                <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full border border-curva/40 bg-curva/10 text-[13px] font-bold text-curva">{k + 1}</span>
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
