'use client';

import { useEffect, useRef, useState } from 'react';

/** Aparece al entrar en pantalla (desplazamiento + opacidad). */
export function Revelar({ children, className = '', retraso = 0, as: Tag = 'div' }:
  { children: React.ReactNode; className?: string; retraso?: number; as?: 'div' | 'section' | 'li' }) {
  const ref = useRef<HTMLElement>(null);
  const [ver, setVer] = useState(false);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const io = new IntersectionObserver(([e]) => { if (e.isIntersecting) { setVer(true); io.disconnect(); } }, { threshold: 0.15 });
    io.observe(el);
    return () => io.disconnect();
  }, []);
  return (
    <Tag ref={ref as never} className={`${className} transition-all duration-700 ease-[cubic-bezier(.2,.7,.2,1)] ${ver ? 'translate-y-0 opacity-100' : 'translate-y-6 opacity-0'}`}
      style={{ transitionDelay: `${retraso}ms` }}>
      {children}
    </Tag>
  );
}

/** Máquina de escribir que alterna frases, con cursor parpadeante. */
export function Escribir({ frases, className = '' }: { frases: string[]; className?: string }) {
  const [k, setK] = useState(0);
  const [n, setN] = useState(0);
  const [borrando, setBorrando] = useState(false);
  useEffect(() => {
    const f = frases[k];
    const t = setTimeout(() => {
      if (!borrando && n < f.length) setN(n + 1);
      else if (!borrando) setBorrando(true);
      else if (n > 0) setN(n - 1);
      else { setBorrando(false); setK((k + 1) % frases.length); }
    }, !borrando && n === f.length ? 1900 : borrando ? 32 : 70);
    return () => clearTimeout(t);
  }, [k, n, borrando, frases]);
  return (
    <span className={className}>
      {frases[k].slice(0, n)}
      <span className="ml-0.5 inline-block h-[0.85em] w-[3px] translate-y-[0.08em] animate-parpadeo bg-curva align-baseline" aria-hidden="true" />
    </span>
  );
}

/** Número que cuenta hasta su valor cuando aparece en pantalla. */
export function Contador({ valor, decimales = 0, prefijo = '', sufijo = '', duracion = 1400 }:
  { valor: number; decimales?: number; prefijo?: string; sufijo?: string; duracion?: number }) {
  const ref = useRef<HTMLSpanElement>(null);
  const [v, setV] = useState(0);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    let raf = 0;
    const io = new IntersectionObserver(([e]) => {
      if (!e.isIntersecting) return;
      io.disconnect();
      const t0 = performance.now();
      const paso = (t: number) => {
        const f = Math.min(1, (t - t0) / duracion);
        setV(valor * (1 - Math.pow(1 - f, 3)));
        if (f < 1) raf = requestAnimationFrame(paso);
      };
      raf = requestAnimationFrame(paso);
    }, { threshold: 0.4 });
    io.observe(el);
    return () => { io.disconnect(); cancelAnimationFrame(raf); };
  }, [valor, duracion]);
  return <span ref={ref}>{prefijo}{v.toLocaleString('es-PE', { minimumFractionDigits: decimales, maximumFractionDigits: decimales })}{sufijo}</span>;
}
