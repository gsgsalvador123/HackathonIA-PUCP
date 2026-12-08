import type { Metadata } from 'next';
import { Archivo, JetBrains_Mono, Source_Serif_4 } from 'next/font/google';
import 'maplibre-gl/dist/maplibre-gl.css';
import './globals.css';

const sans = Archivo({ subsets: ['latin'], weight: ['400', '500', '600', '700', '800'], variable: '--f-sans', display: 'swap' });
const mono = JetBrains_Mono({ subsets: ['latin'], weight: ['400', '500', '600'], variable: '--f-mono', display: 'swap' });
const topo = Source_Serif_4({ subsets: ['latin'], style: ['italic'], weight: ['400', '600'], variable: '--f-topo', display: 'swap' });

export const metadata: Metadata = {
  title: 'RanchaAlerta',
  description: 'Riesgo de rancha y heladas a 3 km para la papa del Callejón de Huaylas',
  robots: { index: false, follow: false },
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="es" className={`${sans.variable} ${mono.variable} ${topo.variable}`}>
      <body className="font-sans text-[15px]">{children}</body>
    </html>
  );
}
