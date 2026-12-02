// Cliente de la API. Misma origen (Next reescribe /api → FastAPI); la sesión es una cookie httpOnly.

export type Nivel = 'APLICAR' | 'VIGILAR' | 'NO HACE FALTA';

export interface Ventana { inicio: string; fin: string; horas: number; viento_kmh: number; t_media: number; texto: string }
export interface Helada { nivel: string; t_min: number; hora: string; texto?: string }

export interface Parcela {
  id: number; nombre: string; lat: number; lon: number; altitud: number; variedad: string; clase: string;
  caserio: string | null; distrito: string | null; agricultor: string; idioma: string; activo: boolean;
  nivel: Nivel | null; acumulado: number | null; nivel_base: Nivel | null; ventana: Ventana | null; helada: Helada | null;
}

export interface Resultado {
  rancha: { nivel: Nivel; acumulado: number; proyectado_3d: number; umbral: number; dias_desde_aplicacion: number | null };
  dias: { fecha: string; bu: number; racha_max_h: number; t_media_racha: number | null }[];
  porque: string; ventana: Ventana[]; helada: Helada | null;
}

export interface PuntoSerie { t: string; rh: number; t_c: number; viento: number; lluvia: number | null }

export interface Kpis {
  productores_activos: number; parcelas: number; riesgo_alto: number; pct_riesgo_alto: number; vigilar: number;
  alertas_enviadas: number; fumigaciones_reportadas: number; fumigaciones_evitadas_estimadas: number;
  reportes_pendientes: number; corrida: { id: number; fuente: string; nota: string; referencia_lima: string } | null;
}

export interface Meta {
  id: number; fuente: string; nota: string; referencia: string; referencia_lima: string;
  horas: { utc: string; lima: string }[]; esquinas: [number, number][];
  rangos: Record<string, [number, number]>; dominio: { lat: [number, number]; lon: [number, number] };
}

export class ApiError extends Error {
  constructor(public status: number, message: string) { super(message); }
}

async function req<T>(path: string, init: RequestInit = {}): Promise<T> {
  const r = await fetch(path, {
    ...init,
    credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json', 'X-RA-CSRF': '1', ...(init.headers || {}) },
  });
  if (!r.ok) {
    let msg = r.statusText;
    try { msg = (await r.json()).detail ?? msg; } catch { /* sin cuerpo */ }
    if (r.status === 401 && typeof window !== 'undefined' && !path.includes('/auth/')) window.location.href = '/login';
    throw new ApiError(r.status, typeof msg === 'string' ? msg : 'Error');
  }
  return r.json() as Promise<T>;
}

export const api = {
  login: (email: string, password: string) =>
    req<{ id: number; nombre: string; rol: string }>('/api/auth/login', { method: 'POST', body: JSON.stringify({ email, password }) }),
  logout: () => req('/api/auth/logout', { method: 'POST' }),
  me: () => req<{ id: number; nombre: string; email: string; rol: string }>('/api/auth/me'),
  kpis: () => req<Kpis>('/api/kpis'),
  parcelas: () => req<Parcela[]>('/api/parcelas'),
  parcela: (id: number) => req<{ parcela: Parcela; referencia: string; resultado: Resultado; resultado_base: Resultado;
    serie: PuntoSerie[]; serie_base: PuntoSerie[]; aplicaciones: { fecha: string; fuente: string }[] }>(`/api/parcelas/${id}`),
  meta: (id = 0) => req<Meta>(`/api/corridas/${id}/meta`),
  corridas: () => req<{ id: number; fuente: string; desde: string; hasta: string; nota: string; creado: string }[]>('/api/corridas'),
  nuevaCorrida: (modo: string, desde?: string, hasta?: string) =>
    req<{ id: number | null; nota: string; en_proceso: boolean }>('/api/corridas', { method: 'POST', body: JSON.stringify({ modo, desde, hasta }) }),
  comparador: () => req<{ pares: { parcela: Parcela; modelo: Resultado; base: Resultado }[] }>('/api/comparador'),
  visitas: () => req<(Parcela & { reportes_pendientes: number; distancia_km: number; prioridad: number })[]>('/api/tecnico/visitas'),
  reportes: () => req<{ id: number; parcela_id: number | null; tipo: string; estado: string; foto: boolean; creado: string }[]>('/api/reportes'),
  validar: (id: number, estado: 'confirmado' | 'descartado') =>
    req<{ ok: boolean; alertas_vecinales: { parcela_id: number; distancia_km: number }[] }>(`/api/reportes/${id}`, { method: 'PATCH', body: JSON.stringify({ estado }) }),
  enviarAlertas: (todas = false) => req<{ enviadas: number }>(`/api/alertas/enviar?todas=${todas}`, { method: 'POST' }),
  simular: (telefono: string, texto: string, extra: { lat?: number; lon?: number; foto?: boolean } = {}) =>
    req<{ respuestas: string[] }>('/api/simulador/mensaje', { method: 'POST', body: JSON.stringify({ telefono, texto, ...extra }) }),
  conversacion: (telefono: string) =>
    req<{ dir: 'in' | 'out'; texto: string; t: string }[]>(`/api/simulador/conversacion?telefono=${encodeURIComponent(telefono)}`),
};

export const mapaUrl = (corrida: number, capa: string, hora: number, fuente: 'modelo' | 'base' = 'modelo') =>
  `/api/corridas/${corrida}/mapa.png?capa=${capa}&hora=${hora}&fuente=${fuente}`;

export const NIVEL_UI: Record<Nivel, { etiqueta: string; color: string; fondo: string; punto: string }> = {
  APLICAR: { etiqueta: 'Alto · aplicar', color: 'text-orange-800', fondo: 'bg-orange-50 ring-orange-200', punto: '#c2410c' },
  VIGILAR: { etiqueta: 'Medio · vigilar', color: 'text-amber-800', fondo: 'bg-amber-50 ring-amber-200', punto: '#d97706' },
  'NO HACE FALTA': { etiqueta: 'Bajo', color: 'text-chacra-800', fondo: 'bg-chacra-50 ring-chacra-200', punto: '#2f855a' },
};
