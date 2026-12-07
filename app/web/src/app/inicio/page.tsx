'use client';

import dynamic from 'next/dynamic';
import Link from 'next/link';
import { useEffect, useMemo, useState } from 'react';
import { api, type Escena } from '@/lib/api';
import { Contador, Escribir, Revelar } from '@/components/Animado';
import { Marca } from '@/components/ui';

const Relieve3D = dynamic(() => import('@/components/Relieve3D'), { ssr: false });

/** Relieve ilustrativo para cuando la API no responde (no son datos del modelo). */
function escenaIlustrativa(): Escena {
  const filas = 70, cols = 35;
  const dem: number[] = [], t: number[] = [], rh: number[] = [], u: number[] = [], v: number[] = [];
  for (let i = 0; i < filas; i++) {
    for (let j = 0; j < cols; j++) {
      const x = j / (cols - 1), y = i / (filas - 1);
      const blanca = Math.exp(-(((x - 0.78 + 0.08 * Math.sin(y * 5)) / 0.09) ** 2)) * (4300 + 900 * Math.sin(y * 9) ** 2);
      const negra = Math.exp(-(((x - 0.38 + 0.05 * Math.cos(y * 4)) / 0.12) ** 2)) * 2600;
      const valle = 2300 * Math.exp(-(((x - 0.58) / 0.1) ** 2));
      const h = Math.max(120, 300 + x * 2200 + blanca + negra - valle * 0.6 + 140 * Math.sin(i * 0.9 + j * 1.3));
      dem.push(h); t.push(22 - h * 0.0045); rh.push(40 + 50 * x); u.push(1.5 - 2.5 * x); v.push(1.2 * Math.sin(y * 6));
    }
  }
  return { corrida: 0, fuente: 'ilustrativa', hora: 0, utc: '', lima: '', filas, cols, lat: [-10.26, -8.4], lon: [-78.03, -77.1],
    dem, t, rh, u, v, t_base: t, riesgo: dem.map(() => 0) };
}

const SECCIONES = [['#proyecto', 'Qué hace'], ['#modelo', 'Cómo funciona'], ['#producto', 'Para quién'], ['#datos', 'Fuentes']];

