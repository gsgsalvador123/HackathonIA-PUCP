import type { Metadata } from 'next';
import { Barlow, Barlow_Condensed, Source_Serif_4 } from 'next/font/google';
import 'maplibre-gl/dist/maplibre-gl.css';
import './globals.css';

const sans = Barlow({ subsets: ['latin'], weight: ['400', '500', '600'], variable: '--f-sans', display: 'swap' });
const rotulo = Barlow_Condensed({ subsets: ['latin'], weight: ['500', '600', '700'], variable: '--f-rotulo', display: 'swap' });
const topo = Source_Serif_4({ subsets: ['latin'], style: ['italic'], weight: ['400', '600'], variable: '--f-topo', display: 'swap' });

export const metadata: Metadata = {
  title: 'RanchaAlerta',
  description: 'Riesgo de rancha y heladas a 3 km para la papa del Callejón de Huaylas',
  robots: { index: false, follow: false },
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="es" className={`${sans.variable} ${rotulo.variable} ${topo.variable}`}>
      <body className="font-sans text-[15px]">{children}</body>
    </html>
  );
}
