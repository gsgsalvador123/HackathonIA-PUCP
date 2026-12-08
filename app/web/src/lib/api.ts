// Cliente de la API. Mismo origen (Next reescribe /api → FastAPI); la sesión es una cookie httpOnly.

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

export interface Escena {
  corrida: number; fuente: string; hora: number; utc: string; lima: string; filas: number; cols: number;
  lat: [number, number]; lon: [number, number];
  dem: number[]; t: number[]; rh: number[]; u: number[]; v: number[]; t_base: number[]; riesgo: number[];
}

export interface Productor {
  id: number; nombre: string; telefono: string; idioma: string; activo: boolean; consentimiento: string | null;
  registrado: string; estado_bot: string; parcelas: { id: number; nombre: string; variedad: string; altitud: number }[];
}

export interface NocheHelada { noche: number; tmin: number; tmin_sin_modelo: number; hora: string; nivel: string }
export interface Heladas {
  corrida: number; umbral_alerta: number; umbral_vigilancia: number;
  noches: { indice: number; etiqueta: string; area_helada_pct: number; area_vigilancia_pct: number; altitud_helada_m: number | null; tmin_dominio: number }[];
  chacras: (Parcela & { noches: NocheHelada[]; peor: number | null })[];
}

export interface CorridaHist {
  id: number; fuente: string; nota: string; estado: string; referencia: string; desde: string; hasta: string; creado: string;
  niveles: Record<Nivel, number>; niveles_sin_modelo: Record<Nivel, number>; heladas: number;
}

export interface Visita extends Parcela {
  reportes_pendientes: number; distancia_km: number; prioridad: number; motivos: string[]; tendencia: number; pidio_hablar: boolean;
}

export interface Reporte {
  id: number; parcela_id: number | null; lat: number; lon: number; tipo: string; estado: string; foto: boolean; creado: string;
  diagnostico: string | null; agricultor: string | null; telefono: string | null; caserio: string | null; distrito: string | null;
  altitud: number | null; celda: [number, number] | null; variedad: string | null; nivel: Nivel | null; porque: string | null;
  mensaje: string | null;
}

export interface Resumen {
  corrida_lima: string | null; fecha: string;
  pendientes: { tipo: 'fotos' | 'helada' | 'visitas'; n: number; titulo: string; texto: string; accion: string; href: string }[];
  dias: { etiqueta: string; ALTO: number; MEDIO: number; BAJO: number }[]; frase: string; visitas: Visita[];
  bot: { alertas: number; pidieron_hablar: number; eventos: { texto: string; t: string; urgente: boolean }[] };
}

export interface MsgWA {
  dir: 'in' | 'out'; texto: string; t: string; clave: string | null;
  extra: { imagen?: string; pie?: string; botones?: string[]; lista?: string[]; llamar?: string; en_cola?: boolean; foto?: boolean };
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
    try {
      const j = await r.json();
      msg = typeof j.detail === 'string' ? j.detail : Array.isArray(j.detail) ? 'Revisa los datos del formulario' : msg;
    } catch { /* sin cuerpo */ }
    if (r.status === 401 && typeof window !== 'undefined' && !path.includes('/auth/')) window.location.href = '/inicio';
    throw new ApiError(r.status, msg);
  }
  return r.json() as Promise<T>;
}

const post = <T,>(p: string, body: unknown) => req<T>(p, { method: 'POST', body: JSON.stringify(body) });
const patch = <T,>(p: string, body: unknown) => req<T>(p, { method: 'PATCH', body: JSON.stringify(body) });

