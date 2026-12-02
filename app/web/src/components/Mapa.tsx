'use client';

import maplibregl, { type Map as MLMap } from 'maplibre-gl';
import { useEffect, useRef } from 'react';
import { mapaUrl, NIVEL_UI, type Meta, type Parcela } from '@/lib/api';

interface Props {
  meta: Meta;
  capa: string;
  hora: number;
  fuente?: 'modelo' | 'base';
  parcelas?: Parcela[];
  nivelDe?: (p: Parcela) => Parcela['nivel'];
  onSelect?: (id: number) => void;
  className?: string;
  sincronizar?: (m: MLMap) => void;
}

const ESTILO: maplibregl.StyleSpecification = {
  version: 8,
  sources: {
    // Prototipo: teselas públicas de OSM (uso moderado). Producción: teselas propias o proveedor con clave.
    base: {
      type: 'raster', tileSize: 256, maxzoom: 17,
      tiles: ['https://tile.openstreetmap.org/{z}/{x}/{y}.png'],
      attribution: '© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
    },
    relieve: {
      type: 'raster', tileSize: 256, maxzoom: 13,
      tiles: ['https://server.arcgisonline.com/ArcGIS/rest/services/Elevation/World_Hillshade/MapServer/tile/{z}/{y}/{x}'],
      attribution: 'Relieve © Esri',
    },
  },
  layers: [
    { id: 'base', type: 'raster', source: 'base', paint: { 'raster-saturation': -0.75, 'raster-brightness-min': 0.12, 'raster-contrast': -0.1 } },
    { id: 'relieve', type: 'raster', source: 'relieve', paint: { 'raster-opacity': 0.35 } },
  ],
};

export default function Mapa({ meta, capa, hora, fuente = 'modelo', parcelas = [], nivelDe, onSelect, className = 'h-[520px]', sincronizar }: Props) {
  const div = useRef<HTMLDivElement>(null);
  const mapa = useRef<MLMap | null>(null);
  const marcadores = useRef<maplibregl.Marker[]>([]);
  const urlActual = useRef('');

  useEffect(() => {
    if (!div.current) return;
    const [lo0, lo1] = meta.dominio.lon; const [la0, la1] = meta.dominio.lat;
    const m = new maplibregl.Map({
      container: div.current, style: ESTILO, attributionControl: { compact: true },
      bounds: [[lo0, la0], [lo1, la1]], fitBoundsOptions: { padding: 20 }, maxZoom: 13, minZoom: 7,
    });
    m.addControl(new maplibregl.NavigationControl({ showCompass: false }), 'top-right');
    m.on('load', () => {
      urlActual.current = mapaUrl(meta.id, capa, hora, fuente);
      m.addSource('capa', { type: 'image', url: urlActual.current, coordinates: meta.esquinas as any });
      m.addLayer({ id: 'capa', type: 'raster', source: 'capa', paint: { 'raster-opacity': 0.78, 'raster-resampling': 'linear' } });
    });
    mapa.current = m;
    sincronizar?.(m);
    return () => { m.remove(); mapa.current = null; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [meta.id]);

  useEffect(() => {
    const m = mapa.current;
    if (!m) return;
    const actualizar = () => {
      const url = mapaUrl(meta.id, capa, hora, fuente);
      if (url === urlActual.current) return;          // evita pedir dos veces la misma imagen
      urlActual.current = url;
      const src = m.getSource('capa') as maplibregl.ImageSource | undefined;
      src?.updateImage({ url, coordinates: meta.esquinas as any });
    };
    if (m.isStyleLoaded() && m.getSource('capa')) actualizar(); else m.once('load', actualizar);
  }, [capa, hora, fuente, meta]);

  useEffect(() => {
    const m = mapa.current;
    if (!m) return;
    marcadores.current.forEach((x) => x.remove());
    marcadores.current = parcelas.map((p) => {
      const nivel = nivelDe ? nivelDe(p) : p.nivel;
      const el = document.createElement('button');
      el.className = 'h-4 w-4 rounded-full ring-[3px] ring-white shadow-md transition hover:scale-125';
      el.style.background = nivel ? NIVEL_UI[nivel].punto : '#78716c';
      el.setAttribute('aria-label', p.nombre);
      el.onclick = (e) => { e.stopPropagation(); onSelect?.(p.id); };
      const pop = new maplibregl.Popup({ offset: 12, closeButton: false }).setText(`${p.nombre} · ${p.altitud} m`);
      el.onmouseenter = () => pop.setLngLat([p.lon, p.lat]).addTo(m);
      el.onmouseleave = () => pop.remove();
      return new maplibregl.Marker({ element: el }).setLngLat([p.lon, p.lat]).addTo(m);
    });
  }, [parcelas, nivelDe, onSelect]);

  return <div ref={div} className={`overflow-hidden rounded-2xl ${className}`} />;
}
