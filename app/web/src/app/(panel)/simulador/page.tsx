'use client';

import { useEffect, useRef, useState } from 'react';
import { api, type MsgWA } from '@/lib/api';
import { Hero, Marca, Nota } from '@/components/ui';
import { Burbuja } from '@/components/WhatsApp';

type Paso = { texto?: string; lat?: number; lon?: number; foto?: boolean; escenario?: string };
type Escenario = { id: string; titulo: string; plantilla: string; texto: string; pasos: Paso[]; registro?: boolean };

// Un escenario por plantilla del documento de diseño. Los que no son registro usan un agricultor ya registrado.
const ESCENARIOS: Escenario[] = [
  { id: 'registro', titulo: 'Registro', plantilla: 'REG_BIENVENIDA → REG_LISTO', registro: false,
    texto: 'Número nuevo: idioma, nombre, ubicación, confirmación de la chacra y permiso. Termina con el riesgo de hoy.',
    pasos: [{ texto: 'Hola' }, { texto: 'Español' }, { texto: 'Teodoro Ramírez' }, { lat: -9.30, lon: -77.63 }, { texto: 'Sí, es correcto' }, { texto: 'Acepto' }] },
  { id: 'rancha', titulo: 'Alerta de rancha', plantilla: 'ALERTA_RANCHA_SUBE', registro: true,
    texto: 'El riesgo sube y hay un buen momento para aplicar. Imagen con la franja de 3 días.', pasos: [{ escenario: 'rancha' }] },
  { id: 'sin_ventana', titulo: 'Rancha sin ventana', plantilla: 'ALERTA_RANCHA_SIN_VENTANA', registro: true,
    texto: 'Riesgo alto, pero lluvia o viento todo el tiempo: no hay momento para aplicar.', pasos: [{ escenario: 'rancha_sin_ventana' }] },
  { id: 'helada', titulo: 'Alerta de helada', plantilla: 'ALERTA_HELADA', registro: true,
    texto: 'Se envía a las 4:30 p. m. con la mínima y la hora. Imagen con la temperatura de la noche.', pasos: [{ escenario: 'helada' }] },
  { id: 'pronostico', titulo: 'Pronóstico de 3 días', plantilla: 'PRONOSTICO', registro: true,
    texto: 'El agricultor responde 2 (o escribe PRONÓSTICO).', pasos: [{ texto: '2' }] },
  { id: 'foto', titulo: 'Reporte con foto', plantilla: 'FOTO_PEDIR · FOTO_RECIBIDA', registro: true,
    texto: 'El agricultor envía una foto. Aparece en Reportes de campo para que la técnica responda.', pasos: [{ texto: 'FOTO' }, { foto: true }] },
  { id: 'vecinal', titulo: 'Alerta vecinal', plantilla: 'ALERTA_VECINAL', registro: true,
    texto: 'Una técnica confirmó rancha a pocos km y el viento sopla hacia esta chacra. Mapa sin nombres.', pasos: [{ escenario: 'vecinal' }] },
  { id: 'ayuda', titulo: 'Menú de ayuda', plantilla: 'AYUDA', registro: true,
    texto: 'Lista de 5 opciones. Toca una opción en el teléfono.', pasos: [{ texto: 'AYUDA' }] },
  { id: 'no_entiende', titulo: 'El bot no entiende', plantilla: 'NO_ENTIENDE · DERIVAR_TECNICO', registro: true,
    texto: 'Primera vez: ofrece opciones. Segunda vez seguida: pasa la conversación a la técnica.', pasos: [{ texto: 'cuánto está la papa' }, { texto: 'no sé' }] },
  { id: 'productos', titulo: 'Pregunta por productos', plantilla: 'PRODUCTOS', registro: true,
    texto: 'El bot no recomienda productos ni dosis: deriva a la técnica.', pasos: [{ texto: '¿Qué producto le echo?' }] },
  { id: 'pausar', titulo: 'Pausar y activar', plantilla: 'PAUSAR · ACTIVAR', registro: true,
    texto: 'El agricultor pausa sus alertas y luego las vuelve a activar.', pasos: [{ texto: 'PAUSAR' }, { texto: 'ACTIVAR' }] },
  { id: 'fuera', titulo: 'Fuera de servicio', plantilla: 'FUERA_SERVICIO · DE_VUELTA', registro: true,
    texto: 'Si el modelo falla, el bot no inventa un riesgo: lo dice y da el número de la técnica. Luego avisa cuando vuelve.',
    pasos: [{ escenario: 'fuera_servicio' }, { escenario: 'de_vuelta' }] },
];
const REGISTRO = ESCENARIOS[0].pasos;
const nuevoTel = () => '+51 900 555 ' + String(Math.floor(100 + Math.random() * 899));
const espera = (ms: number) => new Promise((r) => setTimeout(r, ms));

