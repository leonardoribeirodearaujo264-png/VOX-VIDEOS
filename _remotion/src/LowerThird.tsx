import React from 'react';
import {AbsoluteFill, useCurrentFrame, useVideoConfig} from 'remotion';
import {z} from 'zod';
import {abrindo, fechando, hex, molaReal, propsComuns, rgba, vidro} from './comum';
import {familia} from './fontes';

export const lowerThirdSchema = z.object({
  ...propsComuns,
  nome: z.string().default('Nome Sobrenome'),
  cargo: z.string().default(''),
  lado: z.enum(['esquerda', 'direita']).default('esquerda'),
  corCaixa: z.string().default('0C0C10'),
});

export type LowerThirdProps = z.infer<typeof lowerThirdSchema>;

/** Lower third premium: a barra de acento cresce primeiro, a caixa de vidro
 *  se revela por máscara a partir dela e o nome e o cargo deslizam com um
 *  pequeno atraso; um brilho varre a caixa uma vez. `y` é o centro vertical
 *  (padrão 0,86: embaixo, acima da margem). A saída é a inversa. */
export const LowerThird: React.FC<LowerThirdProps> = ({
  largura, x, y, cor, corDestaque, fonte, escala, nome, cargo, lado, corCaixa, duracaoEntrada, duracaoSaida,
}) => {
  const frame = useCurrentFrame();
  const {fps, durationInFrames} = useVideoConfig();
  const k = largura / 1080;
  const base = k * 54 * escala;
  const esq = lado === 'esquerda';
  const sai = fechando(frame, fps, durationInFrames, duracaoSaida);
  const barra = molaReal(frame, fps, {dur: duracaoEntrada * 0.9, rebote: 0.15}) * (1 - sai);
  const caixa = abrindo(frame, fps, duracaoEntrada, Math.round(duracaoEntrada * 0.35 * fps)) * (1 - sai);
  const texto1 = abrindo(frame, fps, 0.4, Math.round(duracaoEntrada * 0.6 * fps)) * (1 - sai);
  const texto2 = abrindo(frame, fps, 0.4, Math.round(duracaoEntrada * 0.8 * fps)) * (1 - sai);
  const brilho = abrindo(frame, fps, 1.0, Math.round(duracaoEntrada * 1.2 * fps));
  const dir = esq ? 1 : -1;
  return (
    <AbsoluteFill style={{backgroundColor: 'transparent'}}>
      <div
        style={{
          position: 'absolute',
          top: `${y * 100}%`,
          left: esq ? `${Math.max(0, x - 0.5) * 100 + 4}%` : undefined,
          right: esq ? undefined : `${Math.max(0, 0.5 - x) * 100 + 4}%`,
          translate: '0 -50%',
          display: 'flex',
          flexDirection: esq ? 'row' : 'row-reverse',
          alignItems: 'stretch',
          gap: base * 0.3,
          maxWidth: largura * 0.8,
        }}
      >
        <div style={{width: base * 0.2, borderRadius: base * 0.1,
                     background: `linear-gradient(180deg, ${hex(corDestaque)}, ${rgba(corDestaque, 0.6)})`,
                     boxShadow: `0 0 ${base * 0.4}px ${rgba(corDestaque, 0.6)}`,
                     transform: `scaleY(${Math.min(1, barra)})`, transformOrigin: 'center'}} />
        <div style={{...vidro(base * 0.28, corCaixa, 0.66), position: 'relative', overflow: 'hidden',
                     display: 'flex', flexDirection: 'column', justifyContent: 'center',
                     padding: `${base * 0.3}px ${base * 0.6}px`,
                     clipPath: esq ? `inset(0 ${(1 - caixa) * 100}% 0 0 round ${base * 0.28}px)`
                                   : `inset(0 0 0 ${(1 - caixa) * 100}% round ${base * 0.28}px)`}}>
          <div style={{position: 'absolute', top: 0, bottom: 0, width: base * 3, left: `${brilho * 180 - 60}%`,
                       background: `linear-gradient(100deg, transparent, ${rgba('FFFFFF', 0.1)}, transparent)`,
                       transform: 'skewX(-16deg)'}} />
          <div style={{fontFamily: familia(fonte), fontSize: base, color: hex(cor), lineHeight: 1.05,
                       whiteSpace: 'nowrap', opacity: texto1,
                       transform: `translateX(${(1 - texto1) * dir * -base * 0.6}px)`,
                       textShadow: `0 ${base * 0.04}px ${base * 0.15}px rgba(0,0,0,.4)`}}>
            {nome}
          </div>
          {cargo ? (
            <div style={{fontFamily: 'Inter', fontSize: base * 0.5, color: hex(corDestaque), whiteSpace: 'nowrap',
                         marginTop: base * 0.12, fontWeight: 600, letterSpacing: base * 0.03, opacity: texto2,
                         transform: `translateX(${(1 - texto2) * dir * -base * 0.6}px)`}}>
              {cargo}
            </div>
          ) : null}
        </div>
      </div>
    </AbsoluteFill>
  );
};
