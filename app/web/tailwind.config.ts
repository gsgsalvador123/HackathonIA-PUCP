import type { Config } from 'tailwindcss';

const config: Config = {
  content: ['./src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        // Paleta andina: verde de chacra, tierra, cielo de altura
        chacra: { 50: '#f0f7f1', 100: '#dcecde', 200: '#b9d9be', 300: '#8bbf94', 400: '#5a9f67', 500: '#3b8249', 600: '#2b6838', 700: '#23532e', 800: '#1d4227', 900: '#163220', 950: '#0b1d12' },
        tierra: { 50: '#faf6f1', 100: '#f2e9dc', 200: '#e4d1b8', 300: '#d2b28c', 400: '#c0915f', 500: '#b07a45', 600: '#9a6439', 700: '#7d4f31', 800: '#66412d', 900: '#553728' },
        cielo: { 50: '#eff8ff', 100: '#dbeefe', 400: '#5aa9ec', 500: '#348ddb', 600: '#2470bb', 700: '#1f5a97' },
        riesgo: { alto: '#c2410c', medio: '#d97706', bajo: '#2f855a' },
      },
      fontFamily: { sans: ['var(--font-sans)', 'system-ui', 'sans-serif'] },
      boxShadow: { suave: '0 1px 2px rgba(16,24,16,.04), 0 4px 16px rgba(16,24,16,.06)' },
    },
  },
  plugins: [],
};
export default config;
