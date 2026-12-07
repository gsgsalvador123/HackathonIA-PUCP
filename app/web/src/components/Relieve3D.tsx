'use client';

// Relieve 3D del dominio del modelo (70 × 35 celdas de 3 km) con three.js.
// La nube de puntos sigue el DEM real y se colorea con la salida del modelo; las partículas
// se mueven con el viento U, V a 10 m que predice el modelo para la hora elegida.

import { useEffect, useRef, useState } from 'react';
import * as THREE from 'three';
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js';
import type { Escena } from '@/lib/api';

export type Capa3D = 't' | 'rh' | 'riesgo' | 'viento' | 'relieve';

export interface Marca3D { lat: number; lon: number; color: string; etiqueta?: string }

interface Props {
  escena: Escena;
  capa?: Capa3D;
  viento?: boolean;
  marcas?: Marca3D[];
  autoRotar?: boolean;
  interactivo?: boolean;
  exageracion?: number;
  className?: string;
  lectura?: boolean;             // muestra el valor de la celda bajo el cursor
  leyenda?: boolean;
}

type Paleta = [number, [number, number, number]][];
const PALETAS: Record<Exclude<Capa3D, 'relieve'>, { pal: Paleta; rango: [number, number]; unidad: string }> = {
  t: { pal: [[0, [49, 54, 149]], [0.25, [69, 117, 180]], [0.5, [250, 248, 220]], [0.75, [244, 109, 67]], [1, [165, 0, 38]]], rango: [-6, 24], unidad: 'temperatura °C' },
  rh: { pal: [[0, [180, 120, 60]], [0.4, [235, 225, 190]], [0.7, [120, 190, 220]], [1, [8, 64, 160]]], rango: [20, 100], unidad: 'humedad %' },
  riesgo: { pal: [[0, [46, 160, 67]], [0.35, [234, 179, 8]], [0.7, [234, 88, 12]], [1, [185, 28, 28]]], rango: [0, 14], unidad: 'riesgo de rancha' },
  viento: { pal: [[0, [30, 45, 80]], [0.4, [94, 234, 212]], [0.75, [124, 200, 255]], [1, [255, 255, 255]]], rango: [0, 8], unidad: 'viento m/s' },
};
const RELIEVE: Paleta = [[0, [18, 30, 60]], [0.45, [40, 80, 140]], [0.75, [90, 160, 220]], [0.9, [124, 200, 255]], [1, [240, 248, 255]]];

function color(pal: Paleta, x: number): [number, number, number] {
  const v = Math.min(1, Math.max(0, x));
  for (let k = 1; k < pal.length; k++) {
    if (v <= pal[k][0]) {
      const [p0, c0] = pal[k - 1]; const [p1, c1] = pal[k];
      const f = (v - p0) / (p1 - p0 || 1);
      return [c0[0] + f * (c1[0] - c0[0]), c0[1] + f * (c1[1] - c0[1]), c0[2] + f * (c1[2] - c0[2])];
    }
  }
  return pal[pal.length - 1][1];
}

/** Interpolación bilineal en la grilla (fila 0 = sur). i en filas, j en columnas, en índices fraccionarios. */
function bilineal(a: number[], filas: number, cols: number, i: number, j: number) {
  const i0 = Math.max(0, Math.min(filas - 1, Math.floor(i))); const j0 = Math.max(0, Math.min(cols - 1, Math.floor(j)));
  const i1 = Math.min(filas - 1, i0 + 1); const j1 = Math.min(cols - 1, j0 + 1);
  const fi = Math.min(1, Math.max(0, i - i0)); const fj = Math.min(1, Math.max(0, j - j0));
  const v00 = a[i0 * cols + j0], v01 = a[i0 * cols + j1], v10 = a[i1 * cols + j0], v11 = a[i1 * cols + j1];
  return (v00 * (1 - fj) + v01 * fj) * (1 - fi) + (v10 * (1 - fj) + v11 * fj) * fi;
}

