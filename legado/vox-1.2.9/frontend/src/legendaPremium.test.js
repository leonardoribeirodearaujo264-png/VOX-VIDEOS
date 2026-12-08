import { describe, expect, it } from "vitest";
import {
  ESTILOS, Easing, bezier, brilhoDestaque, frameEm, interpolate, janelaBloco,
  msParaFrame, progresso, saidaBloco,
} from "./legendaPremium.js";

// Copia literal de vox-legendas-premium/src/legendas/estilos.ts (sem os tipos).
// Se o componente Remotion mudar, este bloco e ESTILOS mudam juntos.
const sansPequena = {
  fontFamily: '"Inter Tight", sans-serif',
  color: '#FFFFFF',
  lineHeight: 1,
  whiteSpace: 'nowrap',
  textShadow: '0 1px 3px rgba(0,0,0,0.45)',
};

const ESTILOS_TS = {
  // "O editor de / conteúdo / conteúdo sabe fazer os cortes,"
  'brilho-laranja': {
    topo: {...sansPequena, fontSize: 17, fontWeight: 500, letterSpacing: -0.6},
    base: {...sansPequena, fontSize: 15, fontWeight: 500, letterSpacing: -0.5},
    destaque: {
      fontFamily: '"Playfair Display", serif',
      fontWeight: 800,
      fontStyle: 'italic',
      fontSize: 68,
      letterSpacing: -1.5,
      lineHeight: 1,
    },
    gradiente:
      'linear-gradient(180deg, #FFE7A3 0%, #FFC04D 34%, #FF9420 62%, #EE6A0C 100%)',
    corBrilho: '#FF8C1A',
    raioBrilho: 11,
    forcaBrilho: 0.95,
    sombraDestaque: '0 2px 3px rgba(80,30,0,0.35)',
    alinharTopo: 'flex-start',
    recuoTopo: 26,
    alinharBase: 'flex-end',
    recuoBase: 6,
    colarTopo: -13,
    colarBase: -12,
    escadaBase: [0, 0, 0, 10, 10],
    tremorTopo: false,
  },

  // "I THINK THE / BIGGEST / CHALLENGE"
  'impacto-roxo': {
    topo: {
      ...sansPequena,
      fontSize: 16,
      fontWeight: 500,
      letterSpacing: -0.8,
      textTransform: 'uppercase',
    },
    base: {
      ...sansPequena,
      fontSize: 17,
      fontWeight: 500,
      fontStyle: 'italic',
      letterSpacing: -0.6,
      textTransform: 'uppercase',
    },
    destaque: {
      fontFamily: '"Inter Tight", sans-serif',
      fontWeight: 700,
      fontStyle: 'italic',
      fontSize: 56,
      letterSpacing: -2.2,
      lineHeight: 0.95,
      textTransform: 'uppercase',
    },
    gradiente:
      'linear-gradient(180deg, #FAF6FF 0%, #D9CCFF 32%, #A98DFA 66%, #8460EE 100%)',
    corBrilho: '#8C62FF',
    raioBrilho: 11,
    forcaBrilho: 0.85,
    sombraDestaque: '0 2px 2px rgba(40,10,90,0.35)',
    alinharTopo: 'flex-start',
    recuoTopo: 2,
    alinharBase: 'flex-end',
    recuoBase: 30,
    colarTopo: -4,
    colarBase: -9,
    escadaBase: [0],
    tremorTopo: false,
  },

  // "a gente não contrata / editores / de   vídeo   mas"
  'editorial-espalhado': {
    topo: {...sansPequena, fontSize: 18, fontWeight: 400, letterSpacing: -0.5},
    base: {
      ...sansPequena,
      fontSize: 17,
      fontWeight: 400,
      fontStyle: 'italic',
      letterSpacing: -0.4,
    },
    destaque: {
      fontFamily: '"Playfair Display", serif',
      fontWeight: 800,
      fontStyle: 'italic',
      fontSize: 60,
      letterSpacing: -1.5,
      lineHeight: 1,
    },
    gradiente:
      'linear-gradient(180deg, #FFD278 0%, #FFAE3A 38%, #F28A1A 66%, #D7620A 100%)',
    corBrilho: '#F5901E',
    raioBrilho: 8,
    forcaBrilho: 0.55,
    sombraDestaque: '0 3px 5px rgba(60,25,0,0.4)',
    alinharTopo: 'flex-start',
    recuoTopo: 6,
    alinharBase: 'espalhado',
    recuoBase: 4,
    colarTopo: -10,
    colarBase: -6,
    escadaBase: [0, 8, 10],
    tremorTopo: true,
  },
};

