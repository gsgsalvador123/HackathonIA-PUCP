'use client';

import { useEffect, useRef, useState } from 'react';
import { api } from '@/lib/api';
import { Aviso } from '@/components/ui';

type Msg = { dir: 'in' | 'out'; texto: string; t: string };

// Formato WhatsApp mínimo: *negrita* y _cursiva_, sin HTML (React escapa el texto).
function Formato({ texto }: { texto: string }) {
  const partes = texto.split(/(\*[^*\n]+\*|_[^_\n]+_)/g);
  return <>{partes.map((p, i) => p.startsWith('*') && p.endsWith('*') ? <strong key={i}>{p.slice(1, -1)}</strong>
    : p.startsWith('_') && p.endsWith('_') ? <em key={i} className="text-stone-500">{p.slice(1, -1)}</em> : <span key={i}>{p}</span>)}</>;
}

const RAPIDOS = ['Hola', '1', '2', 'SI', '4', 'AYUDA', 'BAJA'];

export default function Simulador() {
  const [tel, setTel] = useState('+51 900 555 0' + Math.floor(10 + Math.random() * 89));
  const [msgs, setMsgs] = useState<Msg[]>([]);
  const [texto, setTexto] = useState('');
  const [enviando, setEnviando] = useState(false);
  const fin = useRef<HTMLDivElement>(null);

  const cargar = () => api.conversacion(tel).then(setMsgs).catch(() => setMsgs([]));
  useEffect(() => { cargar(); /* eslint-disable-next-line react-hooks/exhaustive-deps */ }, [tel]);
  useEffect(() => { fin.current?.scrollIntoView({ behavior: 'smooth' }); }, [msgs]);

  const enviar = async (t: string, extra: { lat?: number; lon?: number; foto?: boolean } = {}) => {
    if (enviando) return;
    setEnviando(true);
    try { await api.simular(tel, t, extra); await cargar(); setTexto(''); } finally { setEnviando(false); }
  };

  return (
    <div className="space-y-6">
      <div>
        <p className="etiqueta">Simulador</p>
        <h1 className="mt-1 text-2xl font-semibold tracking-tight">Así lo vive el agricultor por WhatsApp</h1>
        <p className="mt-1 max-w-2xl text-sm text-stone-500">
          Prueba el registro (idioma, consentimiento, ubicación y variedad), la alerta y los comandos. Usa el mismo motor que el webhook de WhatsApp.
        </p>
      </div>
      <div className="grid gap-8 lg:grid-cols-[380px_1fr]">
        <div className="mx-auto w-full max-w-[380px] rounded-[2.5rem] bg-stone-900 p-3 shadow-2xl">
          <div className="overflow-hidden rounded-[2rem] bg-[#efe7dd]">
            <div className="flex items-center gap-3 bg-[#075e54] px-4 py-3 text-white">
              <div className="flex h-9 w-9 items-center justify-center rounded-full bg-chacra-200 text-lg">🥔</div>
              <div><p className="text-sm font-semibold">RanchaAlerta</p><p className="text-[11px] text-white/70">cuenta de empresa</p></div>
            </div>
            <div className="h-[480px] space-y-2 overflow-y-auto px-3 py-4">
              {msgs.length === 0 && <p className="mx-auto mt-10 w-fit rounded-lg bg-white/80 px-3 py-1.5 text-xs text-stone-500">Escribe "Hola" para empezar</p>}
              {msgs.map((m, i) => (
                <div key={i} className={`flex ${m.dir === 'in' ? 'justify-end' : 'justify-start'}`}>
                  <div className={`max-w-[85%] whitespace-pre-line rounded-xl px-3 py-2 text-[13px] leading-snug shadow-sm ${m.dir === 'in' ? 'rounded-tr-sm bg-[#dcf8c6]' : 'rounded-tl-sm bg-white'}`}>
                    <Formato texto={m.texto} />
                    <span className="ml-2 align-bottom text-[10px] text-stone-400">{m.t}</span>
                  </div>
                </div>
              ))}
              <div ref={fin} />
            </div>
            <form onSubmit={(e) => { e.preventDefault(); if (texto.trim()) enviar(texto.trim()); }} className="flex gap-2 bg-[#f0f0f0] p-2">
              <input value={texto} onChange={(e) => setTexto(e.target.value)} maxLength={500} placeholder="Mensaje"
                className="flex-1 rounded-full border-0 bg-white px-4 py-2 text-sm ring-0 focus:ring-2 focus:ring-[#075e54]" />
              <button disabled={enviando} className="flex h-9 w-9 items-center justify-center rounded-full bg-[#075e54] text-white" aria-label="Enviar">
                <svg viewBox="0 0 24 24" className="h-4 w-4" fill="currentColor"><path d="M3 20l18-8L3 4v6l12 2-12 2z" /></svg>
              </button>
            </form>
          </div>
        </div>
        <div className="space-y-4">
          <div className="tarjeta p-5">
            <label className="etiqueta" htmlFor="tel">Número del agricultor (prueba)</label>
            <input id="tel" value={tel} onChange={(e) => setTel(e.target.value)} className="mt-2 w-full rounded-xl border-0 px-3 py-2 ring-1 ring-stone-200 focus:ring-2 focus:ring-chacra-500" />
            <p className="mt-2 text-xs text-stone-500">Cambia el número para simular otro agricultor. El número se guarda cifrado.</p>
          </div>
          <div className="tarjeta p-5">
            <p className="etiqueta">Respuestas rápidas</p>
            <div className="mt-3 flex flex-wrap gap-2">
              {RAPIDOS.map((r) => <button key={r} onClick={() => enviar(r)} className="btn-sec !py-1.5">{r}</button>)}
            </div>
            <p className="etiqueta mt-5">Acciones de WhatsApp</p>
            <div className="mt-3 flex flex-wrap gap-2">
              <button onClick={() => enviar('', { lat: -9.30, lon: -77.63 })} className="btn-sec !py-1.5">📍 Enviar ubicación (Carhuaz)</button>
              <button onClick={() => enviar('', { lat: -9.66, lon: -77.47 })} className="btn-sec !py-1.5">📍 Ubicación (Olleros)</button>
              <button onClick={() => enviar('', { foto: true })} className="btn-sec !py-1.5">📷 Enviar foto de hoja</button>
            </div>
          </div>
          <Aviso>
            En producción este flujo llega por el webhook de WhatsApp (Twilio / WhatsApp Cloud API) con firma verificada.
            Las plantillas en Runasimi se activan solo cuando un hablante nativo las valida; mientras tanto se responde en castellano.
          </Aviso>
        </div>
      </div>
    </div>
  );
}
