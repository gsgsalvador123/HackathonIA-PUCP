import type { Config } from 'tailwindcss';

// Paleta "glaciar nocturno": fondo azul noche, texto claro, acento azul hielo (curva) y turquesa (glaciar).
// Los nombres de los tokens se mantienen para no tocar cada componente.
const config: Config = {
  content: ['./src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        nieve: '#070A12',
        papel: '#0D1220',
        tinta: { DEFAULT: '#E9EEF7', suave: '#B3BDCF' },
        puna: { DEFAULT: '#8290A8', clara: '#4A5670', linea: '#1A2235' },
        curva: { DEFAULT: '#7CC8FF', clara: '#3E7FB0' },
        glaciar: { DEFAULT: '#5EEAD4', claro: '#0B2A2A', oscuro: '#99F6E4' },
        alto: { DEFAULT: '#FF6B5B', claro: '#2E1218' },
        medio: { DEFAULT: '#FBBF24', claro: '#2B2210' },
        bajo: { DEFAULT: '#34D399', claro: '#0C2420' },
        helada: { DEFAULT: '#C4B5FD', claro: '#1B1838' },
      },
      fontFamily: {
        sans: ['var(--f-sans)', 'system-ui', 'sans-serif'],
        rotulo: ['var(--f-sans)', 'system-ui', 'sans-serif'],
        mono: ['var(--f-mono)', 'ui-monospace', 'monospace'],
        topo: ['var(--f-topo)', 'Georgia', 'serif'],
      },
      borderRadius: { DEFAULT: '4px' },
      boxShadow: { hoja: '0 0 0 1px rgba(124,200,255,.03), 0 18px 40px -24px rgba(0,0,0,.9)' },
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
