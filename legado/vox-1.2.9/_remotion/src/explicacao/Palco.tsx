import React from 'react';
import {useCurrentFrame} from 'remotion';
import {hex, misturar, rgba, tom} from '../comum';
import type {Tema} from './tipos';

export type Fundo = 'claro' | 'escuro' | 'noite' | 'cor';

/** Paleta de cada fundo: o texto e as superfícies mudam junto, para o modelo nunca ficar ilegível. */
export const temaDoFundo = (fundo: Fundo, corDestaque: string, fonteTitulo: string): Tema => {
  const destaque = hex(corDestaque);
  const comum = {fonteTitulo, fonteSerif: 'Playfair Display', fonteCorpo: 'Inter'};
  if (fundo === 'claro') {
    return {...comum, claro: true, texto: '#15161c', suave: 'rgba(21,22,28,0.62)', destaque,
            superficie: '#ffffff', borda: 'rgba(20,22,30,0.10)'};
  }
  return {...comum, claro: false, texto: '#f5f6fa', suave: 'rgba(245,246,250,0.68)', destaque,
          superficie: fundo === 'noite' ? 'rgba(18,24,46,0.78)' : 'rgba(255,255,255,0.07)',
          borda: 'rgba(255,255,255,0.16)'};
};

// pontos de luz deterministas (bokeh da cidade à noite): posição e tamanho fixos, sem Math.random no render
const BOKEH = Array.from({length: 26}, (_, i) => {
  const a = Math.sin(i * 12.9898) * 43758.5453;
  const r = (k: number) => Math.abs(Math.sin(a * (k + 1))) % 1;
  return {x: r(1) * 100, y: 38 + r(2) * 62, t: 0.4 + r(3) * 1.2, o: 0.12 + r(4) * 0.34, h: r(5)};
});

/** Cenário do painel: gradiente, luz, vinheta e grão. É tudo CSS/SVG (sem imagem), então o render é leve e
 *  o painel em faixa (`lugar: faixa`) pode cobrir a divisa da tela dividida com acabamento no lugar do chapado. */
export const Palco: React.FC<{
  fundo: Fundo; corDestaque: string; W: number; H: number; arredondar: number; leve?: boolean; children: React.ReactNode;
}> = ({fundo, corDestaque, W, H, arredondar, leve = false, children}) => {
  const frame = useCurrentFrame();
  const dest = hex(corDestaque);
  const deriva = Math.sin(frame / 90) * 2;               // a luz respira devagar: o painel nunca fica estático
  let fundoCss: string;
  if (fundo === 'claro') {
    fundoCss = `radial-gradient(120% 90% at ${50 + deriva}% -10%, #ffffff 0%, #f3efe8 46%, #e4ded3 100%)`;
  } else if (fundo === 'escuro') {
    fundoCss = `radial-gradient(110% 90% at ${50 + deriva}% 0%, #232a3d 0%, #121623 55%, #0a0c14 100%)`;
  } else if (fundo === 'noite') {
    fundoCss = `linear-gradient(180deg, #060a1d 0%, #0d1533 52%, #1b1f45 100%)`;
  } else {
    fundoCss = `radial-gradient(110% 90% at ${50 + deriva}% 0%, ${tom(dest, 0.12)} 0%, ${misturar(dest, '000000', 0.55)} 62%, ${misturar(dest, '000000', 0.8)} 100%)`;
  }
  return (
    <div style={{position: 'absolute', inset: 0, overflow: 'hidden', borderRadius: arredondar, background: fundoCss}}>
      {fundo === 'noite' ? (
        <svg width={W} height={H} style={{position: 'absolute', inset: 0}}>
          {BOKEH.map((b, i) => (
            <circle key={i} cx={(b.x / 100) * W} cy={(b.y / 100) * H} r={(b.t * H) / 55}
                    fill={b.h > 0.6 ? '#ffd9a0' : b.h > 0.3 ? '#9fc1ff' : '#fff'}
                    opacity={b.o * (0.75 + 0.25 * Math.sin(frame / 22 + i))} />
          ))}
        </svg>
      ) : null}
      {/* luz suave vinda do topo e sombra no pé: dão volume ao painel */}
      <div style={{position: 'absolute', inset: 0,
                   background: `radial-gradient(70% 55% at 50% 0%, ${rgba(dest, fundo === 'claro' ? 0.10 : 0.16)}, transparent 70%)`}} />
      <div style={{position: 'absolute', inset: 0, pointerEvents: 'none',
                   background: 'radial-gradient(120% 100% at 50% 40%, transparent 55%, rgba(0,0,0,0.30) 100%)'}} />
      {children}
      {/* grão: ruído fino por cima de tudo, muda a cada quadro como película (no acabamento leve não existe) */}
      {leve ? null : <svg width={W} height={H} style={{position: 'absolute', inset: 0, mixBlendMode: fundo === 'claro' ? 'multiply' : 'soft-light',
                                         opacity: fundo === 'claro' ? 0.10 : 0.18, pointerEvents: 'none'}}>
        <filter id="grao">
          <feTurbulence type="fractalNoise" baseFrequency="0.9" numOctaves="2" seed={frame % 12} stitchTiles="stitch" />
          <feColorMatrix type="saturate" values="0" />
        </filter>
        <rect width="100%" height="100%" filter="url(#grao)" />
      </svg>}
    </div>
  );
};