// Valores de referencia medidos no proprio Remotion
// (D:/VOX-VIDEOS/_remotion/node_modules/remotion, Easing/interpolate).
const XS = [0, 0.05, 0.1, 0.125, 0.25, 0.333, 0.5, 0.75, 0.9, 1];
const BEZIER_REMOTION = [0, 0.28105581777497757, 0.4943906170638785, 0.5771801493335567,
  0.8256223011579443, 0.9026412086481231, 0.9717791052635714, 0.9976770670744136,
  0.9998783478324412, 1];
const PROGRESSO_8_REMOTION = [0, 0.5771801493335567, 0.8256223011579443, 0.9278122823033964,
  0.9717791052635714, 0.9904921267855926, 0.9976770670744136, 0.9997548019320736, 1];

describe("ESTILOS", () => {
  it("e identico ao estilos.ts do componente Remotion", () => {
    expect(ESTILOS).toEqual(ESTILOS_TS);
  });
});

describe("porte de Easing/interpolate do Remotion", () => {
  it("bezier(0.16,1,0.3,1) bate com o Remotion em varios x", () => {
    const e = Easing.bezier(0.16, 1, 0.3, 1);
    XS.forEach((x, i) => expect(e(x)).toBe(BEZIER_REMOTION[i]));
    expect(e(-1)).toBe(0);
    expect(e(2)).toBe(1);
  });

  it("bezier linear devolve x e rejeita x fora de [0,1]", () => {
    expect(bezier(0.3, 0.3, 0.7, 0.7)(0.42)).toBe(0.42);
    expect(() => bezier(1.2, 0, 0.5, 1)).toThrow();
  });

  it("progresso de 8 quadros = interpolate com clamp + easeOut do Remotion", () => {
    for (let f = 0; f <= 8; f++) expect(progresso(f, 0, 8)).toBe(PROGRESSO_8_REMOTION[f]);
    expect(progresso(-5, 0, 8)).toBe(0);
    expect(progresso(50, 0, 8)).toBe(1);
  });

  it("saida usa Easing.in(Easing.quad) com clamp", () => {
    expect([-3, 0, 3.5, 7, 10].map((f) => interpolate(f, [0, 7], [0, 1], {
      extrapolateLeft: "clamp", extrapolateRight: "clamp", easing: Easing.in(Easing.quad),
    }))).toEqual([0, 0, 0.25, 1, 1]);
    expect(saidaBloco(93, 100)).toBe(0);
    expect(saidaBloco(96.5, 100)).toBe(0.25);
    expect(saidaBloco(100, 100)).toBe(1);
  });

  it("interpolate sem clamp extrapola (padrao extend do Remotion)", () => {
    expect(interpolate(20, [0, 10], [0, 1])).toBe(2);
    expect(interpolate(5, [0, 10], [3, 3])).toBe(3);
  });

  it("halo do destaque: linear de inicio+3 a inicio+22", () => {
    expect([100, 103, 110, 125, 130].map((f) => brilhoDestaque(f, 100, 0.95)))
      .toEqual([0, 0, 0.35, 0.95, 0.95]);
  });
});

describe("tempo -> quadro", () => {
  it("msParaFrame arredonda como o componente; frameEm usa floor", () => {
    expect(msParaFrame(1016)).toBe(30);
    expect(msParaFrame(1017)).toBe(31);
    expect(msParaFrame(1000, 60)).toBe(60);
    expect(frameEm(1)).toBe(30);
    expect(4.1 * 30).toBeLessThan(123);  // erro de ponto flutuante...
    expect(frameEm(4.1)).toBe(123);      // ...que o 1e-6 absorve
    expect(frameEm(1.0333)).toBe(30);
    expect(frameEm(1.034)).toBe(31);
  });

  it("janela do bloco comeca na primeira palavra e termina em fimMs", () => {
    const b = { estilo: "impacto-roxo", topo: [{ texto: "a", ms: 1500 }],
      destaque: { texto: "b", ms: 1200 }, base: [{ texto: "c", ms: 1800 }], fimMs: 3000 };
    expect(janelaBloco(b)).toEqual({ entrada: 36, fim: 90 });
  });
});
