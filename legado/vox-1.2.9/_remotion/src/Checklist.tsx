import React from 'react';
import {AbsoluteFill, Easing, interpolate, useCurrentFrame, useVideoConfig} from 'remotion';
import {z} from 'zod';
import {abrindo, contraste, fechando, hex, molaReal, propsComuns, rgba, vidro} from './comum';
import {familia} from './fontes';

export const checklistSchema = z.object({
  ...propsComuns,
  titulo: z.string().default(''),
  // cada item acende em `t` segundos (relativo ao inicio do motion)
  itens: z.array(z.object({texto: z.string(), t: z.number().min(0).default(0)})).default([
    {texto: 'item um', t: 0.3}, {texto: 'item dois', t: 1.2}, {texto: 'item tres', t: 2.1},
  ]),
  corCaixa: z.string().default('0C0C10'),
  largura_frac: z.number().min(0.2).max(1).default(0.8),
});

export type ChecklistProps = z.infer<typeof checklistSchema>;

/** Checklist que acende (referência 4) em caixa de vidro: os itens entram
 *  em cascata (deslize da esquerda com mola), ficam apagados e cada um
 *  acende no instante `t` com o check que se desenha (traço) e uma faixa
 *  translúcida na cor de destaque atrás da linha. */
export const Checklist: React.FC<ChecklistProps> = ({
  largura, x, y, cor, corDestaque, fonte, escala, titulo, itens, corCaixa, largura_frac, duracaoEntrada, duracaoSaida,
}) => {
  const frame = useCurrentFrame();
  const {fps, durationInFrames} = useVideoConfig();
  const base = (largura / 1080) * 44 * escala;
  const seg = frame / fps;
  const sai = fechando(frame, fps, durationInFrames, duracaoSaida);
  const entra = molaReal(frame, fps, {dur: duracaoEntrada * 1.3, rebote: 0.1});
  const comprimentoCheck = 28;
  return (
    <AbsoluteFill style={{backgroundColor: 'transparent'}}>
      <div style={{position: 'absolute', left: `${x * 100}%`, top: `${y * 100}%`,
                   translate: '-50% -50%', opacity: Math.min(1, entra * 1.5) * (1 - sai),
                   transform: `scale(${0.92 + 0.08 * entra - sai * 0.06}) translateY(${(1 - entra) * base * 0.6}px)`,
                   width: largura * largura_frac, ...vidro(base * 0.55, corCaixa, 0.64),
                   padding: `${base * 0.65}px ${base * 0.8}px`, overflow: 'hidden'}}>
        {titulo ? (
          <div style={{fontFamily: 'Inter', fontWeight: 700, fontSize: base * 0.52,
                       letterSpacing: base * 0.08, color: hex(corDestaque),
                       textTransform: 'uppercase', marginBottom: base * 0.45, display: 'flex',
                       alignItems: 'center', gap: base * 0.35}}>
            <span>{titulo}</span>
            <span style={{flex: 1, height: 1, background: `linear-gradient(90deg, ${rgba(corDestaque, 0.6)}, transparent)`}} />
          </div>
        ) : null}
        {itens.map((it, i) => {
          const chega = molaReal(frame, fps, {inicio: Math.round((duracaoEntrada * 0.4 + i * 0.07) * fps), dur: 0.5, rebote: 0.15});
          const aceso = interpolate(seg, [it.t, it.t + 0.3], [0, 1], {
            easing: Easing.bezier(0.16, 1, 0.3, 1),
            extrapolateLeft: 'clamp', extrapolateRight: 'clamp',
          });
          const pulso = 1 + 0.12 * Math.sin(Math.PI * Math.min(1, aceso));
          return (
            <div key={i} style={{position: 'relative', display: 'flex', alignItems: 'center', gap: base * 0.45,
                                 marginTop: i ? base * 0.26 : 0, padding: `${base * 0.18}px ${base * 0.3}px`,
                                 margin: `${i ? base * 0.1 : 0}px -${base * 0.3}px 0`,
                                 opacity: Math.min(1, chega * 1.4) * (0.5 + 0.5 * aceso),
                                 transform: `translateX(${(1 - chega) * -base * 1.2}px)`}}>
              <div style={{position: 'absolute', inset: 0, borderRadius: base * 0.3,
                           background: `linear-gradient(90deg, ${rgba(corDestaque, 0.18)}, transparent 85%)`,
                           opacity: aceso, transform: `scaleX(${aceso})`, transformOrigin: 'left'}} />
              <div style={{position: 'relative', width: base * 0.78, height: base * 0.78, borderRadius: base * 0.2,
                           border: `${Math.max(2, base * 0.06)}px solid ${hex(corDestaque)}`,
                           backgroundColor: rgba(corDestaque, aceso > 0.5 ? 1 : 0.08),
                           boxShadow: aceso > 0.5 ? `0 0 ${base * 0.5}px ${rgba(corDestaque, 0.5)}` : 'none',
                           display: 'grid', placeItems: 'center', flexShrink: 0,
                           transform: `scale(${pulso})`}}>
                <svg viewBox="0 0 24 24" width={base * 0.52} height={base * 0.52}>
                  <path d="M5 12.5l4.2 4.2L19 7" fill="none" stroke={contraste(corDestaque)} strokeWidth={3.4}
                        strokeLinecap="round" strokeLinejoin="round"
                        strokeDasharray={comprimentoCheck} strokeDashoffset={comprimentoCheck * (1 - aceso)} />
                </svg>
              </div>
              <div style={{position: 'relative', fontFamily: familia(fonte), fontSize: base, lineHeight: 1.1,
                           color: aceso > 0.5 ? hex(corDestaque) : hex(cor),
                           textShadow: `0 ${base * 0.04}px ${base * 0.12}px rgba(0,0,0,.35)`}}>
                {it.texto}
              </div>
            </div>
          );
        })}
      </div>
    </AbsoluteFill>
  );
};
