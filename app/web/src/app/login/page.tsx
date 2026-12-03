'use client';

import { useRouter } from 'next/navigation';
import { useState } from 'react';
import { api, ApiError } from '@/lib/api';
import { Error as Err, Marca } from '@/components/ui';

export default function Login() {
  const router = useRouter();
  const [email, setEmail] = useState('');
  const [pw, setPw] = useState('');
  const [error, setError] = useState('');
  const [cargando, setCargando] = useState(false);

  const entrar = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(''); setCargando(true);
    try { await api.login(email, pw); router.replace('/'); }
    catch (err) { setError(err instanceof ApiError ? err.message : 'No se pudo conectar con el servidor. Revisa que la API esté encendida.'); }
    finally { setCargando(false); }
  };

  return (
    <div className="grid min-h-screen bg-papel lg:grid-cols-[1.25fr_1fr]">
      <section className="relative hidden overflow-hidden border-r border-puna-linea bg-nieve lg:block">
        <img src="/relieve.svg" alt="" className="absolute inset-0 h-full w-full object-cover" />
        <div className="absolute left-10 top-10 flex items-center gap-2 rounded bg-papel/90 px-3 py-2"><Marca className="h-8 w-8" />
          <span className="font-rotulo text-2xl font-bold">RanchaAlerta</span></div>
        <div className="absolute bottom-10 left-10 max-w-md rounded border border-puna-linea bg-papel/95 p-6 shadow-hoja">
          <p className="font-rotulo text-[40px] font-semibold leading-[1.05]">El clima de cada chacra, no el de toda la provincia.</p>
          <p className="mt-4 text-[15px] leading-relaxed text-tinta-suave">
            Estas curvas son el relieve real entre Huaraz y Yungay, de 115 a 5 780 m. Nuestro modelo usa ese relieve para
            bajar el pronóstico global de 27 km a celdas de 3 km y avisar a tiempo de la rancha y las heladas.
          </p>
        </div>
        <p className="topo absolute right-10 top-[30%] bg-nieve/80 px-1 text-[17px] text-curva">Cordillera Blanca</p>
        <p className="topo absolute left-[30%] top-[48%] bg-nieve/80 px-1 text-[17px] text-curva">Callejón de Huaylas</p>
      </section>
      <section className="flex items-center justify-center px-6 py-12">
        <form onSubmit={entrar} className="w-full max-w-[360px]">
          <div className="mb-10 flex items-center gap-2 lg:hidden"><Marca /><span className="font-rotulo text-xl font-bold">RanchaAlerta</span></div>
          <h1>Entrar al panel</h1>
          <p className="mt-1 text-puna">Para asociaciones, técnicos de campo y coordinadores.</p>
          <label className="mt-8 block font-rotulo text-[15px] font-medium" htmlFor="email">Correo</label>
          <input id="email" type="email" autoComplete="username" required value={email} onChange={(e) => setEmail(e.target.value)} className="campo mt-1" />
          <label className="mt-4 block font-rotulo text-[15px] font-medium" htmlFor="pw">Contraseña</label>
          <input id="pw" type="password" autoComplete="current-password" required value={pw} onChange={(e) => setPw(e.target.value)} className="campo mt-1" />
          {error && <div className="mt-4"><Err texto={error} /></div>}
          <button type="submit" disabled={cargando} className="boton-tinta mt-6 w-full py-2.5">{cargando ? 'Entrando' : 'Entrar'}</button>
          <p className="mt-8 text-xs leading-relaxed text-puna">Índice de riesgo agronómico. Los avisos meteorológicos oficiales son del Senamhi.</p>
        </form>
      </section>
    </div>
  );
}
