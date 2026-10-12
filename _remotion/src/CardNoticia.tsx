import React from 'react';
import {AbsoluteFill, Img, useCurrentFrame, useVideoConfig} from 'remotion';
import {z} from 'zod';
import {abrindo, ajustarCorpo, entrada3D, fechando, hex, propsComuns, rgba, sombraTexto, vidro} from './comum';
import {familia} from './fontes';

export const cardNoticiaSchema = z.object({
  ...propsComuns,
  titulo: z.string().default('Manchete da notícia'),
  veiculo: z.string().default(''),
  data: z.string().default(''),
  dominio: z.string().default(''),
  variante: z.enum(['manchete', 'print', 'urgente', 'lateral', 'tela_cheia']).default('manchete'),
  // data URL (base64) da imagem do print; vazio = placeholder discreto
  imagem: z.string().default(''),
  lado: z.enum(['esquerda', 'direita']).default('direita'),
  corCaixa: z.string().default('0C0C10'),
  largura_frac: z.number().min(0.3).max(1).default(0.9),
  corUrgente: z.string().default('E0312D'),
});

export type CardNoticiaProps = z.infer<typeof cardNoticiaSchema>;

/** Ícone de "link" desenhado (sem asset externo). */
const IconeLink: React.FC<{tam: number; cor: string}> = ({tam, cor}) => (
  <svg width={tam} height={tam} viewBox="0 0 24 24" fill="none" stroke={cor} strokeWidth={2.2}
       strokeLinecap="round" strokeLinejoin="round">
    <path d="M10 13a5 5 0 0 0 7 0l3-3a5 5 0 0 0-7-7l-1 1" />
    <path d="M14 11a5 5 0 0 0-7 0l-3 3a5 5 0 0 0 7 7l1-1" />
  </svg>
);

/** Placeholder de imagem: moldura com montanhas e sol, bem discreto. */
const Placeholder: React.FC<{cor: string}> = ({cor}) => (
  <svg width="38%" height="60%" viewBox="0 0 100 70" fill="none" stroke={cor} strokeWidth={2}
       strokeLinecap="round" strokeLinejoin="round" style={{opacity: 0.35}}>
    <rect x="4" y="4" width="92" height="62" rx="8" />
    <circle cx="32" cy="24" r="8" />
    <path d="M8 60 L36 36 L52 50 L66 40 L92 60" />
  </svg>
);

/** Cartão de notícia premium em vidro fosco. Título LEGÍVEL no celular:
 *  nunca abaixo de 48 px em 1080 de largura, auto-ajustado para caber em
 *  até 4 linhas (acima disso corta com reticências em vez de encolher).
 *  Entrada com leve inclinação 3D (rotateX/rotateY ~8° → 0, opacidade e
 *  deslize) e saída inversa. Variantes: manchete, print, urgente, lateral,
 *  tela_cheia. */
