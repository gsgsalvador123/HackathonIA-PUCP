'use client';

import dynamic from 'next/dynamic';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { useEffect, useState } from 'react';
import { api, ApiError, type Escena } from '@/lib/api';
import { Error as Err, Marca } from '@/components/ui';

const Relieve3D = dynamic(() => import('@/components/Relieve3D'), { ssr: false });

export default function Login() {
  const router = useRouter();
  const [email, setEmail] = useState('');
  const [pw, setPw] = useState('');
  const [error, setError] = useState('');
  const [cargando, setCargando] = useState(false);
  const [escena, setEscena] = useState<Escena | null>(null);

  useEffect(() => { api.escenaPublica().then(setEscena).catch(() => null); }, []);

  const entrar = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(''); setCargando(true);
    try { await api.login(email, pw); router.replace('/'); }
    catch (err) { setError(err instanceof ApiError ? err.message : 'No se pudo conectar con el servidor. Revisa que la API esté encendida.'); }
    finally { setCargando(false); }
  };

  return (
    <div className="tema-marca relative grid min-h-screen bg-nieve text-tinta lg:grid-cols-[1.3fr_1fr]">
      <section className="relative hidden overflow-hidden border-r border-puna-linea lg:block">
        {escena
          ? <div className="absolute inset-0"><Relieve3D escena={escena} capa="relieve" className="h-full w-full" interactivo={false} lectura={false} /></div>
          : <img src="/relieve.svg" alt="" className="absolute inset-0 h-full w-full object-cover opacity-20 invert" />}
        <div className="pointer-events-none absolute inset-0 bg-gradient-to-t from-nieve via-transparent to-nieve/40" />
        <Link href="/inicio" className="absolute left-10 top-8 flex items-center gap-2">
          <Marca className="h-8 w-8" />
          <span className="text-[22px] font-extrabold tracking-[-0.02em]">RanchaAlerta</span>
        </Link>
        <div className="absolute bottom-12 left-10 max-w-lg animate-subir">
          <p className="rotulo-mono text-curva">Callejón de Huaylas, Áncash</p>
          <p className="mt-4 text-[44px] font-extrabold leading-[1] tracking-[-0.035em]">El clima de cada chacra, no el de toda la provincia.</p>
          <p className="mt-5 text-[16px] leading-relaxed text-tinta-suave">
            Estos son los cerros y valles reales entre Huaraz y Yungay. Con ellos calculamos el clima de cada chacra para avisar
            a tiempo de la rancha y las heladas.
          </p>
        </div>
      </section>
      <section className="flex items-center justify-center px-6 py-12">
        <form onSubmit={entrar} className="hoja w-full max-w-[380px] animate-subir p-8">
          <Link href="/inicio" className="mb-8 flex items-center gap-2 lg:hidden"><Marca /><span className="text-xl font-extrabold">RanchaAlerta</span></Link>
          <p className="rotulo-mono text-puna">Panel para instituciones</p>
          <h1 className="mt-2">Entrar</h1>
          <p className="mt-1 text-[14px] text-puna">Para asociaciones, técnicos de campo y coordinadores.</p>
          <label className="mt-8 block rotulo-mono text-tinta-suave" htmlFor="email">Correo</label>
          <input id="email" type="email" autoComplete="username" required value={email} onChange={(e) => setEmail(e.target.value)} className="campo mt-2" />
          <label className="mt-5 block rotulo-mono text-tinta-suave" htmlFor="pw">Contraseña</label>
          <input id="pw" type="password" autoComplete="current-password" required value={pw} onChange={(e) => setPw(e.target.value)} className="campo mt-2" />
          {error && <div className="mt-4"><Err texto={error} /></div>}
          <button type="submit" disabled={cargando} className="boton-tinta mt-7 w-full !py-3">{cargando ? 'Entrando…' : 'Entrar →'}</button>
          <p className="mt-8 text-[13px] leading-relaxed text-puna">Índice de riesgo agronómico. Los avisos meteorológicos oficiales son del Senamhi.</p>
        </form>
      </section>
    </div>
  );
}
