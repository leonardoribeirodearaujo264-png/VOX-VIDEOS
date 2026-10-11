import React from 'react';
import {AbsoluteFill, Easing, interpolate, useCurrentFrame, useVideoConfig} from 'remotion';
import {z} from 'zod';
import {hex, propsComuns, rgba, tom} from './comum';

export const transicaoSchema = z.object({
  ...propsComuns,
  tipo: z.enum(['wipe', 'flash', 'zoom_blur', 'slide']).default('wipe'),
  direcao: z.enum(['direita', 'esquerda', 'baixo', 'cima']).default('direita'),
  corFundo: z.string().default('0C0C10'),
});

export type TransicaoProps = z.infer<typeof transicaoSchema>;

/** Sobreposição curta (0,4–0,7 s) para esconder um corte: transparente nas
 *  pontas, opaca no meio. `wipe` = barra na cor de destaque que varre;
 *  `flash` = clarão branco suave; `zoom_blur` = vinheta radial que fecha e
 *  abre; `slide` = painel que entra por um lado e sai pelo oposto. Ignora
 *  x, y e escala: cobre o quadro inteiro. */
export const Transicao: React.FC<TransicaoProps> = ({largura, altura, cor, corDestaque, tipo, direcao, corFundo}) => {
  const frame = useCurrentFrame();
  const {durationInFrames} = useVideoConfig();
  const p = interpolate(frame, [0, Math.max(1, durationInFrames - 1)], [0, 1], {
    extrapolateLeft: 'clamp', extrapolateRight: 'clamp',
  });
  const horizontal = direcao === 'direita' || direcao === 'esquerda';
  const sinal = direcao === 'direita' || direcao === 'baixo' ? 1 : -1;
  const suave = Easing.bezier(0.65, 0, 0.35, 1);

  if (tipo === 'flash') {
    // ataque rápido, decaimento mais longo; miolo levemente na cor do texto
    const o = p < 0.35 ? Easing.out(Easing.quad)(p / 0.35) : 1 - Easing.in(Easing.quad)((p - 0.35) / 0.65);
    return (
      <AbsoluteFill style={{background: `radial-gradient(ellipse at center, ${hex(cor)} 0%, ${rgba(cor, 0.92)} 45%, ${rgba(cor, 0.75)} 100%)`,
                            opacity: Math.max(0, Math.min(1, o))}} />
    );
  }

  if (tipo === 'zoom_blur') {
    // vinheta radial: o raio claro fecha até zero no meio e reabre
    const fecha = p < 0.5 ? 1 - suave(p / 0.5) : suave((p - 0.5) / 0.5);
    const raio = fecha * 120;
    return (
      <AbsoluteFill style={{background: `radial-gradient(circle at center, transparent ${Math.max(0, raio - 18)}%, ${rgba(corFundo, 0.85)} ${raio}%, ${hex(corFundo)} ${raio + 6}%)`}} />
    );
  }

  const tamanho = horizontal ? largura : altura;
  if (tipo === 'wipe') {
    // barra inclinada, 130 % do quadro, que atravessa; borda clara na frente
    const desloc = interpolate(suave(p), [0, 1], [-1.5 * tamanho, 1.5 * tamanho]) * sinal;
    const corpo: React.CSSProperties = horizontal
      ? {top: -altura * 0.2, bottom: -altura * 0.2, left: -largura * 0.15, width: largura * 1.3,
         transform: `translateX(${desloc}px) skewX(-10deg)`}
      : {left: -largura * 0.2, right: -largura * 0.2, top: -altura * 0.15, height: altura * 1.3,
         transform: `translateY(${desloc}px) skewY(-6deg)`};
    const grad = horizontal ? '90deg' : '180deg';
    const frente = sinal > 0 ? '100%' : '0%';
    return (
      <AbsoluteFill style={{overflow: 'hidden'}}>
        <div style={{position: 'absolute', ...corpo,
                     background: `linear-gradient(${grad}, ${tom(corDestaque, -0.25)}, ${hex(corDestaque)} 50%, ${tom(corDestaque, 0.25)})`,
                     boxShadow: `0 0 ${tamanho * 0.08}px ${rgba(corDestaque, 0.6)}`}}>
          <div style={{position: 'absolute', [horizontal ? 'top' : 'left']: 0, [horizontal ? 'bottom' : 'right']: 0,
                       [horizontal ? 'left' : 'top']: frente, [horizontal ? 'width' : 'height']: tamanho * 0.012,
                       translate: horizontal ? '-50% 0' : '0 -50%', background: '#FFFFFF', opacity: 0.85}} />
        </div>
      </AbsoluteFill>
    );
  }

  // slide: o painel entra pelo lado da direção até cobrir (0→0,5) e sai
  // pelo lado oposto (0,5→1)
  const entra = p < 0.5 ? 1 - suave(p / 0.5) : 0;
  const saiP = p >= 0.5 ? suave((p - 0.5) / 0.5) : 0;
  const desloc = (entra * -sinal + saiP * sinal) * tamanho;
  return (
    <AbsoluteFill style={{overflow: 'hidden'}}>
      <AbsoluteFill style={{background: `linear-gradient(${horizontal ? '90deg' : '180deg'}, ${tom(corFundo, 0.08)}, ${hex(corFundo)})`,
                            transform: horizontal ? `translateX(${desloc}px)` : `translateY(${desloc}px)`,
                            boxShadow: `0 0 ${tamanho * 0.1}px rgba(0,0,0,.6)`}}>
        <div style={{position: 'absolute',
                     ...(horizontal ? {top: 0, bottom: 0, width: tamanho * 0.01, [sinal > 0 ? 'right' : 'left']: 0}
                                    : {left: 0, right: 0, height: tamanho * 0.01, [sinal > 0 ? 'bottom' : 'top']: 0}),
                     background: hex(corDestaque), boxShadow: `0 0 ${tamanho * 0.03}px ${rgba(corDestaque, 0.8)}`}} />
      </AbsoluteFill>
    </AbsoluteFill>
  );
};
