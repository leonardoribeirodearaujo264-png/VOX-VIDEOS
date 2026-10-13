import React from 'react';
import {
  AbsoluteFill,
  Easing,
  interpolate,
  useCurrentFrame,
  useVideoConfig,
} from 'remotion';
import {ESTILOS, type DefinicaoEstilo} from './estilos';
import type {BlocoLegenda, Palavra} from './tipos';

const LARGURA_BASE = 720;
const SAIDA_FRAMES = 7;
const easeOut = Easing.bezier(0.16, 1, 0.3, 1);

const progresso = (frame: number, inicio: number, duracao: number) =>
  interpolate(frame, [inicio, inicio + duracao], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: easeOut,
  });

const msParaFrame = (ms: number, fps: number) => Math.round((ms / 1000) * fps);

type PalavraAnimadaProps = {
  palavra: Palavra;
  estilo: React.CSSProperties;
  escala: number;
  deslocamentoY?: number;
  tremor?: {y: number; rot: number};
};

const PalavraAnimada: React.FC<PalavraAnimadaProps> = ({
  palavra,
  estilo,
  escala,
  deslocamentoY = 0,
  tremor,
}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const p = progresso(frame, msParaFrame(palavra.ms, fps), 8);
  const ty = (1 - p) * (tremor ? tremor.y : 7);
  const rot = tremor ? (1 - p) * tremor.rot : 0;

  return (
    <span
      style={{
        ...estilo,
        fontSize: (estilo.fontSize as number) * escala,
        letterSpacing: ((estilo.letterSpacing as number) ?? 0) * escala,
        display: 'inline-block',
        opacity: p,
        filter: `blur(${(1 - p) * 9 * escala}px)`,
        transform: `translateY(${(ty + deslocamentoY) * escala}px) rotate(${rot}deg) scale(${1.06 - 0.06 * p})`,
        transformOrigin: 'left bottom',
      }}
    >
      {palavra.texto}
    </span>
  );
};

const Destaque: React.FC<{palavra: Palavra; def: DefinicaoEstilo; escala: number}> = ({
  palavra,
  def,
  escala,
}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const inicio = msParaFrame(palavra.ms, fps);
  const p = progresso(frame, inicio, 10);
  // O halo acende depois que a palavra já está nítida, como no original.
  const brilho =
    interpolate(frame, [inicio + 3, inicio + 22], [0, def.forcaBrilho], {
      extrapolateLeft: 'clamp',
      extrapolateRight: 'clamp',
    });

  const tipografia: React.CSSProperties = {
    ...def.destaque,
    fontSize: (def.destaque.fontSize as number) * escala,
    letterSpacing: ((def.destaque.letterSpacing as number) ?? 0) * escala,
    whiteSpace: 'nowrap',
    // Respiro para o itálico não ser cortado pelo background-clip.
    padding: `0 ${0.14 * (def.destaque.fontSize as number) * escala}px`,
    margin: `0 ${-0.14 * (def.destaque.fontSize as number) * escala}px`,
  };

  const raio = def.raioBrilho * escala;

  return (
    <div
      style={{
        position: 'relative',
        opacity: p,
        filter: `blur(${(1 - p) * 16 * escala}px)`,
        transform: `scale(${1.14 - 0.14 * p})`,
        transformOrigin: 'center center',
      }}
    >
      {/* Halo largo */}
      <span
        aria-hidden
        style={{
          ...tipografia,
          position: 'absolute',
          inset: 0,
          color: def.corBrilho,
          filter: `blur(${raio}px)`,
          opacity: brilho,
        }}
      >
        {palavra.texto}
      </span>
      {/* Halo curto, dá o "neon" colado na letra */}
      <span
        aria-hidden
        style={{
          ...tipografia,
          position: 'absolute',
          inset: 0,
          color: def.corBrilho,
          filter: `blur(${raio * 0.35}px)`,
          opacity: brilho * 0.9,
        }}
      >
        {palavra.texto}
      </span>
      <span
        style={{
          ...tipografia,
          position: 'relative',
          display: 'inline-block',
          backgroundImage: def.gradiente,
          WebkitBackgroundClip: 'text',
          backgroundClip: 'text',
          WebkitTextFillColor: 'transparent',
          color: 'transparent',
          filter: `drop-shadow(${def.sombraDestaque})`,
        }}
      >
        {palavra.texto}
      </span>
    </div>
  );
};

