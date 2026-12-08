'use client';

import maplibregl, { type Map as MLMap } from 'maplibre-gl';
import { useEffect, useRef } from 'react';
import { api, mapaUrl, NIVEL_UI, type Meta, type Parcela } from '@/lib/api';

interface Props {
  meta: Meta;
  capa?: string | null;                     // riesgo | T | RH | viento | helada:<noche> | null (sin capa)
  hora?: number;
  fuente?: 'modelo' | 'base';
  parcelas?: Parcela[];
  nivelDe?: (p: Parcela) => Parcela['nivel'];
  colorDe?: (p: Parcela) => string;
  onSelect?: (id: number) => void;
  seleccion?: number | null;
  geo?: GeoJSON.FeatureCollection | null;   // capa vectorial extra (reportes, alertas vecinales)
  elegir?: { lat: number | null; lon: number | null; onPick: (lat: number, lon: number) => void } | null;
  className?: string;
}

// Base cartográfica nocturna: Esri World Dark Gray (base + rótulos) y sombreado de relieve, sin clave.
// Producción: teselas propias o proveedor con clave.
const ESRI = 'https://server.arcgisonline.com/ArcGIS/rest/services';
const ESTILO: maplibregl.StyleSpecification = {
  version: 8,
  sources: {
    base: { type: 'raster', tileSize: 256, maxzoom: 16, tiles: [`${ESRI}/Canvas/World_Dark_Gray_Base/MapServer/tile/{z}/{y}/{x}`],
      attribution: 'Mapa base © Esri, HERE, Garmin, © OpenStreetMap' },
    rotulos: { type: 'raster', tileSize: 256, maxzoom: 16, tiles: [`${ESRI}/Canvas/World_Dark_Gray_Reference/MapServer/tile/{z}/{y}/{x}`] },
    relieve: { type: 'raster', tileSize: 256, maxzoom: 13, tiles: [`${ESRI}/Elevation/World_Hillshade/MapServer/tile/{z}/{y}/{x}`],
      attribution: 'Relieve © Esri' },
  },
  layers: [
    { id: 'fondo', type: 'background', paint: { 'background-color': '#070A12' } },
    { id: 'base', type: 'raster', source: 'base', paint: { 'raster-opacity': 0.9 } },
    { id: 'relieve', type: 'raster', source: 'relieve', paint: { 'raster-opacity': 0.28, 'raster-brightness-max': 0.5 } },
    { id: 'rotulos', type: 'raster', source: 'rotulos', paint: { 'raster-opacity': 0.85 } },
  ],
};

let _contornos: Promise<GeoJSON.FeatureCollection> | null = null;
const contornos = () => (_contornos ??= api.contornos());

