import React from 'react';
import {AbsoluteFill, useCurrentFrame, useVideoConfig} from 'remotion';
import {z} from 'zod';
import {abrindo, fechando, hex, molaReal, propsComuns, rgba, tom} from './comum';
import {familia} from './fontes';

export const juridicoSchema = z.object({
  ...propsComuns,
  item: z.enum(['balanca', 'martelo', 'documento', 'codigo', 'calendario']).default('balanca'),
  // texto curto na face (calendário: "15/03"; código: "CPC")
  texto: z.string().default(''),
  // pop (cresce com mola) ou queda (cai de cima e assenta)
  entrada: z.enum(['pop', 'queda']).default('queda'),
});

export type JuridicoProps = z.infer<typeof juridicoSchema>;

/** Elementos jurídicos em 2,5D (balança, martelo, documento, código,
 *  calendário): camadas SVG com gradientes metálicos derivados da cor de
 *  destaque, luz, sombra projetada no chão, flutuação leve com rotação em
 *  perspectiva e varredura de luz. Nada de ícone chapado: tudo tem volume.
 *  Entrada com pop ou queda; saída sobe, encolhe e some. */
export const Juridico: React.FC<JuridicoProps> = ({
  largura, x, y, cor, corDestaque, fonte, escala, item, texto, entrada, duracaoEntrada, duracaoSaida,
}) => {
  const frame = useCurrentFrame();
  const {fps, durationInFrames} = useVideoConfig();
  const t = frame / fps;
  const k = largura / 1080;
  const tam = k * 460 * escala;
  const sai = fechando(frame, fps, durationInFrames, duracaoSaida);
  const a = molaReal(frame, fps, {dur: duracaoEntrada * 1.5, rebote: entrada === 'queda' ? 0.3 : 0.22});
  const opac = abrindo(frame, fps, Math.min(0.25, duracaoEntrada)) * (1 - sai);
  const flutua = Math.sin(t * 1.7) * tam * 0.012;
  const giroY = Math.sin(t * 0.9) * 9;
  const giroX = Math.sin(t * 0.7 + 1) * 4;
  const queda = entrada === 'queda' ? (1 - a) * -tam * 0.35 : 0;
  const esc = entrada === 'pop' ? 0.55 + 0.45 * a : 0.9 + 0.1 * a;
  const varre = abrindo(frame, fps, 1.3, Math.round(duracaoEntrada * 1.4 * fps));
  // cores derivadas da identidade
  const d = hex(corDestaque);
  const ouroClaro = tom(corDestaque, 0.55), ouroEscuro = tom(corDestaque, -0.45), ouroFundo = tom(corDestaque, -0.72);
  const papel = hex(cor), papelEscuro = tom(cor, -0.16), tinta = tom(cor, -0.85);
  const madeira = tom(corDestaque, -0.5), madeiraClara = tom(corDestaque, -0.22);
  const fam = familia(fonte);

  const defs = (
    <defs>
      <linearGradient id="gMetal" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0" stopColor={ouroClaro} /><stop offset="0.45" stopColor={d} /><stop offset="1" stopColor={ouroEscuro} />
      </linearGradient>
      <linearGradient id="gMetalH" x1="0" y1="0" x2="1" y2="0">
        <stop offset="0" stopColor={ouroEscuro} /><stop offset="0.35" stopColor={ouroClaro} />
        <stop offset="0.6" stopColor={d} /><stop offset="1" stopColor={ouroEscuro} />
      </linearGradient>
      <linearGradient id="gMadeira" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0" stopColor={madeiraClara} /><stop offset="1" stopColor={madeira} />
      </linearGradient>
      <linearGradient id="gPapel" x1="0" y1="0" x2="1" y2="1">
        <stop offset="0" stopColor={papel} /><stop offset="1" stopColor={papelEscuro} />
      </linearGradient>
      <linearGradient id="gCapa" x1="0" y1="0" x2="1" y2="1">
        <stop offset="0" stopColor={tom(corDestaque, -0.5)} /><stop offset="1" stopColor={ouroFundo} />
      </linearGradient>
      <linearGradient id="gLuz" x1="0" y1="0" x2="1" y2="0">
        <stop offset="0" stopColor="#FFFFFF" stopOpacity="0" />
        <stop offset="0.5" stopColor="#FFFFFF" stopOpacity="0.55" />
        <stop offset="1" stopColor="#FFFFFF" stopOpacity="0" />
      </linearGradient>
      <radialGradient id="gSombra" cx="0.5" cy="0.5" r="0.5">
        <stop offset="0" stopColor="#000" stopOpacity="0.5" /><stop offset="1" stopColor="#000" stopOpacity="0" />
      </radialGradient>
      <filter id="fSombra" x="-30%" y="-30%" width="160%" height="170%">
        <feDropShadow dx="0" dy="5" stdDeviation="5" floodColor="#000" floodOpacity="0.45" />
      </filter>
      <mask id="mCorpo" style={{maskType: 'alpha'}}>
        <use href="#corpo" />
      </mask>
    </defs>
  );

  let corpo: React.ReactNode;
  if (item === 'balanca') {
    const tilt = Math.sin(t * 1.4) * 4;
    const pan = (px: number, dy: number) => (
      <g transform={`translate(${px} ${48 + dy}) rotate(${-tilt} 0 0)`}>
        <line x1="0" y1="0" x2="-24" y2="44" stroke={ouroEscuro} strokeWidth="2" />
        <line x1="0" y1="0" x2="24" y2="44" stroke={ouroEscuro} strokeWidth="2" />
        <line x1="0" y1="0" x2="0" y2="46" stroke={ouroClaro} strokeWidth="1.2" />
        <ellipse cx="0" cy="48" rx="29" ry="6" fill={ouroEscuro} />
        <path d="M-29 46 Q0 64 29 46 Q0 53 -29 46Z" fill="url(#gMetal)" />
        <ellipse cx="0" cy="46" rx="29" ry="5.5" fill="url(#gMetalH)" />
      </g>
    );
    corpo = (
      <g id="corpo">
        <path d="M58 178 L142 178 L134 166 L66 166Z" fill="url(#gMetal)" />
        <rect x="74" y="158" width="52" height="9" rx="2" fill={ouroEscuro} />
        <rect x="78" y="156" width="44" height="4" rx="1" fill={ouroClaro} />
        <rect x="93" y="42" width="14" height="118" rx="2" fill="url(#gMetalH)" />
        <circle cx="100" cy="40" r="7.5" fill="url(#gMetal)" />
        <g transform={`rotate(${tilt} 100 48)`}>
          <rect x="28" y="43.5" width="144" height="9" rx="4.5" fill="url(#gMetal)" />
          <rect x="34" y="45.5" width="132" height="2" rx="1" fill={ouroClaro} opacity="0.7" />
          {pan(35, 0)}
          {pan(165, 0)}
        </g>
        <circle cx="100" cy="48" r="4" fill={ouroClaro} />
      </g>
    );
  } else if (item === 'martelo') {
    const bate = entrada === 'queda' ? (1 - a) * -45 : 0;
    corpo = (
      <g id="corpo">
        <rect x="42" y="152" width="116" height="20" rx="5" fill="url(#gMadeira)" />
        <rect x="48" y="148" width="104" height="7" rx="3" fill={madeiraClara} />
        <rect x="62" y="141" width="76" height="9" rx="3" fill="url(#gMetal)" />
        <g transform={`rotate(${-28 + bate} 125 100)`}>
          <rect x="28" y="93" width="102" height="14" rx="7" fill="url(#gMadeira)" />
          <rect x="34" y="96" width="92" height="3" rx="1.5" fill={madeiraClara} opacity="0.8" />
          <rect x="108" y="72" width="44" height="56" rx="9" fill="url(#gMadeira)" />
          <rect x="112" y="74" width="12" height="52" rx="5" fill={madeiraClara} opacity="0.35" />
          <rect x="104" y="70" width="12" height="60" rx="4" fill="url(#gMetal)" />
          <rect x="144" y="70" width="12" height="60" rx="4" fill="url(#gMetal)" />
        </g>
      </g>
    );
  } else if (item === 'documento') {
    corpo = (
      <g id="corpo">
        <path d="M56 32 H126 L146 52 V176 Q146 180 142 180 H60 Q56 180 56 176Z" fill="url(#gPapel)" filter="url(#fSombra)" />
        <path d="M126 32 V52 H146Z" fill={papelEscuro} />
        <path d="M126 52 L146 52 L126 32Z" fill={tom(cor, -0.3)} opacity="0.6" />
        {[66, 80, 94, 108, 122].map((yy, i) => (
          <rect key={i} x="70" y={yy} width={i === 4 ? 42 : i === 0 ? 50 : 62} height="4.5" rx="2.2"
                fill={tinta} opacity={i === 0 ? 0.75 : 0.28} />
        ))}
        <rect x="70" y="52" width="26" height="6" rx="3" fill={d} opacity="0.9" />
        <path d="M114 160 L120 182 L126 172 L132 182 L138 160Z" fill={ouroEscuro} />
        <circle cx="126" cy="152" r="17" fill="url(#gMetal)" />
        <circle cx="126" cy="152" r="12" fill="none" stroke={ouroEscuro} strokeWidth="1.5" />
        <circle cx="126" cy="152" r="7" fill={ouroClaro} opacity="0.85" />
      </g>
    );
  } else if (item === 'codigo') {
    const rotulo = (texto || 'LEI').slice(0, 6).toUpperCase();
    corpo = (
      <g id="corpo">
        <rect x="56" y="46" width="92" height="130" rx="4" fill={ouroFundo} />
        <rect x="58" y="44" width="92" height="128" fill="url(#gPapel)" />
        {[0, 1, 2, 3, 4, 5].map((i) => (
          <rect key={i} x={146 + i * 0.6} y={46 + i} width="1" height={124 - i * 2} fill={papelEscuro} opacity="0.7" />
        ))}
        <rect x="46" y="38" width="96" height="130" rx="5" fill="url(#gCapa)" filter="url(#fSombra)" />
        <rect x="46" y="38" width="14" height="130" rx="5" fill="url(#gMetalH)" opacity="0.95" />
        <rect x="68" y="52" width="66" height="1.5" fill={d} opacity="0.8" />
        <text x="101" y="74" textAnchor="middle" fontFamily="Inter" fontWeight="700" fontSize="9"
              letterSpacing="2.2" fill={ouroClaro}>CÓDIGO</text>
        <text x="101" y={rotulo.length > 3 ? 112 : 118} textAnchor="middle" fontFamily={fam}
              fontSize={rotulo.length > 3 ? 20 : 30} fill="url(#gMetal)">{rotulo}</text>
        <text x="101" y="146" textAnchor="middle" fontFamily="Inter" fontWeight="700" fontSize="16" fill={d}>§</text>
        <rect x="68" y="154" width="66" height="1.5" fill={d} opacity="0.8" />
      </g>
    );
  } else {
    const rot = (texto || '15/03').slice(0, 8);
    const fs = Math.min(40, 150 / (rot.length * 0.62));
    corpo = (
      <g id="corpo">
        <rect x="51" y="62" width="110" height="110" rx="10" fill={ouroFundo} />
        <rect x="45" y="56" width="110" height="110" rx="10" fill="url(#gPapel)" filter="url(#fSombra)" />
        <path d="M45 66 Q45 56 55 56 H145 Q155 56 155 66 V88 H45Z" fill="url(#gMetal)" />
        <rect x="45" y="86" width="110" height="2" fill={ouroEscuro} />
        <rect x="66" y="44" width="9" height="26" rx="4.5" fill={tom(corDestaque, -0.8)} />
        <rect x="68" y="46" width="3" height="20" rx="1.5" fill={ouroClaro} opacity="0.6" />
        <rect x="125" y="44" width="9" height="26" rx="4.5" fill={tom(corDestaque, -0.8)} />
        <rect x="127" y="46" width="3" height="20" rx="1.5" fill={ouroClaro} opacity="0.6" />
        <text x="100" y={126 + fs * 0.36} textAnchor="middle" fontFamily={fam} fontSize={fs} fill={tinta}>{rot}</text>
        <rect x="62" y="152" width="76" height="2" rx="1" fill={d} opacity="0.7" />
      </g>
    );
  }

  return (
    <AbsoluteFill style={{backgroundColor: 'transparent', perspective: k * 1200}}>
      <div style={{position: 'absolute', left: `${x * 100}%`, top: `${y * 100}%`, width: tam, height: tam,
                   translate: '-50% -50%', opacity: opac,
                   transform: `translateY(${queda + flutua - sai * tam * 0.15}px) scale(${esc * (1 - sai * 0.25)}) rotateY(${giroY}deg) rotateX(${giroX}deg)`,
                   transformStyle: 'preserve-3d'}}>
        <svg viewBox="0 0 200 200" width={tam} height={tam} style={{overflow: 'visible'}}>
          {defs}
          {/* sombra projetada no chão: encolhe quando o objeto sobe */}
          <ellipse cx="100" cy="188" rx={62 - flutua * 0.6} ry={9 - flutua * 0.2} fill="url(#gSombra)"
                   opacity={0.9 * a} />
          {corpo}
          {/* varredura de luz, só sobre o corpo */}
          <g mask="url(#mCorpo)">
            <rect x={-120 + varre * 340} y="-20" width="70" height="240" fill="url(#gLuz)"
                  transform={`skewX(-20)`} opacity={varre < 1 ? 1 : 0} />
          </g>
        </svg>
      </div>
    </AbsoluteFill>
  );
};
