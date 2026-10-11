import React from 'react';
import {AbsoluteFill, useCurrentFrame, useVideoConfig} from 'remotion';
import {z} from 'zod';
import {envelope, hex, mola, propsComuns} from './comum';
import {familia} from './fontes';

export const cardSchema = z.object({
  ...propsComuns,
  titulo: z.string().default(''),
  texto: z.string().default('Texto do card'),
  rodape: z.string().default(''),
  corCaixa: z.string().default('0C0C10'),
  largura_frac: z.number().min(0.2).max(1).default(0.86),
});

export type CardProps = z.infer<typeof cardSchema>;

/** Card de texto com caixa, faixa de destaque e rodapé (ex.: a fonte de uma
 *  citação). Entra com mola e sai com fade. */
export const Card: React.FC<CardProps> = ({
  largura, x, y, cor, corDestaque, fonte, escala, titulo, texto, rodape, corCaixa, largura_frac,
}) => {
  const frame = useCurrentFrame();
  const {fps, durationInFrames} = useVideoConfig();
  const env = envelope(frame, fps, durationInFrames);
  const pop = mola(frame, fps, 0.45, 0.92, 1);
  const base = (largura / 1080) * 46 * escala;
  return (
    <AbsoluteFill style={{backgroundColor: 'transparent'}}>
      <div style={{position: 'absolute', left: `${x * 100}%`, top: `${y * 100}%`,
                   translate: '-50% -50%', scale: `${pop}`, opacity: env,
                   width: largura * largura_frac, borderRadius: base * 0.6,
                   backgroundColor: hex(corCaixa) + 'E0', overflow: 'hidden',
                   boxShadow: '0 12px 40px rgba(0,0,0,.45)'}}>
        <div style={{position: 'absolute', left: 0, top: 0, bottom: 0, width: base * 0.3,
                     backgroundColor: hex(corDestaque)}} />
        <div style={{padding: `${base * 0.8}px ${base * 1}px ${base * 0.8}px ${base * 1.3}px`}}>
          {titulo ? (
            <div style={{fontFamily: 'Inter', fontWeight: 700, fontSize: base * 0.6,
                         color: hex(corDestaque), textTransform: 'uppercase',
                         letterSpacing: base * 0.04, marginBottom: base * 0.3}}>
              {titulo}
            </div>
          ) : null}
          <div style={{fontFamily: familia(fonte), fontSize: base * 1.15, color: hex(cor),
                       lineHeight: 1.15, whiteSpace: 'pre-wrap'}}>
            {texto}
          </div>
          {rodape ? (
            <div style={{fontFamily: 'Inter', fontSize: base * 0.62, color: hex(corDestaque),
                         marginTop: base * 0.5}}>
              {rodape}
            </div>
          ) : null}
        </div>
      </div>
    </AbsoluteFill>
  );
};
