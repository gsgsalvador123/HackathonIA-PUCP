import type { Metadata } from 'next';
import { Inter, JetBrains_Mono, Space_Grotesk } from 'next/font/google';
import 'maplibre-gl/dist/maplibre-gl.css';
import './globals.css';

const sans = Inter({ subsets: ['latin'], weight: ['400', '500', '600', '700'], variable: '--f-sans', display: 'swap' });
const rotulo = Space_Grotesk({ subsets: ['latin'], weight: ['500', '600', '700'], variable: '--f-rotulo', display: 'swap' });
const mono = JetBrains_Mono({ subsets: ['latin'], weight: ['400', '500', '600'], variable: '--f-mono', display: 'swap' });

export const metadata: Metadata = {
  title: 'RanchaAlerta',
  description: 'Riesgo de rancha y heladas a 3 km para la papa del Callejón de Huaylas',
  robots: { index: false, follow: false },
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="es" className={`${sans.variable} ${rotulo.variable} ${mono.variable}`}>
      <body className="font-sans text-[15px]">{children}</body>
    </html>
  );
}
