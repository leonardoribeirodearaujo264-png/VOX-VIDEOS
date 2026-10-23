import React from 'react';
import {AbsoluteFill, Easing, interpolate, useCurrentFrame, useVideoConfig} from 'remotion';
import {z} from 'zod';
import {fechando, hex, molaReal, propsComuns, rgba, vidro} from './comum';
import {familia} from './fontes';

export const linhaTempoSchema = z.object({
  ...propsComuns,
  y: z.number().min(0).max(1).default(0.2),
  titulo: z.string().default(''),
  // cada marco: `rotulo` grande (ex.: "30 dias") e `texto` curto embaixo
  marcos: z.array(z.object({rotulo: z.string(), texto: z.string().default('')})).min(2).max(5).default([
    {rotulo: 'inicio', texto: ''}, {rotulo: 'fim', texto: ''},
  ]),
  corCaixa: z.string().default('0C0C10'),
  largura_frac: z.number().min(0.4).max(1).default(0.92),
  altura_frac: z.number().min(0.12).max(0.6).default(0.3),
});

export type LinhaTempoProps = z.infer<typeof linhaTempoSchema>;

/** Linha do tempo horizontal (prazos e etapas): a linha se desenha, cada
 *  marco aparece em ordem com o rótulo grande em cima e o texto embaixo, e
 *  o último fica aceso com brilho. Só mostra o que veio nas props. */
export const LinhaTempo: React.FC<LinhaTempoProps> = ({
  largura, altura, x, y, cor, corDestaque, fonte, escala, titulo, marcos, corCaixa, largura_frac, altura_frac,
  duracaoEntrada, duracaoSaida,
}) => {
  const frame = useCurrentFrame();
  const {fps, durationInFrames} = useVideoConfig();
  const W = largura * largura_frac * Math.min(1, escala);
  const H = altura * altura_frac * Math.min(1, escala);
  const u = H / 100;
  const sai = fechando(frame, fps, durationInFrames, duracaoSaida);
  const entra = molaReal(frame, fps, {dur: duracaoEntrada * 1.3, rebote: 0.1});
  const seg = frame / fps;
  const inicio = duracaoEntrada * 0.7;
  const fim = Math.max(inicio + 0.6, durationInFrames / fps - duracaoSaida - 0.6);
  const prog = interpolate(seg, [inicio, fim], [0, 1], {
    easing: Easing.bezier(0.45, 0, 0.2, 1), extrapolateLeft: 'clamp', extrapolateRight: 'clamp'});
  const n = marcos.length;
  const padX = W * 0.12;
  const linhaY = H * (titulo ? 0.56 : 0.5);
  const xDe = (i: number) => padX + (i / (n - 1)) * (W - padX * 2);
  const rotuloPx = Math.max(16, Math.min(u * 11, (W - padX * 2) / n / 5.2));
  const textoPx = Math.max(11, u * 5.8);
  const larguraTexto = Math.min((W - padX * 2) / (n - 1) * 0.92, W * 0.34);
  // caixa de texto centrada no marco, mas sempre dentro do painel (os marcos das pontas ficam perto da borda)
  const esq = (i: number) => Math.min(Math.max(xDe(i) - larguraTexto / 2, W * 0.03), W - W * 0.03 - larguraTexto);

  return (
    <AbsoluteFill style={{backgroundColor: 'transparent'}}>
      <div style={{position: 'absolute', left: `${x * 100}%`, top: `${y * 100}%`, translate: '-50% -50%',
                   width: W, height: H, opacity: Math.min(1, entra * 1.5) * (1 - sai),
                   transform: `scale(${0.94 + 0.06 * entra - sai * 0.05})`, ...vidro(H * 0.07, corCaixa, 0.66), overflow: 'hidden'}}>
        {titulo ? (
          <div style={{position: 'absolute', left: padX * 0.6, right: padX * 0.6, top: H * 0.07, display: 'flex', alignItems: 'center',
                       gap: u * 3, fontFamily: 'Inter', fontWeight: 700, fontSize: Math.max(12, u * 7), letterSpacing: u * 0.9,
                       textTransform: 'uppercase', color: hex(corDestaque), whiteSpace: 'nowrap'}}>
            <span>{titulo}</span>
            <span style={{flex: 1, height: 1, background: `linear-gradient(90deg, ${rgba(corDestaque, 0.6)}, transparent)`}} />
          </div>
        ) : null}
        <div style={{position: 'absolute', left: padX, right: padX, top: linhaY - u * 0.5, height: Math.max(3, u * 1),
                     borderRadius: u, background: rgba(cor, 0.16)}} />
        <div style={{position: 'absolute', left: padX, width: (W - padX * 2) * prog, top: linhaY - u * 0.5, height: Math.max(3, u * 1),
                     borderRadius: u, background: `linear-gradient(90deg, ${rgba(corDestaque, 0.55)}, ${hex(corDestaque)})`,
                     boxShadow: `0 0 ${u * 3}px ${rgba(corDestaque, 0.6)}`}} />
        {marcos.map((m, i) => {
          const t = i / (n - 1);
          const pop = molaReal(frame, fps, {inicio: Math.round((inicio + t * (fim - inicio) * 0.85) * fps), dur: 0.5, rebote: 0.25});
          const eUlt = i === n - 1;
          const raio = (eUlt ? u * 3.6 : u * 2.6) * Math.min(1, pop);
          return (
            <React.Fragment key={i}>
              <div style={{position: 'absolute', left: xDe(i), top: linhaY, translate: '-50% -50%', width: raio * 2, height: raio * 2,
                           borderRadius: '50%', background: eUlt ? hex(corDestaque) : hex(cor),
                           border: `${Math.max(2, u * 0.8)}px solid ${hex(corDestaque)}`,
                           boxShadow: eUlt ? `0 0 ${u * 6}px ${rgba(corDestaque, 0.7)}` : 'none'}} />
              <div style={{position: 'absolute', left: esq(i), bottom: H - linhaY + u * 6, textAlign: 'center',
                           width: larguraTexto, fontFamily: familia(fonte), fontSize: eUlt ? rotuloPx * 1.12 : rotuloPx, lineHeight: 1.05,
                           color: eUlt ? hex(corDestaque) : hex(cor), opacity: Math.min(1, pop * 1.4),
                           transform: `translateY(${(1 - Math.min(1, pop)) * u * 4}px)`, whiteSpace: 'nowrap'}}>
                {m.rotulo}
              </div>
              {m.texto ? (
                <div style={{position: 'absolute', left: esq(i), top: linhaY + u * 6.5, textAlign: 'center',
                             width: larguraTexto, fontFamily: 'Inter', fontWeight: 600, fontSize: textoPx, lineHeight: 1.15,
                             color: rgba(cor, 0.85), opacity: Math.min(1, pop * 1.3)}}>
                  {m.texto}
                </div>
              ) : null}
            </React.Fragment>
          );
        })}
      </div>
    </AbsoluteFill>
  );
};