export default function Mapa({ meta, capa = 'riesgo', hora = 0, fuente = 'modelo', parcelas = [], nivelDe, colorDe,
  onSelect, seleccion, geo, elegir, className = 'h-[560px]' }: Props) {
  const div = useRef<HTMLDivElement>(null);
  const mapa = useRef<MLMap | null>(null);
  const marcas = useRef<maplibregl.Marker[]>([]);
  const pin = useRef<maplibregl.Marker | null>(null);
  const url = useRef('');
  const listo = useRef(false);

  useEffect(() => {
    if (!div.current) return;
    const [lo0, lo1] = meta.dominio.lon; const [la0, la1] = meta.dominio.lat;
    const m = new maplibregl.Map({ container: div.current, style: ESTILO, attributionControl: { compact: true },
      bounds: [[lo0, la0], [lo1, la1]], fitBoundsOptions: { padding: 24 }, maxZoom: 14, minZoom: 7 });
    m.addControl(new maplibregl.NavigationControl({ showCompass: false }), 'top-right');
    m.addControl(new maplibregl.ScaleControl({ unit: 'metric' }), 'bottom-left');
    m.on('load', () => {
      if (capa) ponerCapa(m, mapaUrl(meta.id, capa, hora, fuente));
      contornos().then((g) => {
        if (!m.getStyle()) return;
        m.addSource('curvas', { type: 'geojson', data: g });
        m.addLayer({ id: 'curvas', type: 'line', source: 'curvas',
          paint: { 'line-color': '#7CC8FF', 'line-width': ['case', ['get', 'maestra'], 1.1, 0.45], 'line-opacity': ['case', ['get', 'maestra'], 0.45, 0.16] } });
      }).catch(() => null);
      m.addSource('extra', { type: 'geojson', data: geo ?? { type: 'FeatureCollection', features: [] } });
      m.addLayer({ id: 'extra-lineas', type: 'line', source: 'extra', filter: ['==', ['geometry-type'], 'LineString'],
        paint: { 'line-color': '#FF6B5B', 'line-width': 1.6, 'line-dasharray': [2, 1.5] } });
      m.addLayer({ id: 'extra-puntos', type: 'circle', source: 'extra', filter: ['==', ['geometry-type'], 'Point'],
        paint: { 'circle-radius': 7, 'circle-stroke-width': 2, 'circle-stroke-color': '#070A12',
          'circle-color': ['match', ['get', 'estado'], 'confirmado', '#FF6B5B', 'descartado', '#4A5670', '#FBBF24'] } });
      listo.current = true;
      m.fire('ra:listo');
    });
    if (elegir) {
      m.getCanvas().style.cursor = 'crosshair';
      m.on('click', (e) => elegir.onPick(+e.lngLat.lat.toFixed(5), +e.lngLat.lng.toFixed(5)));
    }
    mapa.current = m;
    return () => { listo.current = false; m.remove(); mapa.current = null; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [meta.id]);

  // La capa del modelo (PNG 70×35) se crea recién cuando hay algo que mostrar, debajo de las curvas de nivel
  const ponerCapa = (m: MLMap, u: string) => {
    url.current = u;
    m.addSource('capa', { type: 'image', url: u, coordinates: meta.esquinas as never });
    m.addLayer({ id: 'capa', type: 'raster', source: 'capa', paint: { 'raster-opacity': 0.7, 'raster-resampling': 'nearest' } },
      m.getLayer('curvas') ? 'curvas' : undefined);
  };

  const cuandoListo = (f: (m: MLMap) => void) => {
    const m = mapa.current;
    if (!m) return;
    if (listo.current) f(m); else m.once('ra:listo' as never, () => f(m));
  };

  useEffect(() => cuandoListo((m) => {
    if (!capa) { if (m.getLayer('capa')) m.setPaintProperty('capa', 'raster-opacity', 0); return; }
    const nuevo = mapaUrl(meta.id, capa, hora, fuente);
    if (!m.getSource('capa')) { ponerCapa(m, nuevo); return; }
    m.setPaintProperty('capa', 'raster-opacity', 0.74);
    if (nuevo === url.current) return;
    url.current = nuevo;
    (m.getSource('capa') as maplibregl.ImageSource).updateImage({ url: nuevo, coordinates: meta.esquinas as never });
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }), [capa, hora, fuente, meta]);

  useEffect(() => cuandoListo((m) => {
    (m.getSource('extra') as maplibregl.GeoJSONSource).setData(geo ?? { type: 'FeatureCollection', features: [] });
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }), [geo]);

  useEffect(() => {
    const m = mapa.current;
    if (!m) return;
    marcas.current.forEach((x) => x.remove());
    marcas.current = parcelas.map((p) => {
      const nivel = nivelDe ? nivelDe(p) : p.nivel;
      const color = colorDe ? colorDe(p) : nivel ? NIVEL_UI[nivel].hex : '#8290A8';
      const el = document.createElement('button');
      el.type = 'button';
      const sel = seleccion === p.id;
      el.style.cssText = `width:${sel ? 18 : 13}px;height:${sel ? 18 : 13}px;background:${color};border:2px solid #070A12;`
        + `outline:${sel ? '2px solid #7CC8FF' : 'none'};border-radius:2px;transform:rotate(45deg);cursor:pointer;box-shadow:0 0 10px ${color}99`;
      el.setAttribute('aria-label', `${p.nombre}, ${p.altitud} m`);
      el.onclick = (e) => { e.stopPropagation(); onSelect?.(p.id); };
      const pop = new maplibregl.Popup({ offset: 12, closeButton: false });
      pop.setHTML(`<span style="font-family:var(--f-topo);font-style:italic">${p.nombre.replace(/[<>&]/g, '')}</span><br><span style="color:#8290A8;font-size:12px;font-family:var(--f-mono)">${p.altitud} m</span>`);
      el.onmouseenter = () => pop.setLngLat([p.lon, p.lat]).addTo(m);
      el.onmouseleave = () => pop.remove();
      return new maplibregl.Marker({ element: el }).setLngLat([p.lon, p.lat]).addTo(m);
    });
  }, [parcelas, nivelDe, colorDe, onSelect, seleccion]);

  useEffect(() => {
    const m = mapa.current;
    if (!m || !elegir) return;
    if (elegir.lat == null || elegir.lon == null) { pin.current?.remove(); pin.current = null; return; }
    if (!pin.current) pin.current = new maplibregl.Marker({ color: '#7CC8FF' }).setLngLat([elegir.lon, elegir.lat]).addTo(m);
    else pin.current.setLngLat([elegir.lon, elegir.lat]);
  }, [elegir]);

  return <div ref={div} className={`overflow-hidden rounded border border-puna-linea ${className}`} />;
}