export default function Simulador() {
  const [tel, setTel] = useState(nuevoTel);
  const [msgs, setMsgs] = useState<MsgWA[]>([]);
  const [texto, setTexto] = useState('');
  const [activo, setActivo] = useState<Escenario>(ESCENARIOS[1]);
  const [ocupado, setOcupado] = useState(false);
  const [error, setError] = useState('');
  const fin = useRef<HTMLDivElement>(null);

  const cargar = (t = tel) => api.conversacion(t).then((m) => { setMsgs(m); return m; }).catch(() => { setMsgs([]); return [] as MsgWA[]; });
  useEffect(() => { cargar(); /* eslint-disable-next-line react-hooks/exhaustive-deps */ }, [tel]);
  useEffect(() => { fin.current?.scrollIntoView({ behavior: 'smooth', block: 'end' }); }, [msgs]);

  const paso = async (t: string, p: Paso) => {
    if (p.escenario) await api.escenario(t, p.escenario);
    else await api.simular(t, p.texto ?? '', { lat: p.lat, lon: p.lon, foto: p.foto });
    await cargar(t);
    await espera(350);
  };

  const correr = async (e: Escenario) => {
    if (ocupado) return;
    setOcupado(true); setError('');
    try {
      let t = tel;
      if (e.id === 'registro') { t = nuevoTel(); setTel(t); setMsgs([]); }
      else if (e.registro && !msgs.some((m) => m.clave === 'reg_listo')) {
        for (const p of REGISTRO) await paso(t, p);           // primero registra al agricultor de prueba
      }
      for (const p of e.pasos) await paso(t, p);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'No se pudo enviar');
    } finally { setOcupado(false); }
  };

  const escribir = async (t: string, extra: Paso = {}) => {
    if (ocupado) return;
    setOcupado(true); setError('');
    try { await paso(tel, { texto: t, ...extra }); setTexto(''); } catch (err) { setError(err instanceof Error ? err.message : 'No se pudo enviar'); }
    finally { setOcupado(false); }
  };

  return (
    <div className="space-y-5">
      <div>
        <h1>Simulador de WhatsApp</h1>
        <p className="mt-1 max-w-3xl text-puna">Prueba cada mensaje del bot con datos reales del modelo, sin conectar el WhatsApp de verdad. Usa el mismo motor que responde en WhatsApp.</p>
      </div>
      <Hero cifra={ESCENARIOS.length} titulo="escenarios listos para la demo" texto="Cada uno usa la plantilla y los mensajes que recibiría el agricultor en su celular." />

      <div className="grid gap-5 xl:grid-cols-[280px_1fr_400px] lg:grid-cols-[260px_1fr]">
        <nav className="hoja p-2" aria-label="Escenarios">
          <p className="px-3 pb-1 pt-2 text-[12px] font-bold uppercase tracking-wide text-puna">Escenarios</p>
          <ul>
            {ESCENARIOS.map((e) => (
              <li key={e.id}>
                <button onClick={() => setActivo(e)} aria-current={activo.id === e.id ? 'true' : undefined}
                  className={`block w-full rounded px-3 py-2 text-left transition-colors ${activo.id === e.id ? 'bg-glaciar-claro ring-1 ring-curva' : 'hover:bg-nieve'}`}>
                  <span className="block text-[14px] font-semibold">{e.titulo}</span>
                  <span className="block truncate text-[11.5px] text-puna">{e.plantilla}</span>
                </button>
              </li>
            ))}
          </ul>
        </nav>

        <div className="space-y-4">
          <section className="hoja p-5">
            <p className="text-[12px] font-bold uppercase tracking-wide text-puna">{activo.plantilla}</p>
            <h2 className="mt-1 text-[22px]">{activo.titulo}</h2>
            <p className="mt-2 text-[14.5px] text-tinta-suave">{activo.texto}</p>
            <ol className="mt-3 space-y-1 text-[13.5px] text-puna">
              {activo.pasos.map((p, i) => (
                <li key={i}>{i + 1}. {p.escenario ? 'El sistema envía el aviso' : p.foto ? 'El agricultor envía una foto' : p.lat ? 'El agricultor comparte su ubicación' : `El agricultor escribe «${p.texto}»`}</li>
              ))}
            </ol>
            <div className="mt-4 flex flex-wrap gap-2">
              <button className="boton-tinta" disabled={ocupado} onClick={() => correr(activo)}>{ocupado ? 'Enviando…' : 'Enviar al simulador'}</button>
              <button className="boton-linea" disabled={ocupado} onClick={() => { setTel(nuevoTel()); setMsgs([]); }}>Reiniciar chat</button>
            </div>
            {error && <p role="alert" className="mt-3 rounded bg-alto-claro px-3 py-2 text-[13px] text-alto">{error}</p>}
          </section>
          <section className="hoja p-5">
            <label className="font-semibold" htmlFor="tel">Número del agricultor de prueba</label>
            <input id="tel" value={tel} onChange={(e) => setTel(e.target.value)} className="campo mt-2" />
            <p className="mt-2 text-[12.5px] text-puna">Cambia el número para simular otro agricultor. Se guarda cifrado; en el panel solo se ven los 4 últimos dígitos.</p>
          </section>
          <Nota>Para el jurado: cada escenario usa la última corrida del modelo para esta chacra. En producción los mismos mensajes salen por la API de WhatsApp; fuera de las 24 h desde el último mensaje del agricultor se usan plantillas aprobadas por Meta.</Nota>
        </div>

        {/* Teléfono */}
        <div className="mx-auto w-full max-w-[390px] lg:col-span-2 xl:col-span-1">
          <div className="rounded-[44px] bg-[#111B21] p-2.5 shadow-hoja">
            <div className="flex h-[720px] flex-col overflow-hidden rounded-[36px] bg-wa-fondo">
              <div className="flex items-center gap-3 bg-white px-4 pb-2.5 pt-5 shadow-sm">
                <span className="text-[#54656F]" aria-hidden="true">‹</span>
                <Marca className="h-9 w-9" />
                <div className="min-w-0 flex-1 leading-tight">
                  <p className="flex items-center gap-1 text-[15px] font-semibold text-[#111B21]">RanchaAlerta
                    <svg viewBox="0 0 24 24" className="h-4 w-4 text-[#25D366]" aria-label="cuenta verificada"><path fill="currentColor" d="M12 2l2.4 2.1 3.2-.3.9 3.1 2.8 1.6-1 3 1 3-2.8 1.6-.9 3.1-3.2-.3L12 22l-2.4-2.1-3.2.3-.9-3.1L2.7 15.5l1-3-1-3 2.8-1.6.9-3.1 3.2.3z" /><path fill="#fff" d="M10.6 15.2l-3-3 1.2-1.2 1.8 1.8 4.6-4.6 1.2 1.2z" /></svg>
                  </p>
                  <p className="text-[11.5px] text-[#667781]">Cuenta de empresa</p>
                </div>
              </div>
              <div className="flex-1 space-y-2 overflow-y-auto px-3 py-3">
                <p className="mx-auto w-fit rounded-md bg-white/90 px-2.5 py-1 text-[11.5px] text-[#54656F] shadow-sm">Hoy</p>
                {msgs.length === 0 && <p className="mx-auto mt-8 w-fit max-w-[80%] rounded-md bg-[#FFEECD] px-3 py-2 text-center text-[12px] text-[#54656F]">Elige un escenario y toca «Enviar al simulador», o escribe «Hola».</p>}
                {msgs.map((m, i) => <Burbuja key={i} m={m} onBoton={(t) => escribir(t)} />)}
                <div ref={fin} />
              </div>
              <form onSubmit={(e) => { e.preventDefault(); if (texto.trim()) escribir(texto.trim()); }} className="flex items-center gap-2 bg-wa-barra px-2 py-2">
                <div className="flex flex-1 items-center gap-1 rounded-full bg-white pl-3 pr-1">
                  <input value={texto} onChange={(e) => setTexto(e.target.value)} maxLength={500} placeholder="Mensaje" aria-label="Mensaje"
                    className="min-h-[40px] flex-1 border-0 bg-transparent text-[14px] text-[#111B21] outline-none" />
                  <button type="button" onClick={() => escribir('', { lat: -9.30, lon: -77.63 })} className="flex h-9 w-9 items-center justify-center rounded-full text-[#54656F] hover:bg-[#F0F2F5]" aria-label="Enviar ubicación">📍</button>
                  <button type="button" onClick={() => escribir('', { foto: true })} className="flex h-9 w-9 items-center justify-center rounded-full text-[#54656F] hover:bg-[#F0F2F5]" aria-label="Enviar foto">📷</button>
                </div>
                <button disabled={ocupado} className="flex h-11 w-11 items-center justify-center rounded-full bg-[#00A884] text-white" aria-label="Enviar">
                  <svg viewBox="0 0 24 24" className="h-5 w-5" fill="currentColor"><path d="M3 20l18-8L3 4v6l12 2-12 2z" /></svg>
                </button>
              </form>
            </div>
          </div>
          <p className="mt-2 text-center text-[12px] text-puna">Vista previa · 390 × 844</p>
        </div>
      </div>
    </div>
  );
}
