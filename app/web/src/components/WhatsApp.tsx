'use client';

import type { MsgWA } from '@/lib/api';

/** Formato de WhatsApp: *negrita* y _cursiva_, sin HTML (React escapa el texto). */
export function Formato({ texto }: { texto: string }) {
  const partes = texto.split(/(\*[^*\n]+\*|_[^_\n]+_)/g);
  return <>{partes.map((p, i) => p.length > 2 && p.startsWith('*') && p.endsWith('*') ? <strong key={i}>{p.slice(1, -1)}</strong>
    : p.length > 2 && p.startsWith('_') && p.endsWith('_') ? <em key={i} className="text-[#54656F]">{p.slice(1, -1)}</em> : <span key={i}>{p}</span>)}</>;
}

/** Mensaje como lo dibuja WhatsApp: imagen de encabezado, texto, pie gris y botones de respuesta rápida. */
export function Burbuja({ m, onBoton }: { m: MsgWA; onBoton?: (t: string) => void }) {
  const e = m.extra ?? {};
  const entrante = m.dir === 'in';
  const acciones = [...(e.botones ?? []).map((b) => ({ t: b, icono: '↩' })), ...(e.llamar ? [{ t: 'Llamar a la técnica', icono: '✆' }] : [])];
  return (
    <div className={`flex ${entrante ? 'justify-end' : 'justify-start'}`}>
      <div className={`max-w-[86%] overflow-hidden rounded-[10px] shadow-[0_1px_0.5px_rgba(11,20,26,.13)] ${entrante ? 'rounded-tr-[3px] bg-wa-burbuja' : 'rounded-tl-[3px] bg-white'}`}>
        {e.imagen && <img src={e.imagen} alt="Imagen del mensaje (el texto repite lo esencial)" className="block w-full p-[3px] pb-0 [border-radius:10px]" />}
        <div className="whitespace-pre-line px-2.5 pb-1.5 pt-1.5 text-[13.5px] leading-[1.38] text-[#111B21]">
          {e.foto && entrante && <span className="mb-1 flex h-24 w-40 items-center justify-center rounded bg-[#3a4d2e] text-[11px] text-white/80">📷 Foto</span>}
          {m.texto === '[foto]' ? null : <Formato texto={m.texto} />}
          {e.pie && <span className="mt-1 block text-[12px] text-[#667781]">{e.pie}</span>}
          <span className="float-right ml-2 mt-1 text-[10.5px] text-[#667781]">{m.t}{entrante ? ' ✓✓' : ''}{e.en_cola ? ' · en cola hasta las 6 a. m.' : ''}</span>
        </div>
        {e.lista && (
          <div className="border-t border-[#E9EDEF]">
            {e.lista.map((l) => (
              <button key={l} type="button" onClick={() => onBoton?.(l.split(' ')[0])} className="block w-full border-b border-[#E9EDEF] px-3 py-2 text-left text-[13.5px] text-wa-boton last:border-0 hover:bg-[#F5F6F6]">{l}</button>
            ))}
          </div>
        )}
        {acciones.map((a) => (
          <button key={a.t} type="button" onClick={() => a.icono === '↩' && onBoton?.(a.t)}
            className="flex w-full items-center justify-center gap-1.5 border-t border-[#E9EDEF] py-2 text-[13.5px] font-medium text-wa-boton hover:bg-[#F5F6F6]">
            <span aria-hidden="true">{a.icono}</span>{a.t}
          </button>
        ))}
      </div>
    </div>
  );
}