export const CardNoticia: React.FC<CardNoticiaProps> = ({
  largura, altura, x, y, cor, corDestaque, fonte, escala, titulo, veiculo, data, dominio,
  variante, imagem, lado, corCaixa, largura_frac, corUrgente, duracaoEntrada, duracaoSaida,
}) => {
  const frame = useCurrentFrame();
  const {fps, durationInFrames} = useVideoConfig();
  const k = largura / 1080;
  const fam = familia(fonte);
  const lateral = variante === 'lateral';
  const cheia = variante === 'tela_cheia';
  // A escala muda a LARGURA do cartao, nao so a letra: o editor, o layout
  // (camadas.caixa_de: min(0.9, w * escala)) e o preview contam assim. Antes
  // a largura era fixa em 90 % e "encolhe e joga para a direita" saia com o
  // cartao inteiro passando da borda (uso real de 12/10/2026).
  const fracBase = lateral ? Math.min(largura_frac, 0.5) : largura_frac;
  const largCard = largura * (cheia ? 0.92 : Math.min(0.9, fracBase * escala));
  const pad = k * (lateral ? 34 : 44) * Math.min(1.3, Math.max(0.8, escala));
  const raio = k * 34;
  const largTexto = largCard - pad * 2;
  const minPx = k * 48;
  const maxPx = k * (cheia ? 92 : lateral ? 56 : 66) * escala;
  const {fonte: corpo, linhas} = ajustarCorpo(titulo, largTexto, maxPx, minPx, 4, fam);
  const cortou = linhas.join(' ').length < titulo.replace(/\s+/g, ' ').trim().length;
  const meta = Math.max(k * 32, corpo * 0.5);
  const entra = abrindo(frame, fps, duracaoEntrada);
  const sai = fechando(frame, fps, durationInFrames, duracaoSaida);
  const est3d = entrada3D(frame, fps, durationInFrames, duracaoEntrada, duracaoSaida, k * 48, 8);
  // brilho que varre o vidro uma vez depois da entrada
  const brilhoX = abrindo(frame, fps, 1.1, Math.round(duracaoEntrada * fps)) * 220 - 60;
  const altImg = (largCard - pad * 2) * 0.58;
  const corMeta = rgba(cor, 0.7);

  const cabecalho = (veiculo || data) ? (
    <div style={{display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: meta,
                 marginBottom: corpo * 0.35, opacity: abrindo(frame, fps, 0.3, Math.round(duracaoEntrada * 0.5 * fps))}}>
      {veiculo ? (
        <div style={{display: 'flex', alignItems: 'center', gap: meta * 0.45, minWidth: 0}}>
          <span style={{width: meta * 0.5, height: meta * 0.5, borderRadius: '50%', flexShrink: 0,
                        background: `radial-gradient(circle at 35% 35%, ${rgba('FFFFFF', 0.9)}, ${hex(corDestaque)} 55%)`,
                        boxShadow: `0 0 ${meta * 0.6}px ${rgba(corDestaque, 0.6)}`}} />
          <span style={{fontFamily: 'Inter', fontWeight: 700, fontSize: meta * 0.78, letterSpacing: meta * 0.12,
                        textTransform: 'uppercase', color: hex(corDestaque), whiteSpace: 'nowrap',
                        overflow: 'hidden', textOverflow: 'ellipsis'}}>
            {veiculo}
          </span>
        </div>
      ) : <span />}
      {data ? (
        <span style={{fontFamily: 'Inter', fontWeight: 500, fontSize: meta * 0.72, color: corMeta,
                      whiteSpace: 'nowrap'}}>{data}</span>
      ) : null}
    </div>
  ) : null;

  const rodape = dominio ? (
    <div style={{display: 'flex', alignItems: 'center', gap: meta * 0.4, marginTop: corpo * 0.42,
                 paddingTop: corpo * 0.3, borderTop: `1px solid ${rgba('FFFFFF', 0.14)}`,
                 opacity: abrindo(frame, fps, 0.3, Math.round(duracaoEntrada * 0.9 * fps))}}>
      <IconeLink tam={meta * 0.8} cor={corMeta} />
      <span style={{fontFamily: 'Inter', fontWeight: 500, fontSize: meta * 0.7, color: corMeta,
                    letterSpacing: meta * 0.02, whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis'}}>
        {dominio}
      </span>
    </div>
  ) : null;

  const tituloEl = (
    <div style={{fontFamily: fam, fontSize: corpo, lineHeight: 1.12, color: hex(cor), letterSpacing: -corpo * 0.012,
                 textShadow: sombraTexto(corpo * 0.6)}}>
      {linhas.map((l, i) => (
        <div key={i} style={{whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis',
                             opacity: abrindo(frame, fps, 0.35, Math.round((duracaoEntrada * 0.35 + i * 0.06) * fps)),
                             transform: `translateY(${(1 - abrindo(frame, fps, 0.35, Math.round((duracaoEntrada * 0.35 + i * 0.06) * fps))) * corpo * 0.25}px)`}}>
          {l}{cortou && i === linhas.length - 1 ? '…' : ''}
        </div>
      ))}
    </div>
  );

  const imagemEl = variante === 'print' ? (
    <div style={{width: '100%', height: altImg, borderRadius: raio * 0.6, overflow: 'hidden', marginBottom: corpo * 0.45,
                 border: `1px solid ${rgba('FFFFFF', 0.2)}`, position: 'relative',
                 background: `linear-gradient(160deg, ${rgba('FFFFFF', 0.1)}, ${rgba('FFFFFF', 0.03)})`,
                 boxShadow: `inset 0 0 0 1px ${rgba('000000', 0.3)}, inset 0 ${k * 10}px ${k * 30}px ${rgba('000000', 0.35)}`,
                 display: 'grid', placeItems: 'center'}}>
      {imagem ? (
        <Img src={imagem} style={{width: '100%', height: '100%', objectFit: 'cover', display: 'block'}} />
      ) : <Placeholder cor={hex(cor)} />}
      <div style={{position: 'absolute', inset: 0, pointerEvents: 'none',
                   background: `linear-gradient(180deg, ${rgba('FFFFFF', 0.08)}, transparent 40%)`}} />
    </div>
  ) : null;

  const faixaUrgente = variante === 'urgente' ? (
    <div style={{position: 'absolute', left: pad * 0.6, top: -meta * 1.35, zIndex: 2,
                 display: 'flex', alignItems: 'center', gap: meta * 0.5,
                 padding: `${meta * 0.5}px ${meta * 1.1}px`, borderRadius: meta * 0.6,
                 background: `linear-gradient(180deg, ${rgba('FFFFFF', 0.18)}, transparent 50%), ${hex(corUrgente)}`,
                 boxShadow: `0 ${meta * 0.3}px ${meta * 1}px ${rgba(corUrgente, 0.45)}`,
                 transform: `translateX(${(1 - abrindo(frame, fps, 0.4, Math.round(duracaoEntrada * 0.4 * fps))) * -40}px)`,
                 opacity: abrindo(frame, fps, 0.3, Math.round(duracaoEntrada * 0.4 * fps))}}>
      <span style={{width: meta * 0.55, height: meta * 0.55, borderRadius: '50%', background: '#FFFFFF',
                    boxShadow: `0 0 0 ${meta * (0.15 + 0.25 * (0.5 + 0.5 * Math.sin(frame / fps * 6.5)))}px ${rgba('FFFFFF', 0.35)}`,
                    opacity: 0.75 + 0.25 * Math.sin(frame / fps * 6.5)}} />
      <span style={{fontFamily: 'Inter', fontWeight: 800, fontSize: meta * 1.05, letterSpacing: meta * 0.16,
                    color: '#FFFFFF', textTransform: 'uppercase'}}>URGENTE</span>
    </div>
  ) : null;

  // posição: lateral ancora no lado; as outras centram em (x, y)
  const posicao: React.CSSProperties = lateral
    ? {top: `${y * 100}%`, translate: '0 -50%',
       ...(lado === 'esquerda' ? {left: largura * 0.04} : {right: largura * 0.04})}
    : {left: `${x * 100}%`, top: `${cheia ? 0.5 * 100 : y * 100}%`, translate: '-50% -50%'};

  return (
    <AbsoluteFill style={{backgroundColor: 'transparent', perspective: k * 1400}}>
      <div style={{position: 'absolute', width: largCard, ...posicao, ...est3d}}>
        {faixaUrgente}
        <div style={{...vidro(raio, corCaixa, cheia ? 0.72 : 0.6), padding: pad, position: 'relative', overflow: 'hidden',
                     minHeight: cheia ? altura * 0.42 : undefined, display: 'flex', flexDirection: 'column',
                     justifyContent: cheia ? 'center' : 'flex-start'}}>
          {/* barra de acento com brilho */}
          <div style={{position: 'absolute', left: 0, top: pad * 0.9, bottom: pad * 0.9, width: Math.max(3, k * 7),
                       borderRadius: k * 4, background: `linear-gradient(180deg, ${rgba(corDestaque, 1)}, ${rgba(corDestaque, 0.55)})`,
                       boxShadow: `0 0 ${k * 18}px ${rgba(corDestaque, 0.55)}`,
                       transform: `scaleY(${entra})`, transformOrigin: 'top'}} />
          {/* varredura de luz */}
          <div style={{position: 'absolute', top: -pad, bottom: -pad, width: largCard * 0.35, left: `${brilhoX}%`,
                       background: `linear-gradient(100deg, transparent, ${rgba('FFFFFF', 0.09)}, transparent)`,
                       transform: 'skewX(-14deg)', pointerEvents: 'none', opacity: 1 - sai}} />
          <div style={{paddingLeft: pad * 0.25}}>
            {cabecalho}
            {imagemEl}
            {tituloEl}
            {rodape}
          </div>
        </div>
      </div>
    </AbsoluteFill>
  );
};
