import {
  ESTILOS, FPS_PADRAO, LARGURA_BASE, brilhoDestaque, frameEm, janelaBloco,
  msParaFrame, progresso, saidaBloco,
} from "../legendaPremium.js";

/** Porte DOM/CSS do `LegendaPremium.tsx` (Remotion) para o preview.
 *
 *  Mesmos valores, mesma conta por QUADRO: o preview converte o tempo em
 *  quadro (frameEm) e desenha exatamente o que a composição desenharia
 *  nesse quadro. Nada aqui usa hooks: o quadro entra por props, então o
 *  componente é uma função pura do tempo (e testável sem navegador).
 */

function PalavraAnimada({ palavra, estilo, escala, frame, fps, deslocamentoY = 0, tremor }) {
  const p = progresso(frame, msParaFrame(palavra.ms, fps), 8);
  const ty = (1 - p) * (tremor ? tremor.y : 7);
  const rot = tremor ? (1 - p) * tremor.rot : 0;
  return (
    <span
      style={{
        ...estilo,
        fontSize: estilo.fontSize * escala,
        letterSpacing: (estilo.letterSpacing ?? 0) * escala,
        display: "inline-block",
        opacity: p,
        filter: `blur(${(1 - p) * 9 * escala}px)`,
        transform: `translateY(${(ty + deslocamentoY) * escala}px) rotate(${rot}deg) scale(${1.06 - 0.06 * p})`,
        transformOrigin: "left bottom",
      }}
    >
      {palavra.texto}
    </span>
  );
}

function Destaque({ palavra, def, escala, frame, fps }) {
  const inicio = msParaFrame(palavra.ms, fps);
  const p = progresso(frame, inicio, 10);
  // o halo acende depois que a palavra já está nítida
  const brilho = brilhoDestaque(frame, inicio, def.forcaBrilho);

  const tipografia = {
    ...def.destaque,
    fontSize: def.destaque.fontSize * escala,
    letterSpacing: (def.destaque.letterSpacing ?? 0) * escala,
    whiteSpace: "nowrap",
    // respiro para o itálico não ser cortado pelo background-clip
    padding: `0 ${0.14 * def.destaque.fontSize * escala}px`,
    margin: `0 ${-0.14 * def.destaque.fontSize * escala}px`,
  };
  const raio = def.raioBrilho * escala;

  return (
    <div
      data-destaque=""
      style={{
        position: "relative",
        opacity: p,
        filter: `blur(${(1 - p) * 16 * escala}px)`,
        transform: `scale(${1.14 - 0.14 * p})`,
        transformOrigin: "center center",
      }}
    >
      {/* halo largo */}
      <span aria-hidden data-halo="largo"
        style={{ ...tipografia, position: "absolute", inset: 0, color: def.corBrilho,
          filter: `blur(${raio}px)`, opacity: brilho }}>
        {palavra.texto}
      </span>
      {/* halo curto, o "neon" colado na letra */}
      <span aria-hidden data-halo="curto"
        style={{ ...tipografia, position: "absolute", inset: 0, color: def.corBrilho,
          filter: `blur(${raio * 0.35}px)`, opacity: brilho * 0.9 }}>
        {palavra.texto}
      </span>
      <span
        style={{
          ...tipografia,
          position: "relative",
          display: "inline-block",
          backgroundImage: def.gradiente,
          WebkitBackgroundClip: "text",
          backgroundClip: "text",
          WebkitTextFillColor: "transparent",
          color: "transparent",
          filter: `drop-shadow(${def.sombraDestaque})`,
        }}
      >
        {palavra.texto}
      </span>
    </div>
  );
}

export function BlocoLegendaPremium({ bloco, frame, fps, largura, altura }) {
  const def = ESTILOS[bloco?.estilo];
  if (!def || !bloco.destaque) return null;
  const escala = largura / LARGURA_BASE;

  const { entrada, fim } = janelaBloco(bloco, fps);
  if (frame < entrada || frame >= fim) return null;

  const s = saidaBloco(frame, fim);
  const pos = bloco.posicao ?? { x: 0.5, y: 0.62 };
  const espaco = 0.26;
  const topo = bloco.topo || [];
  const base = bloco.base || [];

  const linhaBase = def.alinharBase === "espalhado"
    ? { justifyContent: "space-between", padding: `0 ${def.recuoBase * escala}px` }
    : {
      justifyContent: def.alinharBase,
      gap: `0 ${espaco}em`,
      [def.alinharBase === "flex-end" ? "paddingRight" : "paddingLeft"]: def.recuoBase * escala,
    };

  return (
    <div
      data-bloco-premium={bloco.estilo}
      style={{
        position: "absolute",
        left: pos.x * largura,
        top: pos.y * altura,
        transform: `translate(-50%, -50%) scale(${1 + 0.05 * s})`,
        opacity: 1 - s,
        filter: `blur(${s * 14 * escala}px)`,
        display: "flex",
        flexDirection: "column",
        alignItems: "stretch",
      }}
    >
      {topo.length > 0 && (
        <div
          data-linha="topo"
          style={{
            display: "flex",
            justifyContent: def.alinharTopo,
            gap: `0 ${espaco * def.topo.fontSize * escala}px`,
            paddingLeft: def.alinharTopo === "flex-start" ? def.recuoTopo * escala : 0,
            marginBottom: def.colarTopo * escala,
            position: "relative",
            zIndex: 2,
          }}
        >
          {topo.map((p, i) => (
            <PalavraAnimada key={i} palavra={p} estilo={def.topo} escala={escala}
              frame={frame} fps={fps}
              tremor={def.tremorTopo
                ? { y: i % 2 === 0 ? 12 : -9, rot: i % 2 === 0 ? -5 : 4 }
                : undefined} />
          ))}
        </div>
      )}

      <div style={{ display: "flex", justifyContent: "center", zIndex: 1 }}>
        <Destaque palavra={bloco.destaque} def={def} escala={escala} frame={frame} fps={fps} />
      </div>

      {base.length > 0 && (
        <div
          data-linha="base"
          style={{
            display: "flex",
            marginTop: def.colarBase * escala,
            position: "relative",
            zIndex: 2,
            ...linhaBase,
            gap: def.alinharBase === "espalhado"
              ? undefined
              : `0 ${espaco * def.base.fontSize * escala}px`,
          }}
        >
          {base.map((p, i) => (
            <PalavraAnimada key={i} palavra={p} estilo={def.base} escala={escala}
              frame={frame} fps={fps}
              deslocamentoY={def.escadaBase[Math.min(i, def.escadaBase.length - 1)]} />
          ))}
        </div>
      )}
    </div>
  );
}

/** Camada transparente com todos os blocos, numa caixa largura×altura px
 *  (o palco do preview). `tempo` em segundos, no relógio do vídeo-fonte. */
export default function LegendasPremium({ blocos, tempo, largura, altura, fps = FPS_PADRAO }) {
  if (!blocos?.length || !largura || !altura) return null;
  const frame = frameEm(tempo || 0, fps);
  return (
    <div
      data-legendas-premium=""
      style={{
        position: "absolute", left: 0, top: 0, width: largura, height: altura,
        display: "flex", flexDirection: "column", pointerEvents: "none",
      }}
    >
      {blocos.map((b, i) => (
        <BlocoLegendaPremium key={i} bloco={b} frame={frame} fps={fps}
          largura={largura} altura={altura} />
      ))}
    </div>
  );
}
