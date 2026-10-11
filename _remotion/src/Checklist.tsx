import React from 'react';
import {AbsoluteFill, Easing, interpolate, useCurrentFrame, useVideoConfig} from 'remotion';
import {z} from 'zod';
import {envelope, hex, propsComuns} from './comum';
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

/** Checklist que acende (referencia 4): os itens ja estao na tela, apagados,
 *  e cada um acende com um check na cor de destaque no instante `t`. */
export const Checklist: React.FC<ChecklistProps> = ({
  largura, x, y, cor, corDestaque, fonte, escala, titulo, itens, corCaixa, largura_frac,
}) => {
  const frame = useCurrentFrame();
  const {fps, durationInFrames} = useVideoConfig();
  const env = envelope(frame, fps, durationInFrames, 0.35, 0.3);
  const base = (largura / 1080) * 44 * escala;
  const seg = frame / fps;
  return (
    <AbsoluteFill style={{backgroundColor: 'transparent'}}>
      <div style={{position: 'absolute', left: `${x * 100}%`, top: `${y * 100}%`,
                   translate: '-50% -50%', opacity: env, width: largura * largura_frac,
                   borderRadius: base * 0.5, backgroundColor: hex(corCaixa) + 'E0',
                   padding: `${base * 0.6}px ${base * 0.8}px`,
                   boxShadow: '0 12px 40px rgba(0,0,0,.45)'}}>
        {titulo ? (
          <div style={{fontFamily: 'Inter', fontWeight: 700, fontSize: base * 0.55,
                       letterSpacing: base * 0.06, color: hex(corDestaque),
                       textTransform: 'uppercase', marginBottom: base * 0.35}}>
            {titulo}
          </div>
        ) : null}
        {itens.map((it, i) => {
          const aceso = interpolate(seg, [it.t, it.t + 0.25], [0, 1], {
            easing: Easing.bezier(0.16, 1, 0.3, 1),
            extrapolateLeft: 'clamp', extrapolateRight: 'clamp',
          });
          return (
            <div key={i} style={{display: 'flex', alignItems: 'center', gap: base * 0.4,
                                 marginTop: i ? base * 0.28 : 0,
                                 opacity: 0.45 + 0.55 * aceso}}>
              <div style={{width: base * 0.75, height: base * 0.75, borderRadius: base * 0.18,
                           border: `${Math.max(2, base * 0.06)}px solid ${hex(corDestaque)}`,
                           backgroundColor: aceso > 0.5 ? hex(corDestaque) : 'transparent',
                           display: 'grid', placeItems: 'center', flexShrink: 0,
                           transform: `scale(${0.9 + 0.1 * aceso})`}}>
                <svg viewBox="0 0 24 24" width={base * 0.5} height={base * 0.5} style={{opacity: aceso}}>
                  <path d="M5 12.5l4.2 4.2L19 7" fill="none" stroke={hex(corCaixa)} strokeWidth={3.2}
                        strokeLinecap="round" strokeLinejoin="round" />
                </svg>
              </div>
              <div style={{fontFamily: familia(fonte), fontSize: base, lineHeight: 1.1,
                           color: aceso > 0.5 ? hex(corDestaque) : hex(cor)}}>
                {it.texto}
              </div>
            </div>
          );
        })}
      </div>
    </AbsoluteFill>
  );
};
