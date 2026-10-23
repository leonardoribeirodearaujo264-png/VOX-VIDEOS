import React from 'react';
import {rgba} from '../../../comum';
import type {Tema} from '../../tipos';
import {definirMarca} from './marcas';

/** Superelipse (n = 5): o "squircle" dos ícones de aplicativo, em viewBox 100. Calculado uma vez. */
export const SQUIRCLE = (() => {
  const n = 5, pts: string[] = [];
  for (let i = 0; i < 96; i++) {
    const a = (i / 96) * Math.PI * 2;
    const c = Math.cos(a), s = Math.sin(a);
    pts.push(`${(50 + 50 * Math.sign(c) * Math.abs(c) ** (2 / n)).toFixed(2)} ${(50 + 50 * Math.sign(s) * Math.abs(s) ** (2 / n)).toFixed(2)}`);
  }
  return `M${pts.join('L')}Z`;
})();

export interface AppIconeProps {
  marca: string;
  tamanho: number;
  /** identificador único na cena (gradientes SVG não podem repetir id) */
  uid: string;
  tema: Tema;
  /** 0..1: varredura de brilho que cruza o ícone depois que ele chega (null = sem varredura) */
  brilho?: number | null;
}

/** Ícone de aplicativo com acabamento realista: squircle com gradiente de marca, cúpula de brilho especular no
 *  topo, luz de baixo, borda de luz, glifo com leve relevo, e sombra de contato + ambiente (mais forte no escuro).
 *  Só desenha; a animação (entrada, pulso) vem de fora. */
export const AppIcone: React.FC<AppIconeProps> = ({marca, tamanho, uid, tema, brilho = null}) => {
  const def = definirMarca(marca);
  const claro = tema.claro;
  const sombraCss = claro
    ? `drop-shadow(0 ${tamanho * 0.035}px ${tamanho * 0.04}px rgba(16,24,48,.30)) drop-shadow(0 ${tamanho * 0.12}px ${tamanho * 0.16}px rgba(16,24,48,.22))`
    : `drop-shadow(0 ${tamanho * 0.035}px ${tamanho * 0.04}px rgba(0,0,0,.55)) drop-shadow(0 ${tamanho * 0.14}px ${tamanho * 0.2}px rgba(0,0,0,.5)) drop-shadow(0 0 ${tamanho * 0.22}px ${rgba(def.base, 0.28)})`;
  const g = (s: string) => `${uid}-${s}`;
  return (
    <div style={{width: tamanho, height: tamanho, filter: sombraCss}}>
      <svg width={tamanho} height={tamanho} viewBox="0 0 100 100" style={{display: 'block', overflow: 'visible'}}>
        <defs>
          <clipPath id={g('c')}><path d={SQUIRCLE} /></clipPath>
          <linearGradient id={g('f')} x1="0" y1="0" x2="0" y2="1">
            <stop offset="0" stopColor={def.topo} /><stop offset="1" stopColor={def.base} />
          </linearGradient>
          {def.radial ? (
            <radialGradient id={g('r')} cx={def.radial.cx} cy={def.radial.cy} r={def.radial.r}>
              {def.radial.paradas.map(([o, c]) => <stop key={o} offset={o} stopColor={c} />)}
            </radialGradient>
          ) : null}
          <linearGradient id={g('s')} x1="0" y1="0" x2="0" y2="1">
            <stop offset="0" stopColor="#fff" stopOpacity={claro ? 0.5 : 0.42} /><stop offset="1" stopColor="#fff" stopOpacity={0.02} />
          </linearGradient>
          <radialGradient id={g('l')} cx="0.5" cy="1.06" r="0.62">
            <stop offset="0" stopColor="#fff" stopOpacity={0.24} /><stop offset="1" stopColor="#fff" stopOpacity={0} />
          </radialGradient>
          <linearGradient id={g('b')} x1="0" y1="0" x2="0" y2="1">
            <stop offset="0" stopColor="#fff" stopOpacity={0.85} />
            <stop offset="0.45" stopColor="#fff" stopOpacity={0.08} />
            <stop offset="1" stopColor="#000" stopOpacity={0.32} />
          </linearGradient>
          <linearGradient id={g('v')} x1="0" y1="0" x2="1" y2="0">
            <stop offset="0" stopColor="#fff" stopOpacity={0} /><stop offset="0.5" stopColor="#fff" stopOpacity={0.5} />
            <stop offset="1" stopColor="#fff" stopOpacity={0} />
          </linearGradient>
          <filter id={g('d')} x="-25%" y="-25%" width="150%" height="160%">
            <feDropShadow dx={0} dy={1.6} stdDeviation={1.5} floodColor="#000" floodOpacity={0.3} />
          </filter>
        </defs>
        <g clipPath={`url(#${g('c')})`}>
          <rect width={100} height={100} fill={`url(#${g('f')})`} />
          {def.radial ? <rect width={100} height={100} fill={`url(#${g('r')})`} /> : null}
          <rect width={100} height={100} fill={`url(#${g('l')})`} />
          {/* cúpula de brilho especular no topo */}
          <ellipse cx={50} cy={-6} rx={64} ry={50} fill={`url(#${g('s')})`} />
          <g filter={`url(#${g('d')})`}>{def.glifo()}</g>
          {brilho !== null && brilho > 0 && brilho < 1 ? (
            <rect x={-70 + brilho * 200} y={-20} width={34} height={140} fill={`url(#${g('v')})`}
                  transform="skewX(-20)" opacity={Math.sin(brilho * Math.PI)} />
          ) : null}
          <path d={SQUIRCLE} fill="none" stroke={`url(#${g('b')})`} strokeWidth={2.6} />
        </g>
      </svg>
    </div>
  );
};
