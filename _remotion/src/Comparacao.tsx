import React from 'react';
import {AbsoluteFill, useCurrentFrame, useVideoConfig} from 'remotion';
import {z} from 'zod';
import {abrindo, contraste, fechando, hex, molaReal, propsComuns, rgba, vidro} from './comum';
import {familia} from './fontes';

export const comparacaoSchema = z.object({
  ...propsComuns,
  y: z.number().min(0).max(1).default(0.2),
  titulo: z.string().default(''),
  a_titulo: z.string().default('Antes'),
  a_itens: z.array(z.string()).max(4).default([]),
  b_titulo: z.string().default('Depois'),
  b_itens: z.array(z.string()).max(4).default([]),
  corCaixa: z.string().default('0C0C10'),
  largura_frac: z.number().min(0.4).max(1).default(0.92),
  altura_frac: z.number().min(0.14).max(0.6).default(0.3),
});

export type ComparacaoProps = z.infer<typeof comparacaoSchema>;

/** Dois lados lado a lado (referência 4, "antes e depois"): o A entra em
 *  tom neutro, o B na cor de destaque, e a pílula "VS" se acende entre eles.
 *  Cada lado tem um título e até 4 linhas que entram em cascata. */
export const Comparacao: React.FC<ComparacaoProps> = ({
  largura, altura, x, y, cor, corDestaque, fonte, escala, titulo, a_titulo, a_itens, b_titulo, b_itens, corCaixa,
  largura_frac, altura_frac, duracaoEntrada, duracaoSaida,
}) => {
  const frame = useCurrentFrame();
  const {fps, durationInFrames} = useVideoConfig();
  const W = largura * largura_frac * Math.min(1, escala);
  const H = altura * altura_frac * Math.min(1, escala);
  const u = H / 100;
  const sai = fechando(frame, fps, durationInFrames, duracaoSaida);
  const entra = molaReal(frame, fps, {dur: duracaoEntrada * 1.3, rebote: 0.1});
  const folga = W * 0.025;
  const vsPx = Math.max(26, u * 12);
  const miolo = Math.max(folga, vsPx * 0.95);                     // espaco entre as colunas: o VS cabe nele sem cobrir texto
  const lado = (W - folga * 2 - miolo) / 2;
  const topoTitulo = titulo ? H * 0.2 : 0;

  const coluna = (nome: string, itens: string[], destaque: boolean, idx: number) => {
    const cx = destaque ? corDestaque : cor;
    const chega = molaReal(frame, fps, {inicio: Math.round((duracaoEntrada * 0.5 + idx * 0.25) * fps), dur: 0.55, rebote: 0.12});
    const itemPx = Math.max(12, u * 6.4);
    return (
      <div style={{position: 'absolute', top: topoTitulo + H * 0.04, bottom: H * 0.05, width: lado,
                   left: folga + idx * (lado + miolo), borderRadius: H * 0.05,
                   background: destaque ? `linear-gradient(160deg, ${rgba(corDestaque, 0.2)}, ${rgba(corDestaque, 0.05)})`
                                         : `linear-gradient(160deg, ${rgba('FFFFFF', 0.09)}, ${rgba('FFFFFF', 0.02)})`,
                   border: `1px solid ${rgba(cx, destaque ? 0.55 : 0.2)}`, padding: `${u * 5}px ${u * 5}px`,
                   opacity: Math.min(1, chega * 1.4), transform: `translateX(${(1 - chega) * (idx ? 1 : -1) * u * 14}px)`,
                   boxShadow: destaque ? `0 0 ${u * 6}px ${rgba(corDestaque, 0.25)}` : 'none', overflow: 'hidden'}}>
        <div style={{fontFamily: familia(fonte), fontSize: Math.max(13, Math.min(u * 9.5, (lado - u * 10) / (Math.max(4, nome.length) * 0.62))),
                     lineHeight: 1.05, color: hex(cx), whiteSpace: 'nowrap'}}>
          {nome}
        </div>
        <div style={{height: Math.max(2, u * 0.5), width: '42%', margin: `${u * 2.4}px 0 ${u * 3}px`,
                     background: `linear-gradient(90deg, ${rgba(cx, 0.9)}, transparent)`}} />
        {itens.map((t, i) => {
          const surge = abrindo(frame, fps, 0.35, Math.round((duracaoEntrada + 0.35 + idx * 0.2 + i * 0.3) * fps));
          return (
            <div key={i} style={{display: 'flex', alignItems: 'flex-start', gap: u * 2.4, marginTop: i ? u * 2.6 : 0,
                                 opacity: surge, transform: `translateY(${(1 - surge) * u * 3}px)`}}>
              <span style={{flexShrink: 0, marginTop: itemPx * 0.38, width: itemPx * 0.46, height: itemPx * 0.46, borderRadius: '50%',
                            background: hex(cx), boxShadow: `0 0 ${u * 2}px ${rgba(cx, 0.6)}`}} />
              <span style={{fontFamily: 'Inter', fontWeight: 600, fontSize: itemPx, lineHeight: 1.15, color: hex(cor)}}>{t}</span>
            </div>
          );
        })}
      </div>
    );
  };

  const vs = molaReal(frame, fps, {inicio: Math.round((duracaoEntrada * 0.5 + 0.35) * fps), dur: 0.5, rebote: 0.3});
  return (
    <AbsoluteFill style={{backgroundColor: 'transparent'}}>
      <div style={{position: 'absolute', left: `${x * 100}%`, top: `${y * 100}%`, translate: '-50% -50%',
                   width: W, height: H, opacity: Math.min(1, entra * 1.5) * (1 - sai),
                   transform: `scale(${0.94 + 0.06 * entra - sai * 0.05})`, ...vidro(H * 0.07, corCaixa, 0.66), overflow: 'hidden'}}>
        {titulo ? (
          <div style={{position: 'absolute', left: folga * 1.4, right: folga * 1.4, top: H * 0.07, display: 'flex', alignItems: 'center',
                       gap: u * 3, fontFamily: 'Inter', fontWeight: 700, fontSize: Math.max(12, u * 7), letterSpacing: u * 0.9,
                       textTransform: 'uppercase', color: hex(corDestaque), whiteSpace: 'nowrap'}}>
            <span>{titulo}</span>
            <span style={{flex: 1, height: 1, background: `linear-gradient(90deg, ${rgba(corDestaque, 0.6)}, transparent)`}} />
          </div>
        ) : null}
        {coluna(a_titulo, a_itens, false, 0)}
        {coluna(b_titulo, b_itens, true, 1)}
        <div style={{position: 'absolute', left: '50%', top: topoTitulo + (H - topoTitulo) / 2, translate: '-50% -50%',
                     width: vsPx * 1.5, height: vsPx * 1.5, borderRadius: '50%', display: 'grid', placeItems: 'center',
                     background: hex(corDestaque), color: contraste(corDestaque), fontFamily: 'Inter', fontWeight: 800,
                     fontSize: vsPx * 0.62, boxShadow: `0 0 ${u * 5}px ${rgba(corDestaque, 0.6)}`,
                     transform: `scale(${Math.min(1.1, vs)})`, opacity: Math.min(1, vs * 1.5)}}>
          VS
        </div>
      </div>
    </AbsoluteFill>
  );
};
