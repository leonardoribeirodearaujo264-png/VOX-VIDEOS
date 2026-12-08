import React from 'react';
import {AbsoluteFill, Easing, interpolate, useCurrentFrame, useVideoConfig} from 'remotion';
import {z} from 'zod';
import {abrindo, fechando, hex, molaReal, propsComuns, rgba, sombraTexto, vidro} from './comum';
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
  // caixa de vidro atrás do número (padrão: só o número, com brilho)
  caixa: z.boolean().default(false),
  corCaixa: z.string().default('0C0C10'),
});

export type ContadorProps = z.infer<typeof contadorSchema>;

const formatar = (v: number, decimais: number) =>
  v.toLocaleString('pt-BR', {minimumFractionDigits: decimais, maximumFractionDigits: decimais});

/** Número que sobe (ou desce) de `de` até `ate` com easing de saída, pop de
 *  mola na entrada, brilho na cor de destaque e uma legenda curta embaixo
 *  com um fio que se desenha. Ex.: "3 mil presos" = de 0 ate 3000 sufixo " presos". */
export const Contador: React.FC<ContadorProps> = ({
  largura, x, y, cor, corDestaque, fonte, escala, de, ate, prefixo, sufixo,
  decimais, legenda, duracaoContagem, caixa, corCaixa, duracaoEntrada, duracaoSaida,
}) => {
  const frame = useCurrentFrame();
  const {fps, durationInFrames} = useVideoConfig();
  const base = (largura / 1080) * 150 * escala;
  const sai = fechando(frame, fps, durationInFrames, duracaoSaida);
  const pop = molaReal(frame, fps, {de: 0.6, ate: 1, dur: duracaoEntrada * 1.3, rebote: 0.28});
  const entra = abrindo(frame, fps, duracaoEntrada);
  const valor = interpolate(frame, [0, Math.round(duracaoContagem * fps)], [de, ate], {
    easing: Easing.bezier(0.22, 1, 0.36, 1),
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
  const terminou = frame >= Math.round(duracaoContagem * fps);
  // "batida" quando o número chega: um pulso curto de escala
  const batida = terminou
    ? 1 + 0.06 * Math.exp(-(frame - Math.round(duracaoContagem * fps)) / (fps * 0.12)) : 1;
  const fio = abrindo(frame, fps, 0.5, Math.round(duracaoEntrada * 0.8 * fps));
  return (
    <AbsoluteFill style={{backgroundColor: 'transparent'}}>
      <div style={{position: 'absolute', left: `${x * 100}%`, top: `${y * 100}%`,
                   translate: '-50% -50%', opacity: entra * (1 - sai), textAlign: 'center',
                   transform: `scale(${pop * batida * (1 - sai * 0.1)})`,
                   ...(caixa ? {...vidro(base * 0.3, corCaixa, 0.62), padding: `${base * 0.25}px ${base * 0.5}px`} : {})}}>
        <div style={{fontFamily: familia(fonte), fontSize: base, color: hex(corDestaque),
                     lineHeight: 1, fontVariantNumeric: 'tabular-nums', whiteSpace: 'nowrap',
                     textShadow: `${sombraTexto(base)}, 0 0 ${base * 0.35}px ${rgba(corDestaque, 0.35)}`}}>
          {prefixo}{formatar(valor, decimais)}{sufixo}
        </div>
        {legenda ? (
          <>
            <div style={{height: Math.max(2, base * 0.02), width: base * 1.2, margin: `${base * 0.12}px auto 0`,
                         background: `linear-gradient(90deg, transparent, ${rgba(corDestaque, 0.9)}, transparent)`,
                         transform: `scaleX(${fio})`}} />
            <div style={{fontFamily: 'Inter', fontWeight: 600, fontSize: base * 0.26, letterSpacing: base * 0.01,
                         color: hex(cor), marginTop: base * 0.1, opacity: fio, whiteSpace: 'nowrap',
                         textShadow: sombraTexto(base * 0.3)}}>
              {legenda}
            </div>
          </>
        ) : null}
      </div>
    </AbsoluteFill>
  );
};
