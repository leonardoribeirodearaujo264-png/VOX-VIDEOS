import React from 'react';
import {AbsoluteFill, Easing, interpolate, useCurrentFrame, useVideoConfig} from 'remotion';
import {z} from 'zod';
import {envelope, hex, propsComuns} from './comum';
import {familia} from './fontes';

export const contadorSchema = z.object({
  ...propsComuns,
  de: z.number().default(0),
  ate: z.number().default(100),
  prefixo: z.string().default(''),
  sufixo: z.string().default(''),
  decimais: z.number().int().min(0).max(2).default(0),
  legenda: z.string().default(''),
  duracaoContagem: z.number().min(0.3).default(1.6),
});

export type ContadorProps = z.infer<typeof contadorSchema>;

const formatar = (v: number, decimais: number) =>
  v.toLocaleString('pt-BR', {minimumFractionDigits: decimais, maximumFractionDigits: decimais});

/** Número que sobe (ou desce) de `de` até `ate`, com easing de saída, e
 *  uma legenda curta embaixo. Ex.: "3 mil presos" = de 0 ate 3000 sufixo " presos". */
export const Contador: React.FC<ContadorProps> = ({
  largura, x, y, cor, corDestaque, fonte, escala, de, ate, prefixo, sufixo,
  decimais, legenda, duracaoContagem,
}) => {
  const frame = useCurrentFrame();
  const {fps, durationInFrames} = useVideoConfig();
  const env = envelope(frame, fps, durationInFrames);
  const base = (largura / 1080) * 150 * escala;
  const valor = interpolate(frame, [0, Math.round(duracaoContagem * fps)], [de, ate], {
    easing: Easing.bezier(0.22, 1, 0.36, 1),
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
  return (
    <AbsoluteFill style={{backgroundColor: 'transparent'}}>
      <div style={{position: 'absolute', left: `${x * 100}%`, top: `${y * 100}%`,
                   translate: '-50% -50%', opacity: env, textAlign: 'center',
                   textShadow: '0 4px 18px rgba(0,0,0,.55)'}}>
        <div style={{fontFamily: familia(fonte), fontSize: base, color: hex(corDestaque),
                     lineHeight: 1, fontVariantNumeric: 'tabular-nums'}}>
          {prefixo}{formatar(valor, decimais)}{sufixo}
        </div>
        {legenda ? (
          <div style={{fontFamily: 'Inter', fontWeight: 600, fontSize: base * 0.28,
                       color: hex(cor), marginTop: base * 0.12}}>
            {legenda}
          </div>
        ) : null}
      </div>
    </AbsoluteFill>
  );
};