export const BlocoLegendaPremium: React.FC<{bloco: BlocoLegenda}> = ({bloco}) => {
  const frame = useCurrentFrame();
  const {fps, width, height} = useVideoConfig();
  const def = ESTILOS[bloco.estilo];
  const escala = width / LARGURA_BASE;

  const primeiroMs = Math.min(
    ...[...bloco.topo, bloco.destaque, ...bloco.base].map((p) => p.ms),
  );
  const entrada = msParaFrame(primeiroMs, fps);
  const fim = msParaFrame(bloco.fimMs, fps);
  if (frame < entrada || frame >= fim) return null;

  const s = interpolate(frame, [fim - SAIDA_FRAMES, fim], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: Easing.in(Easing.quad),
  });

  const pos = bloco.posicao ?? {x: 0.5, y: 0.62};
  const espaco = 0.26;

  const linhaBase: React.CSSProperties =
    def.alinharBase === 'espalhado'
      ? {justifyContent: 'space-between', padding: `0 ${def.recuoBase * escala}px`}
      : {
          justifyContent: def.alinharBase,
          gap: `0 ${espaco}em`,
          [def.alinharBase === 'flex-end' ? 'paddingRight' : 'paddingLeft']:
            def.recuoBase * escala,
        };

  return (
    <div
      style={{
        position: 'absolute',
        left: pos.x * width,
        top: pos.y * height,
        transform: `translate(-50%, -50%) scale(${1 + 0.05 * s})`,
        opacity: 1 - s,
        filter: `blur(${s * 14 * escala}px)`,
        display: 'flex',
        flexDirection: 'column',
        alignItems: 'stretch',
      }}
    >
      {bloco.topo.length > 0 && (
        <div
          style={{
            display: 'flex',
            justifyContent: def.alinharTopo,
            gap: `0 ${espaco * (def.topo.fontSize as number) * escala}px`,
            paddingLeft: def.alinharTopo === 'flex-start' ? def.recuoTopo * escala : 0,
            marginBottom: def.colarTopo * escala,
            position: 'relative',
            zIndex: 2,
          }}
        >
          {bloco.topo.map((p, i) => (
            <PalavraAnimada
              key={i}
              palavra={p}
              estilo={def.topo}
              escala={escala}
              tremor={
                def.tremorTopo
                  ? {y: i % 2 === 0 ? 12 : -9, rot: i % 2 === 0 ? -5 : 4}
                  : undefined
              }
            />
          ))}
        </div>
      )}

      <div style={{display: 'flex', justifyContent: 'center', zIndex: 1}}>
        <Destaque palavra={bloco.destaque} def={def} escala={escala} />
      </div>

      {bloco.base.length > 0 && (
        <div
          style={{
            display: 'flex',
            marginTop: def.colarBase * escala,
            position: 'relative',
            zIndex: 2,
            ...linhaBase,
            gap:
              def.alinharBase === 'espalhado'
                ? undefined
                : `0 ${espaco * (def.base.fontSize as number) * escala}px`,
          }}
        >
          {bloco.base.map((p, i) => (
            <PalavraAnimada
              key={i}
              palavra={p}
              estilo={def.base}
              escala={escala}
              deslocamentoY={def.escadaBase[Math.min(i, def.escadaBase.length - 1)]}
            />
          ))}
        </div>
      )}
    </div>
  );
};

/** Camada transparente com todos os blocos. Use por cima do vídeo no VOX. */
export const LegendasPremium: React.FC<{blocos: BlocoLegenda[]}> = ({blocos}) => (
  <AbsoluteFill style={{pointerEvents: 'none'}}>
    {blocos.map((b, i) => (
      <BlocoLegendaPremium key={i} bloco={b} />
    ))}
  </AbsoluteFill>
);
