import type { Config } from 'tailwindcss';

// Paleta de carta topográfica: nieve y papel, tinta, pardo de curvas de nivel, azul glaciar.
const config: Config = {
  content: ['./src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        nieve: '#ECEFEC',
        papel: '#F8F9F7',
        tinta: { DEFAULT: '#1E2A27', suave: '#3E4D48' },
        puna: { DEFAULT: '#6B7A72', clara: '#A7B2AB', linea: '#D5DBD6' },
        curva: { DEFAULT: '#97683F', clara: '#C9A783' },
        glaciar: { DEFAULT: '#3B6B7D', claro: '#DCE8EC', oscuro: '#274A57' },
        alto: { DEFAULT: '#B23A22', claro: '#F6E3DE' },
        medio: { DEFAULT: '#BF8418', claro: '#F7EDD6' },
        bajo: { DEFAULT: '#4C7A4D', claro: '#E2ECE0' },
        helada: { DEFAULT: '#4A3A9C', claro: '#E6E3F4' },
      },
      fontFamily: {
        sans: ['var(--f-sans)', 'system-ui', 'sans-serif'],
        rotulo: ['var(--f-rotulo)', 'var(--f-sans)', 'sans-serif'],
        topo: ['var(--f-topo)', 'Georgia', 'serif'],
      },
      borderRadius: { DEFAULT: '5px' },
      boxShadow: { hoja: '0 1px 0 rgba(30,42,39,.06), 0 8px 24px -12px rgba(30,42,39,.25)' },
    },
  },
  plugins: [],
};
export default config;