export const api = {
  login: (email: string, password: string) => post<{ id: number; nombre: string; rol: string }>('/api/auth/login', { email, password }),
  logout: () => req('/api/auth/logout', { method: 'POST' }),
  me: () => req<{ id: number; nombre: string; email: string; rol: string }>('/api/auth/me'),
  kpis: () => req<Kpis>('/api/kpis'),
  parcelas: () => req<Parcela[]>('/api/parcelas'),
  parcela: (id: number) => req<{ parcela: Parcela; referencia: string; resultado: Resultado; resultado_base: Resultado;
    serie: PuntoSerie[]; serie_base: PuntoSerie[]; aplicaciones: { fecha: string; fuente: string }[] }>(`/api/parcelas/${id}`),
  meta: (id = 0) => req<Meta>(`/api/corridas/${id}/meta`),
  corridas: () => req<{ id: number; fuente: string; desde: string; hasta: string; nota: string; creado: string }[]>('/api/corridas'),
  nuevaCorrida: (modo: string, desde?: string, hasta?: string) =>
    post<{ id: number | null; nota: string; en_proceso: boolean }>('/api/corridas', { modo, desde, hasta }),
  comparador: () => req<{ pares: { parcela: Parcela; modelo: Resultado; base: Resultado }[] }>('/api/comparador'),
  visitas: () => req<Visita[]>('/api/tecnico/visitas'),
  resumen: () => req<Resumen>('/api/resumen'),
  reportes: () => req<Reporte[]>('/api/reportes'),
  vecinos: (id: number) => req<{ n: number; rumbo_viento: number; distancias_km: number[] }>(`/api/reportes/${id}/vecinos`),
  reportesGeo: () => req<GeoJSON.FeatureCollection>('/api/reportes/geo'),
  validar: (id: number, estado: 'confirmado' | 'descartado' | 'otra_foto', d: { nota?: string; visita?: string; avisar_vecinos?: boolean } = {}) =>
    patch<{ ok: boolean; alertas_vecinales: { parcela_id: number; distancia_km: number }[] }>(`/api/reportes/${id}`, { estado, ...d }),
  enviarAlertas: (todas = false) => post<{ enviadas: number }>(`/api/alertas/enviar?todas=${todas}`, {}),
  simular: (telefono: string, texto: string, extra: { lat?: number; lon?: number; foto?: boolean } = {}) =>
    post<{ respuestas: string[] }>('/api/simulador/mensaje', { telefono, texto, ...extra }),
  conversacion: (telefono: string) =>
    req<MsgWA[]>(`/api/simulador/conversacion?telefono=${encodeURIComponent(telefono)}`),
  escenario: (telefono: string, tipo: string) => post<{ ok?: boolean }>('/api/simulador/escenario', { telefono, tipo }),
  productores: () => req<Productor[]>('/api/agricultores'),
  crearProductor: (d: { nombre: string; telefono: string; idioma: string; consentimiento: boolean }) => post<Productor>('/api/agricultores', d),
  editarProductor: (id: number, d: Partial<{ nombre: string; idioma: string; activo: boolean }>) => patch<Productor>(`/api/agricultores/${id}`, d),
  crearChacra: (d: { agricultor_id: number; nombre: string; lat: number; lon: number; variedad: string; fecha_siembra?: string }) =>
    post<{ id: number }>('/api/parcelas', d),
  editarChacra: (id: number, d: Partial<{ nombre: string; lat: number; lon: number; variedad: string }>) => patch(`/api/parcelas/${id}`, d),
  registrarAplicacion: (id: number, fecha: string) => post(`/api/parcelas/${id}/aplicaciones`, { fecha }),
  aplicaciones: (id: number) => req<{ fecha: string; fuente: string }[]>(`/api/parcelas/${id}/aplicaciones`),
  heladas: () => req<Heladas>('/api/heladas'),
  historial: () => req<CorridaHist[]>('/api/historial'),
  contornos: () => req<GeoJSON.FeatureCollection>('/api/relieve/contornos'),
  escena: (id = 0, hora?: number) => req<Escena>(`/api/corridas/${id}/escena${hora != null ? `?hora=${hora}` : ''}`),
  escenaPublica: () => req<Escena>('/api/publico/escena'),
};

export const mapaUrl = (corrida: number, capa: string, hora: number, fuente: 'modelo' | 'base' = 'modelo') =>
  capa.startsWith('helada:')
    ? `/api/corridas/${corrida}/heladas.png?noche=${capa.split(':')[1]}&fuente=${fuente}`
    : `/api/corridas/${corrida}/mapa.png?capa=${capa}&hora=${hora}&fuente=${fuente}`;

export const NIVEL_UI: Record<Nivel, { texto: string; corto: string; color: string; fondo: string; hex: string; forma: string }> = {
  APLICAR: { texto: 'ALTO · conviene aplicar', corto: 'ALTO', color: 'text-alto', fondo: 'bg-alto-claro', hex: '#FF6B5B', forma: '▲' },
  VIGILAR: { texto: 'MEDIO · vigilar', corto: 'MEDIO', color: 'text-medio', fondo: 'bg-medio-claro', hex: '#FBBF24', forma: '●' },
  'NO HACE FALTA': { texto: 'BAJO · no hace falta', corto: 'BAJO', color: 'text-bajo', fondo: 'bg-bajo-claro', hex: '#34D399', forma: '✓' },
};

export const VARIEDADES: Record<string, string> = { yungay: 'Yungay', canchan: 'Canchán', unica: 'Única', nativa: 'Nativa', otra: 'Otra' };