function valores(e: Escena, capa: Capa3D): number[] {
  if (capa === 't') return e.t;
  if (capa === 'rh') return e.rh;
  if (capa === 'riesgo') return e.riesgo;
  if (capa === 'viento') return e.u.map((u, k) => Math.hypot(u, e.v[k]));
  return e.dem;
}

const KM = 3;          // tamaño de celda
const SUB = 3;         // submuestreo visual de la nube de puntos

export default function Relieve3D({ escena, capa = 't', viento = true, marcas = [], autoRotar = true, interactivo = true,
  exageracion = 4.5, className = 'h-[520px]', lectura = true, leyenda = true }: Props) {
  const caja = useRef<HTMLDivElement>(null);
  const estado = useRef<{ actualizar?: (e: Escena, c: Capa3D, m: Marca3D[]) => void }>({});
  const [info, setInfo] = useState<{ x: number; y: number; texto: string } | null>(null);

  // Escena three.js: se crea una vez; los datos se actualizan sin recrear el renderer
  useEffect(() => {
    const el = caja.current;
    if (!el) return;
    const reducido = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true, powerPreference: 'high-performance' });
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    renderer.setClearColor(0x000000, 0);
    el.appendChild(renderer.domElement);
    renderer.domElement.style.display = 'block';

    const scene = new THREE.Scene();
    scene.fog = new THREE.FogExp2(0x070a12, 0.0028);
    const camara = new THREE.PerspectiveCamera(38, 1, 1, 2000);
    camara.position.set(-150, 135, -190);

    const controles = new OrbitControls(camara, renderer.domElement);
    controles.enableDamping = true;
    controles.dampingFactor = 0.06;
    controles.autoRotate = autoRotar && !reducido;
    controles.autoRotateSpeed = 0.45;
    controles.enablePan = false;
    controles.enableZoom = interactivo;
    controles.enableRotate = interactivo;
    controles.minDistance = 90;
    controles.maxDistance = 420;
    controles.maxPolarAngle = Math.PI * 0.47;
    controles.target.set(0, 8, 0);

    // Estrellas de fondo
    const nEst = 900;
    const est = new Float32Array(nEst * 3);
    for (let k = 0; k < nEst; k++) {
      const r = 700 + Math.random() * 400; const th = Math.random() * Math.PI * 2; const ph = Math.random() * Math.PI * 0.5;
      est.set([r * Math.cos(th) * Math.sin(ph), r * Math.cos(ph) + 40, r * Math.sin(th) * Math.sin(ph)], k * 3);
    }
    const gEst = new THREE.BufferGeometry(); gEst.setAttribute('position', new THREE.BufferAttribute(est, 3));
    const estrellas = new THREE.Points(gEst, new THREE.PointsMaterial({ color: 0xa9b8d6, size: 1.4, sizeAttenuation: false, transparent: true, opacity: 0.55, fog: false }));
    scene.add(estrellas);

    const grupo = new THREE.Group();
    scene.add(grupo);

    // Objetos que dependen de los datos
    let superficie: THREE.Mesh | null = null;
    let malla: THREE.LineSegments | null = null;
    let nube: THREE.Points | null = null;
    let particulas: THREE.Points | null = null;
    let postes: THREE.Group | null = null;
    let base: THREE.LineLoop | null = null;
    let datos: { e: Escena; alto: (i: number, j: number) => number; ancho: number; fondo: number; vals: number[]; capa: Capa3D } | null = null;
    let pos: Float32Array | null = null; let vida: Float32Array | null = null;
    const NP = 1800;

    const limpiar = (o: THREE.Object3D | null) => {
      if (!o) return;
      grupo.remove(o);
      o.traverse((x) => {
        const m = x as THREE.Mesh;
        m.geometry?.dispose();
        const mat = m.material as THREE.Material | THREE.Material[] | undefined;
        if (Array.isArray(mat)) mat.forEach((q) => q.dispose()); else mat?.dispose();
      });
    };

    const actualizar = (e: Escena, c: Capa3D, ms: Marca3D[]) => {
      const { filas, cols, dem } = e;
      const ancho = cols * KM; const fondo = filas * KM;
      const alto = (i: number, j: number) => (bilineal(dem, filas, cols, i, j) / 1000) * exageracion;
      const vals = valores(e, c);
      const conf = c === 'relieve' ? null : PALETAS[c];
      const demMax = Math.max(...dem);
      const colorDe = (i: number, j: number): [number, number, number] => conf
        ? color(conf.pal, (bilineal(vals, filas, cols, i, j) - conf.rango[0]) / (conf.rango[1] - conf.rango[0]))
        : color(RELIEVE, bilineal(dem, filas, cols, i, j) / demMax);
      // x: oeste → este; z: sur → norte (negativo hacia el norte para que el norte quede "al fondo")
      const X = (j: number) => (j / (cols - 1) - 0.5) * ancho;
      const Z = (i: number) => (0.5 - i / (filas - 1)) * fondo;

      // Superficie oscura (oculta lo que queda detrás) + malla tenue
      const nI = (filas - 1) * SUB + 1, nJ = (cols - 1) * SUB + 1;
      const g = new THREE.PlaneGeometry(ancho, fondo, nJ - 1, nI - 1);
      const p = g.attributes.position as THREE.BufferAttribute;
      const colS = new Float32Array(p.count * 3);
      for (let a = 0; a < nI; a++) {
        for (let b = 0; b < nJ; b++) {
          const k = a * nJ + b;
          const i = (nI - 1 - a) / SUB, j = b / SUB;      // la fila 0 del plano es el norte
          p.setXYZ(k, X(j), alto(i, j), Z(i));
          const [r, gg, bb] = colorDe(i, j);
          colS.set([(r / 255) * 0.16, (gg / 255) * 0.16, (bb / 255) * 0.16], k * 3);
        }
      }
      g.setAttribute('color', new THREE.BufferAttribute(colS, 3));
      g.computeVertexNormals();
      limpiar(superficie); limpiar(malla); limpiar(nube); limpiar(postes); limpiar(base);
      superficie = new THREE.Mesh(g, new THREE.MeshBasicMaterial({ vertexColors: true, side: THREE.DoubleSide }));
      grupo.add(superficie);
      malla = new THREE.LineSegments(new THREE.WireframeGeometry(g), new THREE.LineBasicMaterial({ color: 0x7cc8ff, transparent: true, opacity: 0.045 }));
      grupo.add(malla);

      // Nube de puntos coloreada por la variable del modelo
      const np = nI * nJ;
      const pp = new Float32Array(np * 3); const pc = new Float32Array(np * 3);
      for (let k = 0; k < np; k++) {
        pp[k * 3] = p.getX(k); pp[k * 3 + 1] = p.getY(k) + 0.25; pp[k * 3 + 2] = p.getZ(k);
        const a = Math.floor(k / nJ), b = k % nJ;
        const [r, gg, bb] = colorDe((nI - 1 - a) / SUB, b / SUB);
        pc.set([r / 255, gg / 255, bb / 255], k * 3);
      }
      const gn = new THREE.BufferGeometry();
      gn.setAttribute('position', new THREE.BufferAttribute(pp, 3));
      gn.setAttribute('color', new THREE.BufferAttribute(pc, 3));
      nube = new THREE.Points(gn, new THREE.PointsMaterial({ size: 1.25, vertexColors: true, transparent: true, opacity: 0.95,
        blending: THREE.AdditiveBlending, depthWrite: false }));
      grupo.add(nube);

      // Marco del dominio a nivel del mar
      const bg = new THREE.BufferGeometry().setFromPoints([
        new THREE.Vector3(-ancho / 2, 0, -fondo / 2), new THREE.Vector3(ancho / 2, 0, -fondo / 2),
        new THREE.Vector3(ancho / 2, 0, fondo / 2), new THREE.Vector3(-ancho / 2, 0, fondo / 2)]);
      base = new THREE.LineLoop(bg, new THREE.LineBasicMaterial({ color: 0x4a5670, transparent: true, opacity: 0.6 }));
      grupo.add(base);

      // Chacras: postes de luz sobre el relieve
      postes = new THREE.Group();
      const [la0, la1] = e.lat; const [lo0, lo1] = e.lon;
      ms.forEach((m) => {
        const i = ((m.lat - la0) / (la1 - la0)) * (filas - 1); const j = ((m.lon - lo0) / (lo1 - lo0)) * (cols - 1);
        if (i < 0 || i > filas - 1 || j < 0 || j > cols - 1) return;
        const y0 = alto(i, j); const col = new THREE.Color(m.color);
        const lg = new THREE.BufferGeometry().setFromPoints([new THREE.Vector3(X(j), y0, Z(i)), new THREE.Vector3(X(j), y0 + 9, Z(i))]);
        postes!.add(new THREE.Line(lg, new THREE.LineBasicMaterial({ color: col, transparent: true, opacity: 0.9 })));
        const s = new THREE.Mesh(new THREE.SphereGeometry(0.9, 10, 10), new THREE.MeshBasicMaterial({ color: col }));
        s.position.set(X(j), y0 + 9, Z(i));
        postes!.add(s);
      });
      grupo.add(postes);

      datos = { e, alto, ancho, fondo, vals, capa: c };

      // Partículas de viento (posición en índices de grilla)
      if (viento && !particulas) {
        pos = new Float32Array(NP * 2); vida = new Float32Array(NP);
        for (let k = 0; k < NP; k++) { pos[k * 2] = Math.random() * (filas - 1); pos[k * 2 + 1] = Math.random() * (cols - 1); vida[k] = Math.random() * 120; }
        const gp = new THREE.BufferGeometry();
        gp.setAttribute('position', new THREE.BufferAttribute(new Float32Array(NP * 3), 3));
        particulas = new THREE.Points(gp, new THREE.PointsMaterial({ color: 0xffffff, size: 0.9, transparent: true, opacity: 0.7,
          blending: THREE.AdditiveBlending, depthWrite: false }));
        scene.add(particulas);
      }
    };
    estado.current.actualizar = actualizar;

    // Lectura de la celda bajo el cursor
    const ray = new THREE.Raycaster(); const ptr = new THREE.Vector2();
    const mover = (ev: PointerEvent) => {
      if (!lectura || !superficie || !datos) return;
      const r = renderer.domElement.getBoundingClientRect();
      ptr.set(((ev.clientX - r.left) / r.width) * 2 - 1, -((ev.clientY - r.top) / r.height) * 2 + 1);
      ray.setFromCamera(ptr, camara);
      const hit = ray.intersectObject(superficie)[0];
      if (!hit) { setInfo(null); return; }
      const { e, ancho, fondo } = datos;
      const j = (hit.point.x / ancho + 0.5) * (e.cols - 1); const i = (0.5 - hit.point.z / fondo) * (e.filas - 1);
      const ii = Math.round(i), jj = Math.round(j); const k = ii * e.cols + jj;
      if (k < 0 || k >= e.dem.length) { setInfo(null); return; }
      const t = `${Math.round(e.dem[k])} m de altura · ${e.t[k].toFixed(1)} °C · humedad ${Math.round(e.rh[k])} % · viento ${(Math.hypot(e.u[k], e.v[k]) * 3.6).toFixed(0)} km/h`;
      setInfo({ x: ev.clientX - r.left, y: ev.clientY - r.top, texto: t });
    };
    const salir = () => setInfo(null);
    renderer.domElement.addEventListener('pointermove', mover);
    renderer.domElement.addEventListener('pointerleave', salir);

    const ajustar = () => {
      const w = el.clientWidth, h = el.clientHeight;
      renderer.setSize(w, h, false);
      renderer.domElement.style.width = '100%'; renderer.domElement.style.height = '100%';
      camara.aspect = w / Math.max(1, h);
      camara.updateProjectionMatrix();
    };
    const ro = new ResizeObserver(ajustar); ro.observe(el); ajustar();

    let raf = 0; let visible = true;
    const io = new IntersectionObserver(([x]) => { visible = x.isIntersecting; }); io.observe(el);
    const reloj = new THREE.Clock();
    const animar = () => {
      raf = requestAnimationFrame(animar);
      if (!visible) return;
      const dt = Math.min(0.05, reloj.getDelta());
      controles.update();
      estrellas.rotation.y += dt * 0.004;
      if (particulas && pos && vida && datos) {
        const { e, alto, ancho, fondo } = datos;
        const arr = (particulas.geometry.attributes.position as THREE.BufferAttribute).array as Float32Array;
        const paso = reducido ? 0 : dt * 0.9;           // celdas por (m/s · s)
        for (let k = 0; k < NP; k++) {
          let i = pos[k * 2], j = pos[k * 2 + 1];
          const u = bilineal(e.u, e.filas, e.cols, i, j), v = bilineal(e.v, e.filas, e.cols, i, j);
          i += v * paso; j += u * paso; vida[k] -= 1;
          if (vida[k] < 0 || i < 0 || i > e.filas - 1 || j < 0 || j > e.cols - 1) {
            i = Math.random() * (e.filas - 1); j = Math.random() * (e.cols - 1); vida[k] = 60 + Math.random() * 120;
          }
          pos[k * 2] = i; pos[k * 2 + 1] = j;
          arr[k * 3] = (j / (e.cols - 1) - 0.5) * ancho; arr[k * 3 + 1] = alto(i, j) + 1.6; arr[k * 3 + 2] = (0.5 - i / (e.filas - 1)) * fondo;
        }
        particulas.geometry.attributes.position.needsUpdate = true;
      }
      renderer.render(scene, camara);
    };
    animar();

    return () => {
      cancelAnimationFrame(raf); ro.disconnect(); io.disconnect();
      renderer.domElement.removeEventListener('pointermove', mover);
      renderer.domElement.removeEventListener('pointerleave', salir);
      controles.dispose();
      scene.traverse((x) => {
        const m = x as THREE.Mesh; m.geometry?.dispose();
        const mat = m.material as THREE.Material | THREE.Material[] | undefined;
        if (Array.isArray(mat)) mat.forEach((q) => q.dispose()); else mat?.dispose();
      });
      renderer.dispose();
      el.removeChild(renderer.domElement);
      estado.current = {};
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => { estado.current.actualizar?.(escena, capa, marcas); }, [escena, capa, marcas]);

  const conf = capa === 'relieve' ? null : PALETAS[capa];
  const grad = (pal: Paleta) => `linear-gradient(90deg,${pal.map(([p, c]) => `rgb(${c.join(',')}) ${p * 100}%`).join(',')})`;
  return (
    <div className={`relative overflow-hidden ${className}`}>
      <div ref={caja} className="absolute inset-0" aria-label="Relieve 3D del dominio del modelo" role="img" />
      {lectura && info && (
        <div className="pointer-events-none absolute z-10 whitespace-nowrap rounded border border-curva/40 bg-nieve/90 px-2.5 py-1.5 text-[13px] text-tinta"
          style={{ left: info.x + 14, top: info.y + 10 }}>{info.texto}</div>
      )}
      {conf && leyenda && (
        <div className="pointer-events-none absolute bottom-3 right-3 w-48">
          <div className="h-1.5 rounded-[1px]" style={{ background: grad(conf.pal) }} />
          <div className="mt-1 flex justify-between text-[12px] text-puna">
            <span>{conf.rango[0]}</span><span>{conf.unidad}</span><span>{conf.rango[1]}</span>
          </div>
        </div>
      )}
    </div>
  );
}
