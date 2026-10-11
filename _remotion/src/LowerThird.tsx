import React from 'react';
import {AbsoluteFill, Easing, interpolate, useCurrentFrame, useVideoConfig} from 'remotion';
import {z} from 'zod';
import {envelope, hex, propsComuns} from './comum';
import {familia} from './fontes';

export const lowerThirdSchema = z.object({
  ...propsComuns,
  nome: z.string().default('Nome Sobrenome'),
  cargo: z.string().default(''),
  lado: z.enum(['esquerda', 'direita']).default('esquerda'),
});

export type LowerThirdProps = z.infer<typeof lowerThirdSchema>;

/** Lower third: barra com nome e cargo que desliza da lateral. `y` é o
 *  centro vertical (padrão 0,86: embaixo, acima da margem). */
export const LowerThird: React.FC<LowerThirdProps> = ({
  largura, x, y, cor, corDestaque, fonte, escala, nome, cargo, lado,
}) => {
  const frame = useCurrentFrame();
  const {fps, durationInFrames} = useVideoConfig();
  const env = envelope(frame, fps, durationInFrames, 0.45, 0.3);
  const base = (largura / 1080) * 54 * escala;
  const desliza = interpolate(frame, [0, Math.round(0.45 * fps)], [1, 0], {
    easing: Easing.bezier(0.16, 1, 0.3, 1),
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
  const dx = (lado === 'esquerda' ? -1 : 1) * desliza * largura * 0.6;
  const esq = lado === 'esquerda';
  return (
    <AbsoluteFill style={{backgroundColor: 'transparent'}}>
      <div
        style={{
          position: 'absolute',
          top: `${y * 100}%`,
          left: esq ? `${Math.max(0, x - 0.5) * 100 + 4}%` : undefined,
          right: esq ? undefined : `${Math.max(0, 0.5 - x) * 100 + 4}%`,
          translate: `${dx}px -50%`,
          opacity: env,
          display: 'flex',
          alignItems: 'stretch',
          gap: base * 0.35,
        }}
      >
        <div style={{width: base * 0.22, borderRadius: base * 0.1, backgroundColor: hex(corDestaque)}} />
        <div style={{display: 'flex', flexDirection: 'column', justifyContent: 'center',
                     padding: `${base * 0.25}px ${base * 0.5}px`, borderRadius: base * 0.18,
                     backgroundColor: 'rgba(10,10,14,0.82)'}}>
          <div style={{fontFamily: familia(fonte), fontSize: base, color: hex(cor), lineHeight: 1.05}}>
            {nome}
          </div>
          {cargo ? (
            <div style={{fontFamily: 'Inter', fontSize: base * 0.55, color: hex(corDestaque),
                         marginTop: base * 0.1, fontWeight: 600}}>
              {cargo}
            </div>
          ) : null}
        </div>
      </div>
    </AbsoluteFill>
  );
};
