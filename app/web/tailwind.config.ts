import type { Config } from 'tailwindcss';

// Colores del documento de diseño (RanchaAlerta Diseño UX/UI): panel claro (#F3EFE6, bordes #ECE6DA, marca
// #0E2A1F y lima #C6F25E). Portada y login usan el tema de marca oscuro (.tema-marca en globals.css).
// Los valores viven en variables CSS (canales RGB) para que Tailwind admita opacidad: bg-papel/80.
const v = (n: string) => `rgb(var(--c-${n}) / <alpha-value>)`;
const config: Config = {
  content: ['./src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        nieve: v('nieve'),
        papel: v('papel'),
        tinta: { DEFAULT: v('tinta'), suave: v('tinta-suave') },
        puna: { DEFAULT: v('puna'), clara: v('puna-clara'), linea: v('linea') },
        curva: { DEFAULT: v('curva'), clara: v('curva-clara') },
        glaciar: { DEFAULT: v('glaciar'), claro: v('glaciar-claro'), oscuro: v('glaciar-oscuro') },
        alto: { DEFAULT: v('alto'), claro: v('alto-claro') },
        medio: { DEFAULT: v('medio'), claro: v('medio-claro') },
        bajo: { DEFAULT: v('bajo'), claro: v('bajo-claro') },
        helada: { DEFAULT: v('helada'), claro: v('helada-claro') },
        lluvia: { DEFAULT: '#1B4C80', claro: '#D8E4F2' },
        marca: { DEFAULT: '#0E2A1F', lima: '#C6F25E', fondo: '#F3EFE6', borde: '#ECE6DA' },
        wa: { burbuja: '#D9FDD3', fondo: '#EFEAE2', boton: '#027EB5', barra: '#F0F2F5' },
      },
      fontFamily: {
        sans: ['var(--f-sans)', 'system-ui', 'sans-serif'],
        rotulo: ['var(--f-rotulo)', 'system-ui', 'sans-serif'],
        mono: ['var(--f-mono)', 'ui-monospace', 'monospace'],
        topo: ['var(--f-topo)', 'Georgia', 'serif'],
      },
      borderRadius: { DEFAULT: '12px', tarjeta: '18px' },
      boxShadow: { hoja: '0 1px 2px rgba(14,42,31,.04), 0 8px 24px -16px rgba(14,42,31,.18)' },
      keyframes: {
        subir: { '0%': { opacity: '0', transform: 'translateY(18px)' }, '100%': { opacity: '1', transform: 'none' } },
        parpadeo: { '0%,49%': { opacity: '1' }, '50%,100%': { opacity: '0' } },
        barrido: { '0%': { transform: 'translateX(-100%)' }, '100%': { transform: 'translateX(100%)' } },
        pulso: { '0%,100%': { opacity: '.35' }, '50%': { opacity: '1' } },
      },
      animation: {
        subir: 'subir .7s cubic-bezier(.2,.7,.2,1) both',
        parpadeo: 'parpadeo 1s steps(1) infinite',
        barrido: 'barrido 2.4s ease-in-out infinite',
        pulso: 'pulso 2.2s ease-in-out infinite',
      },
    },
  },
  plugins: [],
};
export default config;