export default function Inicio() {
  const ilustrativa = useMemo(escenaIlustrativa, []);
  const [escena, setEscena] = useState<Escena | null>(null);
  const [capa, setCapa] = useState<'t' | 'rh' | 'viento'>('t');
  useEffect(() => { api.escenaPublica().then(setEscena).catch(() => setEscena(null)); }, []);
  const e = escena ?? ilustrativa;
  const real = !!escena;

  const resumen = useMemo(() => {
    if (!escena) return null;
    let kmin = 0, kmax = 0;
    escena.t.forEach((x, k) => { if (x < escena.t[kmin]) kmin = k; if (x > escena.t[kmax]) kmax = k; });
    const bajo0 = escena.t.filter((x) => x <= 0).length;
    return { tmin: escena.t[kmin], zmin: escena.dem[kmin], tmax: escena.t[kmax], zmax: escena.dem[kmax], helada: (100 * bajo0) / escena.t.length };
  }, [escena]);

  return (
    <div className="tema-marca relative min-h-screen overflow-x-hidden bg-nieve text-tinta">
      {/* Navegación */}
      <header className="fixed inset-x-0 top-0 z-40 border-b border-puna-linea/70 bg-nieve/70 backdrop-blur-md">
        <div className="mx-auto flex h-14 max-w-[1400px] items-center gap-6 px-5">
          <Link href="/inicio" className="flex items-center gap-2">
            <Marca />
            <span className="leading-none">
              <span className="block text-[18px] font-extrabold tracking-[-0.02em]">RanchaAlerta</span>
              <span className="block text-[11px] text-puna">Alertas para tu chacra</span>
            </span>
          </Link>
          <nav className="hidden items-center gap-1 md:flex" aria-label="Secciones">
            {SECCIONES.map(([h, l]) => (
              <a key={h} href={h} className="rounded-[3px] px-2.5 py-1.5 text-[14px] font-medium text-puna transition-colors hover:text-curva">{l}</a>
            ))}
          </nav>
          <Link href="/login" className="boton-tinta ml-auto !py-1.5"><span className="hidden sm:inline">Entrar al panel</span><span className="sm:hidden">Entrar</span> →</Link>
        </div>
      </header>

      {/* Portada con el relieve 3D */}
      <section className="relative h-[100svh] min-h-[640px]">
        <div className="absolute inset-0">
          <Relieve3D escena={e} capa={capa} className="h-full w-full" lectura={real} leyenda={false} interactivo />
        </div>
        <div className="pointer-events-none absolute inset-0 bg-[radial-gradient(ellipse_at_20%_60%,rgba(7,10,18,.92)_0%,rgba(7,10,18,.55)_38%,transparent_70%)]" />
        <div className="pointer-events-none absolute inset-x-0 bottom-0 h-40 bg-gradient-to-t from-nieve to-transparent" />
        <div className="relative mx-auto flex h-full max-w-[1400px] flex-col justify-center px-5 pt-14">
          <div className="pointer-events-auto max-w-[620px]">
            <p className="rotulo-mono animate-subir text-curva">Alertas de rancha y heladas para la papa · Callejón de Huaylas</p>
            <h1 className="mt-5 animate-subir text-[46px] font-extrabold leading-[0.98] tracking-[-0.035em] [animation-delay:120ms] sm:text-[68px]">
              El clima de cada chacra,<br />
              <Escribir className="text-curva" frases={['a 3 km.', 'por WhatsApp.', 'antes de la rancha.', 'antes de la helada.']} />
            </h1>
            <p className="mt-6 max-w-[520px] animate-subir text-[17px] leading-relaxed text-tinta-suave [animation-delay:240ms]">
              Los pronósticos comunes miran zonas de 27 km y no distinguen una chacra del valle de una en la puna. RanchaAlerta
              usa inteligencia artificial para calcular el clima cada 3 km y avisa por WhatsApp si conviene fumigar contra la rancha,
              en qué momento hacerlo y si viene una helada.
            </p>
            <div className="mt-8 flex animate-subir flex-wrap gap-3 [animation-delay:360ms]">
              <Link href="/login" className="boton-tinta !px-5 !py-3">Abrir el panel →</Link>
              <a href="#proyecto" className="boton-linea !px-5 !py-3">Cómo funciona</a>
            </div>
          </div>

          {/* Lectura en vivo de la corrida */}
          <div className="pointer-events-auto absolute bottom-8 right-5 hidden w-[360px] flex-col items-stretch gap-4 sm:flex">
            <div className="hoja w-full p-4">
              <div className="flex items-center justify-between">
                <p className="rotulo-mono text-puna">{real ? 'Pronóstico más reciente' : 'Vista de ejemplo'}</p>
                <span className={`h-2 w-2 rounded-full ${real ? 'animate-pulso bg-curva' : 'bg-puna-clara'}`} />
              </div>
              {real && resumen ? (
                <dl className="mt-3 grid grid-cols-2 gap-3 text-[14px]">
                  <div><dt className="text-puna">Fecha y hora</dt><dd className="mt-0.5 text-tinta">{e.lima}</dd></div>
                  <div><dt className="text-puna">Zona con helada</dt><dd className="mt-0.5 text-helada">{resumen.helada.toFixed(1)} %</dd></div>
                  <div><dt className="text-puna">Punto más frío</dt><dd className="mt-0.5 text-glaciar">{resumen.tmin.toFixed(1)} °C a {Math.round(resumen.zmin)} m</dd></div>
                  <div><dt className="text-puna">Punto más cálido</dt><dd className="mt-0.5 text-alto">{resumen.tmax.toFixed(1)} °C a {Math.round(resumen.zmax)} m</dd></div>
                </dl>
              ) : (
                <p className="mt-2 text-[14px] leading-relaxed text-puna">Relieve de ejemplo. Cuando el sistema está encendido, aquí se ve el pronóstico real.</p>
              )}
              <div className="mt-3 flex gap-1 border-t border-puna-linea pt-3" role="tablist" aria-label="Variable del modelo">
                {([['t', 'Temperatura'], ['rh', 'Humedad'], ['viento', 'Viento']] as const).map(([id, l]) => (
                  <button key={id} role="tab" aria-selected={capa === id} onClick={() => setCapa(id)}
                    className={`flex-1 rounded-[3px] px-2 py-1 text-[13px] font-medium transition-colors ${capa === id ? 'bg-curva text-nieve' : 'text-puna hover:text-curva'}`}>{l}</button>
                ))}
              </div>
            </div>
            <p className="text-right text-[13px] text-puna">Arrastra para girar el mapa · pasa el mouse para ver el clima de un punto</p>
          </div>
        </div>
      </section>

      {/* 01 · El proyecto */}
      <section id="proyecto" className="relative mx-auto max-w-[1400px] scroll-mt-16 px-5 py-28">
        <Revelar><p className="rotulo-mono text-curva">01 · Qué hace</p></Revelar>
        <Revelar retraso={80}>
          <h2 className="mt-4 max-w-[820px] text-[38px] font-extrabold leading-[1.02] tracking-[-0.03em] sm:text-[52px]">
            Del pronóstico del clima a una decisión en la chacra.
          </h2>
        </Revelar>
        <div className="mt-14 grid gap-px overflow-hidden rounded border border-puna-linea bg-puna-linea sm:grid-cols-2 lg:grid-cols-4">
          {[
            { n: 27, s: ' km', t: 'Pronóstico común', d: 'Un solo dato para todo un valle, la puna y el nevado.' },
            { n: 3, s: ' km', t: 'RanchaAlerta', d: 'Un dato cada 3 km, siguiendo los cerros reales: 2 450 puntos.' },
            { n: 24, s: '', t: 'Datos por día', d: 'Humedad, temperatura y viento, hora por hora.' },
            { n: 5, s: ' días', t: 'De anticipación', d: 'Se actualiza cada 6 horas con el pronóstico del día.' },
          ].map((c, k) => (
            <Revelar key={c.t} retraso={k * 90} className="bg-nieve p-6">
              <p className="font-mono text-[44px] font-semibold leading-none text-tinta"><Contador valor={c.n} sufijo={c.s} /></p>
              <p className="mt-4 rotulo-mono text-curva">{c.t}</p>
              <p className="mt-2 text-[14px] leading-relaxed text-puna">{c.d}</p>
            </Revelar>
          ))}
        </div>
        <div className="mt-6 grid gap-6 lg:grid-cols-2">
          <Revelar className="hoja p-6">
            <p className="rotulo-mono text-bajo">Qué hace</p>
            <ul className="mt-4 space-y-3 text-[15px] text-tinta-suave">
              {['Riesgo de rancha de cada chacra, según su variedad de papa',
                'El mejor momento para fumigar: poco viento, sin lluvia y de día',
                'Aviso de helada, con la hora y desde qué altura hiela',
                'Comparación entre el pronóstico común y el de RanchaAlerta',
                'Aviso a los vecinos hacia donde sopla el viento cuando se confirma rancha'].map((x) => (
                <li key={x} className="flex gap-3"><span className="text-bajo">+</span>{x}</li>
              ))}
            </ul>
          </Revelar>
          <Revelar retraso={100} className="hoja p-6">
            <p className="rotulo-mono text-alto">Qué no hace</p>
            <ul className="mt-4 space-y-3 text-[15px] text-tinta-suave">
              {['Recomendar productos ni dosis: siga la etiqueta y a su técnico',
                'Reemplazar los avisos meteorológicos oficiales del Senamhi',
                'Calcular la lluvia: se toma de otro servicio (Open-Meteo)',
                'Diagnosticar con certeza: el técnico confirma cada reporte'].map((x) => (
                <li key={x} className="flex gap-3"><span className="text-alto">−</span>{x}</li>
              ))}
            </ul>
          </Revelar>
        </div>
      </section>

      {/* 02 · El modelo */}
      <section id="modelo" className="relative scroll-mt-16 border-y border-puna-linea bg-papel/40 py-28">
        <div className="mx-auto max-w-[1400px] px-5">
          <Revelar><p className="rotulo-mono text-curva">02 · Cómo funciona</p></Revelar>
          <div className="mt-4 grid gap-12 lg:grid-cols-[1.1fr_1fr]">
            <Revelar retraso={80}>
              <h2 className="text-[38px] font-extrabold leading-[1.02] tracking-[-0.03em] sm:text-[52px]">Inteligencia artificial que conoce los cerros.</h2>
              <p className="mt-6 max-w-[560px] text-[17px] leading-relaxed text-tinta-suave">
                El modelo aprendió de simulaciones del clima de la PUCP que ven cada cerro y cada valle. Cuando recibe el
                pronóstico mundial del día, que es borroso, lo convierte en un mapa detallado: sabe que en la puna hace más frío
                que en el valle, que el viento se encajona en las quebradas y que el aire frío se acumula de madrugada.
              </p>
              <p className="mt-4 max-w-[560px] text-[15px] leading-relaxed text-puna">
                Para el jurado: ensamble de 41 redes convolucionales de doble entrada (GFS 17 × 13 y relieve fino a 3 km) con una
                base física corregida por altura. El producto usa los mismos pesos de la submission de Kaggle, verificado con
                una prueba de consistencia.
              </p>
            </Revelar>
            <div className="grid grid-cols-2 gap-px self-start overflow-hidden rounded border border-puna-linea bg-puna-linea">
              {[
                { v: 0.516, d: 3, t: 'Precisión en Kaggle', s: 'Puntaje de la competencia (0 a 1)' },
                { v: 0.428, d: 3, t: 'Punto de partida', s: 'Modelo base que dio el reto' },
                { v: 41, d: 0, t: 'Redes que se combinan', s: 'De 10 tipos distintos' },
                { v: 3, d: 0, t: 'Minutos por pronóstico', s: 'En una computadora común, sin GPU' },
              ].map((c, k) => (
                <Revelar key={c.t} retraso={k * 90} className="bg-nieve p-6">
                  <p className={`font-mono text-[38px] font-semibold leading-none ${k === 0 ? 'text-curva' : 'text-tinta'}`}><Contador valor={c.v} decimales={c.d} /></p>
                  <p className="mt-4 rotulo-mono text-tinta">{c.t}</p>
                  <p className="mt-1 text-[13px] text-puna">{c.s}</p>
                </Revelar>
              ))}
            </div>
          </div>

          {/* Flujo de punta a punta */}
          <ol className="mt-16 grid gap-px overflow-hidden rounded border border-puna-linea bg-puna-linea md:grid-cols-5">
            {[
              ['Pronóstico del día', 'Se descarga el pronóstico mundial (GFS) cada 6 horas'],
              ['La IA lo afina', 'El mismo modelo que compitió en Kaggle'],
              ['Clima cada 3 km', 'Humedad, temperatura y viento por hora'],
              ['Riesgo por chacra', 'Rancha, momento para fumigar y heladas'],
              ['Aviso', 'Por WhatsApp al productor y en el panel'],
            ].map(([t, d], k) => (
              <Revelar as="li" key={t} retraso={k * 110} className="group relative bg-nieve p-5">
                <span className="font-mono text-[11px] text-puna">0{k + 1}</span>
                <p className="mt-3 text-[18px] font-bold tracking-[-0.01em] transition-colors group-hover:text-curva">{t}</p>
                <p className="mt-1 text-[14px] leading-relaxed text-puna">{d}</p>
                <span className="absolute inset-x-0 bottom-0 h-px overflow-hidden"><span className="block h-full w-full animate-barrido bg-gradient-to-r from-transparent via-curva to-transparent" style={{ animationDelay: `${k * 0.35}s` }} /></span>
              </Revelar>
            ))}
          </ol>
        </div>
      </section>

      {/* 03 · El producto */}
      <section id="producto" className="relative mx-auto max-w-[1400px] scroll-mt-16 px-5 py-28">
        <Revelar><p className="rotulo-mono text-curva">03 · Para quién</p></Revelar>
        <Revelar retraso={80}><h2 className="mt-4 max-w-[820px] text-[38px] font-extrabold leading-[1.02] tracking-[-0.03em] sm:text-[52px]">Hecho para quienes trabajan la papa.</h2></Revelar>
        <div className="mt-14 grid gap-6 lg:grid-cols-3">
          {[
            { t: 'Agricultor', c: 'WhatsApp · castellano o runasimi', d: 'No instala nada. Recibe un mensaje solo cuando cambia el riesgo de su chacra, con el pronóstico de 3 días y la mejor hora para fumigar. Responde 1 si fumigó, 2 si vio rancha, o manda una foto.' },
            { t: 'Técnico de campo', c: 'Panel web, también en celular', d: 'Ve qué chacras visitar primero, revisa las fotos que mandan los productores y avisa a los vecinos cuando confirma un caso de rancha.' },
            { t: 'Institución', c: 'Asociación, ONG o municipio', d: 'Ve en un mapa qué chacras están en riesgo, las heladas de cada noche y cuántas alertas se enviaron, y puede descargar los datos en Excel (CSV).' },
          ].map((u, k) => (
            <Revelar key={u.t} retraso={k * 110} className="hoja group p-6 transition-colors hover:border-curva/40">
              <p className="font-mono text-[11px] text-puna">0{k + 1}</p>
              <p className="mt-3 text-[24px] font-bold tracking-[-0.02em]">{u.t}</p>
              <p className="mt-1 rotulo-mono text-glaciar">{u.c}</p>
              <p className="mt-4 text-[14px] leading-relaxed text-tinta-suave">{u.d}</p>
            </Revelar>
          ))}
        </div>
        <Revelar className="mt-10 flex flex-wrap items-center justify-between gap-4 rounded border border-curva/30 bg-curva/[0.04] p-6">
          <p className="max-w-[640px] text-[17px] leading-relaxed">Índice de riesgo agronómico, no aviso meteorológico. Los avisos oficiales son del Senamhi.</p>
          <Link href="/login" className="boton-tinta !px-5 !py-3">Entrar al panel →</Link>
        </Revelar>
      </section>

      {/* Datos y licencias */}
      <footer id="datos" className="scroll-mt-16 border-t border-puna-linea">
        <div className="mx-auto grid max-w-[1400px] gap-8 px-5 py-12 md:grid-cols-[1fr_1.4fr]">
          <div className="flex items-start gap-3">
            <Marca className="h-9 w-9" />
            <div>
              <p className="text-[18px] font-extrabold tracking-[-0.02em]">RanchaAlerta</p>
              <p className="mt-1 text-[13px] text-puna">Hackathon IA PUCP 2026 · DSC PUCP × IA-PUCP</p>
            </div>
          </div>
          <div className="space-y-2 text-[13px] leading-relaxed text-puna">
            <p>Data WRF de la competencia (IA-PUCP, AIRE-ANDINO): solo uso académico y no comercial. Carhuancho et al. (2025), Artificial Intelligence in Geosciences, 6, 100143.</p>
            <p>GFS y lluvia: Open-Meteo (CC-BY 4.0, uso no comercial). Mapa base y sombreado: © Esri (World Dark Gray, World Hillshade), datos © OpenStreetMap.</p>
          </div>
        </div>
      </footer>
    </div>
  );
}
