import React from 'react';
import {AbsoluteFill, useCurrentFrame, useVideoConfig} from 'remotion';
import {z} from 'zod';
import {envelope, hex, mola, propsComuns} from './comum';
import {familia} from './fontes';

export const tituloSchema = z.object({
  ...propsComuns,
  texto: z.string().default('TÍTULO'),
  subtexto: z.string().default(''),
  entrada: z.enum(['pop', 'subir', 'digitar']).default('pop'),
  caixa: z.boolean().default(false),
  corCaixa: z.string().default('000000'),
});

export type TituloProps = z.infer<typeof tituloSchema>;

/** Título animado: pop (mola), subir (desliza de baixo com fade) ou digitar
 *  (máquina de escrever). Entra em 0,4 s e sai em 0,3 s antes do fim. */
export const Titulo: React.FC<TituloProps> = ({
  largura, segundos, x, y, cor, corDestaque, fonte, escala, texto, subtexto,
  entrada, caixa, corCaixa,
}) => {
  const frame = useCurrentFrame();
  const {fps, durationInFrames} = useVideoConfig();
  const env = envelope(frame, fps, durationInFrames);
  const base = (largura / 1080) * 96 * escala;
  const pop = entrada === 'pop' ? mola(frame, fps) : 1;
  const subir = entrada === 'subir'
    ? (1 - Math.min(1, frame / Math.max(1, 0.4 * fps))) * base * 0.8 : 0;
  const n = entrada === 'digitar'
    ? Math.min(texto.length, Math.floor((frame / Math.max(1, segundos * fps * 0.45)) * texto.length))
    : texto.length;
  const mostra = texto.slice(0, n);
  return (
    <AbsoluteFill style={{backgroundColor: 'transparent'}}>
      <div
        style={{
          position: 'absolute',
          left: `${x * 100}%`,
          top: `${y * 100}%`,
          translate: `-50% calc(-50% + ${subir}px)`,
          scale: `${pop}`,
          opacity: env,
          fontFamily: familia(fonte),
          color: hex(cor),
          fontSize: base,
          lineHeight: 1.05,
          textAlign: 'center',
          whiteSpace: 'pre-wrap',
          maxWidth: largura * 0.9,
          padding: caixa ? `${base * 0.18}px ${base * 0.35}px` : 0,
          borderRadius: caixa ? base * 0.22 : 0,
          backgroundColor: caixa ? hex(corCaixa) + 'DD' : 'transparent',
          textShadow: caixa ? 'none' : '0 4px 18px rgba(0,0,0,.55)',
          letterSpacing: -base * 0.01,
        }}
      >
        <div>{mostra}{entrada === 'digitar' && n < texto.length ? '▌' : ''}</div>
        {subtexto ? (
          <div style={{fontSize: base * 0.42, color: hex(corDestaque), marginTop: base * 0.12,
                       fontFamily: 'Inter', fontWeight: 600}}>
            {subtexto}
          </div>
        ) : null}
      </div>
    </AbsoluteFill>
  );
};
