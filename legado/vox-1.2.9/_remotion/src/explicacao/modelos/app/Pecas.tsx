import React from 'react';
import {misturar, rgba} from '../../../comum';
import type {Tema} from '../../tipos';

/** Cores da janela do app: clara sobre painel escuro e escura sobre painel claro (a janela sempre se destaca). */
export interface Paleta {
  claro: boolean; fundo: string; lateral: string; texto: string; suave: string; fraco: string; esqueleto: string;
  borda: string; campo: string; bordaCampo: string; cartao: string; trilho: string;
}

export const paletaJanela = (tema: Tema): Paleta => {
  const claro = !tema.claro;
  return claro
    ? {claro, fundo: '#ffffff', lateral: '#f3f4f8', texto: '#171923', suave: 'rgba(23,25,35,0.58)', fraco: 'rgba(23,25,35,0.10)',
       esqueleto: 'rgba(23,25,35,0.075)', borda: 'rgba(23,25,35,0.09)', campo: '#ffffff', bordaCampo: 'rgba(23,25,35,0.17)',
       cartao: '#fafbfc', trilho: '#d3d6df'}
    : {claro, fundo: '#1a1c25', lateral: '#14161d', texto: '#f2f3f7', suave: 'rgba(242,243,247,0.62)', fraco: 'rgba(255,255,255,0.09)',
       esqueleto: 'rgba(255,255,255,0.085)', borda: 'rgba(255,255,255,0.08)', campo: '#21242f', bordaCampo: 'rgba(255,255,255,0.17)',
       cartao: '#1e212b', trilho: '#4a4f5f'};
};

const hash = (n: number) => { const s = Math.sin(n * 12.9898 + 4.1) * 43758.5453; return s - Math.floor(s); };

/** Barra cinza de "texto fantasma" (largura determinística por semente). */
export const Esqueleto: React.FC<{x: number; y: number; w: number; h: number; cor: string; semente?: number; opacidade?: number}> =
  ({x, y, w, h, cor, semente, opacidade = 1}) => (
    <div style={{position: 'absolute', left: x, top: y, width: semente === undefined ? w : w * (0.55 + 0.45 * hash(semente)), height: h,
                 borderRadius: h, background: cor, opacity: opacidade}} />
  );

const GLIFOS = [
  'M4 6.5A2.5 2.5 0 0 1 6.5 4h11A2.5 2.5 0 0 1 20 6.5v11a2.5 2.5 0 0 1-2.5 2.5h-11A2.5 2.5 0 0 1 4 17.5z M9 12h6',
  'M4 4h7v7H4z M13 4h7v7h-7z M4 13h7v7H4z M13 13h7v7h-7z',
  'M13 3 5 13h6l-1 8 8-10h-6z',
  'M4 7h10 M18 7h2 M4 17h2 M10 17h10 M16 5v4 M8 15v4',
  'M5 5h14a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2h-6l-4 3v-3H5a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2z',
  'M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z',
  'M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18z M8 12l3 3 5-6',
];

/** Ícone genérico de traço (nada de logotipo de terceiros): o glifo vem do hash do rótulo. */
export const IconeGenerico: React.FC<{tam: number; cor: string; semente: number}> = ({tam, cor, semente}) => (
  <svg width={tam} height={tam} viewBox="0 0 24 24" fill="none" stroke={cor} strokeWidth={1.9} strokeLinecap="round" strokeLinejoin="round">
    <path d={GLIFOS[Math.floor(hash(semente) * GLIFOS.length)]} />
  </svg>
);

export const semente = (s: string) => Array.from(s).reduce((a, c) => a + c.charCodeAt(0), 7);

/** Monograma genérico do app (quadrado arredondado em degradê com a inicial). */
export const Monograma: React.FC<{tam: number; letra: string; destaque: string; texto: string}> = ({tam, letra, destaque, texto}) => (
  <div style={{width: tam, height: tam, borderRadius: tam * 0.3, display: 'grid', placeItems: 'center', flex: 'none',
               background: `linear-gradient(145deg, ${misturar(destaque, '#ffffff', 0.25)}, ${misturar(destaque, '#000000', 0.22)})`,
               boxShadow: `inset 0 1px 0 ${rgba('#ffffff', 0.45)}, 0 ${tam * 0.1}px ${tam * 0.3}px ${rgba(destaque, 0.35)}`,
               color: texto, fontWeight: 800, fontSize: tam * 0.56, lineHeight: 1}}>
    {letra}
  </div>
);

/** Interruptor: desliza e acende na cor de destaque. `p` = 0 (desligado) a 1 (ligado). */
export const Interruptor: React.FC<{x: number; y: number; w: number; h: number; p: number; destaque: string; trilho: string}> =
  ({x, y, w, h, p, destaque, trilho}) => {
    const pp = Math.max(0, Math.min(1, p));
    const k = h - h * 0.2;
    return (
      <div style={{position: 'absolute', left: x, top: y, width: w, height: h, borderRadius: h, background: misturar(trilho, destaque, pp),
                   boxShadow: pp > 0.02 ? `0 0 ${h * 0.9}px ${rgba(destaque, 0.5 * pp)}, inset 0 1px 2px ${rgba('#000000', 0.12)}` : `inset 0 1px 2px ${rgba('#000000', 0.14)}`}}>
        <div style={{position: 'absolute', top: h * 0.1, left: h * 0.1 + (w - h) * p, width: k, height: k, borderRadius: k, background: '#ffffff',
                     boxShadow: `0 ${h * 0.06}px ${h * 0.16}px ${rgba('#000000', 0.35)}`}} />
      </div>
    );
  };

/** Seta de mouse desenhada em SVG (ponta em 0,0), com contorno claro e sombra suave. */
export const Seta: React.FC<{x: number; y: number; tam: number; escala: number; opacidade: number}> = ({x, y, tam, escala, opacidade}) => (
  <svg width={tam * 0.72} height={tam} viewBox="0 0 18 25" style={{position: 'absolute', left: x - 1.2, top: y - 1.2, overflow: 'visible', opacity: opacidade,
       transformOrigin: '1px 1px', transform: `scale(${escala})`, filter: `drop-shadow(0 ${tam * 0.07}px ${tam * 0.1}px rgba(0,0,0,0.38)) drop-shadow(0 1px 1px rgba(0,0,0,0.3))`}}>
    <path d="M1.5 1.2 L1.5 19.6 L6.1 15.4 L9.4 22.6 L12.6 21.2 L9.3 14.2 L15.8 14.2 Z" fill="#15161b" stroke="#ffffff" strokeWidth={1.7} strokeLinejoin="round" />
  </svg>
);

/** Ondulação do clique: anel que se abre e some (0 a 0.55 s depois do clique). */
export const Ondulacao: React.FC<{x: number; y: number; idade: number; raio: number; cor: string}> = ({x, y, idade, raio, cor}) => {
  if (idade < 0 || idade > 0.6) return null;
  const p = idade / 0.6;
  const e = 1 - Math.pow(1 - p, 3);
  const r = raio * (0.15 + 0.85 * e);
  return (
    <div style={{position: 'absolute', left: x - r, top: y - r, width: r * 2, height: r * 2, borderRadius: r * 2, pointerEvents: 'none',
                 border: `${Math.max(1.5, raio * 0.07)}px solid ${rgba(cor, 0.85 * (1 - p))}`, background: rgba(cor, 0.22 * (1 - p))}} />
  );
};
