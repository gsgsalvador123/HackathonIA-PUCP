'use client';

import { useRouter } from 'next/navigation';
import { useState } from 'react';
import { api, ApiError } from '@/lib/api';
import { Logo } from '@/components/ui';

export default function Login() {
  const router = useRouter();
  const [email, setEmail] = useState('');
  const [pw, setPw] = useState('');
  const [error, setError] = useState('');
  const [cargando, setCargando] = useState(false);

  const enviar = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(''); setCargando(true);
    try {
      await api.login(email, pw);
      router.replace('/');
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'No se pudo conectar con el servidor');
    } finally { setCargando(false); }
  };

  return (
    <div className="grid min-h-screen lg:grid-cols-2">
      <section className="relative hidden overflow-hidden bg-chacra-950 lg:block">
        <svg className="absolute inset-0 h-full w-full" viewBox="0 0 600 800" preserveAspectRatio="xMidYMid slice" aria-hidden="true">
          <defs>
            <linearGradient id="cielo" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#163220" /><stop offset="1" stopColor="#0b1d12" /></linearGradient>
          </defs>
          <rect width="600" height="800" fill="url(#cielo)" />
          <path d="M0 520 L90 400 L150 450 L250 300 L320 380 L380 330 L470 420 L600 340 L600 800 L0 800Z" fill="#1d4227" />
          <path d="M250 300 L275 330 L262 335 L285 360 L250 345 Z M470 420 L455 440 L490 445Z" fill="#dcecde" opacity=".85" />
          <path d="M0 600 C150 560 250 640 380 600 S560 560 600 590 L600 800 L0 800Z" fill="#23532e" />
          {Array.from({ length: 9 }).map((_, k) => (
            <path key={k} d={`M${-20 + k * 30} ${680 + k * 14} C 200 ${640 + k * 14} 400 ${700 + k * 14} 640 ${660 + k * 14}`} stroke="#3b8249" strokeWidth="2" fill="none" opacity=".5" />
          ))}
        </svg>
        <div className="relative flex h-full flex-col justify-between p-12 text-white">
          <div className="flex items-center gap-3"><Logo className="h-10 w-10" /><span className="text-lg font-semibold">RanchaAlerta</span></div>
          <div className="max-w-md">
            <h1 className="text-4xl font-semibold leading-tight">El clima de cada chacra, a 3 km.</h1>
            <p className="mt-4 text-chacra-200">
              Riesgo de rancha, mejor momento para aplicar y heladas para la papa del Callejón de Huaylas,
              calculados con nuestro modelo de inteligencia artificial sobre el pronóstico global.
            </p>
          </div>
          <p className="text-xs text-chacra-300">Índice de riesgo agronómico. No reemplaza los avisos meteorológicos del Senamhi.</p>
        </div>
      </section>
      <section className="flex items-center justify-center p-6">
        <form onSubmit={enviar} className="w-full max-w-sm">
          <div className="mb-8 flex items-center gap-3 lg:hidden"><Logo /><span className="text-lg font-semibold">RanchaAlerta</span></div>
          <h2 className="text-2xl font-semibold tracking-tight">Ingresa al panel</h2>
          <p className="mt-1 text-sm text-stone-500">Instituciones, técnicos de campo y administradores.</p>
          <label className="mt-8 block text-sm font-medium" htmlFor="email">Correo</label>
          <input id="email" type="email" autoComplete="username" required value={email} onChange={(e) => setEmail(e.target.value)}
            className="mt-1.5 w-full rounded-xl border-0 bg-white px-3.5 py-2.5 shadow-suave ring-1 ring-stone-200 focus:ring-2 focus:ring-chacra-500" />
          <label className="mt-4 block text-sm font-medium" htmlFor="pw">Contraseña</label>
          <input id="pw" type="password" autoComplete="current-password" required value={pw} onChange={(e) => setPw(e.target.value)}
            className="mt-1.5 w-full rounded-xl border-0 bg-white px-3.5 py-2.5 shadow-suave ring-1 ring-stone-200 focus:ring-2 focus:ring-chacra-500" />
          {error && <p role="alert" className="mt-4 rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700 ring-1 ring-red-200">{error}</p>}
          <button type="submit" disabled={cargando} className="btn-primario mt-6 w-full py-2.5">{cargando ? 'Ingresando…' : 'Ingresar'}</button>
        </form>
      </section>
    </div>
  );
}
