/** Legendas premium no PREVIEW.
 *
 *  A fonte da verdade é o componente Remotion `LegendaPremium.tsx` (projeto
 *  vox-legendas-premium), que também desenha a exportação. Este arquivo é a
 *  cópia fiel do que ele usa: a tabela ESTILOS (1:1 com estilos.ts) e as
 *  funções `interpolate`/`Easing` do Remotion portadas linha a linha
 *  (remotion/dist/cjs/bezier.js, easing.js, interpolate.js), para o preview
 *  calcular os mesmos números quadro a quadro.
 */

// ------------------------------------------------------------ estilos ----
// Medidas em px numa base de 720 px de largura (escala = largura / 720).
const sansPequena = {
  fontFamily: '"Inter Tight", sans-serif',
  color: "#FFFFFF",
  lineHeight: 1,
  whiteSpace: "nowrap",
  textShadow: "0 1px 3px rgba(0,0,0,0.45)",
};

export const ESTILOS = {
  // "O editor de / conteúdo / conteúdo sabe fazer os cortes,"
  "brilho-laranja": {
    topo: { ...sansPequena, fontSize: 17, fontWeight: 500, letterSpacing: -0.6 },
    base: { ...sansPequena, fontSize: 15, fontWeight: 500, letterSpacing: -0.5 },
    destaque: {
      fontFamily: '"Playfair Display", serif',
      fontWeight: 800,
      fontStyle: "italic",
      fontSize: 68,
      letterSpacing: -1.5,
      lineHeight: 1,
    },
    gradiente:
      "linear-gradient(180deg, #FFE7A3 0%, #FFC04D 34%, #FF9420 62%, #EE6A0C 100%)",
    corBrilho: "#FF8C1A",
    raioBrilho: 11,
    forcaBrilho: 0.95,
    sombraDestaque: "0 2px 3px rgba(80,30,0,0.35)",
    alinharTopo: "flex-start",
    recuoTopo: 26,
    alinharBase: "flex-end",
    recuoBase: 6,
    colarTopo: -13,
    colarBase: -12,
    escadaBase: [0, 0, 0, 10, 10],
    tremorTopo: false,
  },

  // "I THINK THE / BIGGEST / CHALLENGE"
  "impacto-roxo": {
    topo: {
      ...sansPequena,
      fontSize: 16,
      fontWeight: 500,
      letterSpacing: -0.8,
      textTransform: "uppercase",
    },
    base: {
      ...sansPequena,
      fontSize: 17,
      fontWeight: 500,
      fontStyle: "italic",
      letterSpacing: -0.6,
      textTransform: "uppercase",
    },
    destaque: {
      fontFamily: '"Inter Tight", sans-serif',
      fontWeight: 700,
      fontStyle: "italic",
      fontSize: 56,
      letterSpacing: -2.2,
      lineHeight: 0.95,
      textTransform: "uppercase",
    },
    gradiente:
      "linear-gradient(180deg, #FAF6FF 0%, #D9CCFF 32%, #A98DFA 66%, #8460EE 100%)",
    corBrilho: "#8C62FF",
    raioBrilho: 11,
    forcaBrilho: 0.85,
    sombraDestaque: "0 2px 2px rgba(40,10,90,0.35)",
    alinharTopo: "flex-start",
    recuoTopo: 2,
    alinharBase: "flex-end",
    recuoBase: 30,
    colarTopo: -4,
    colarBase: -9,
    escadaBase: [0],
    tremorTopo: false,
  },

  // "a gente não contrata / editores / de   vídeo   mas"
  "editorial-espalhado": {
    topo: { ...sansPequena, fontSize: 18, fontWeight: 400, letterSpacing: -0.5 },
    base: {
      ...sansPequena,
      fontSize: 17,
      fontWeight: 400,
      fontStyle: "italic",
      letterSpacing: -0.4,
    },
    destaque: {
      fontFamily: '"Playfair Display", serif',
      fontWeight: 800,
      fontStyle: "italic",
      fontSize: 60,
      letterSpacing: -1.5,
      lineHeight: 1,
    },
    gradiente:
      "linear-gradient(180deg, #FFD278 0%, #FFAE3A 38%, #F28A1A 66%, #D7620A 100%)",
    corBrilho: "#F5901E",
    raioBrilho: 8,
    forcaBrilho: 0.55,
    sombraDestaque: "0 3px 5px rgba(60,25,0,0.4)",
    alinharTopo: "flex-start",
    recuoTopo: 6,
    alinharBase: "espalhado",
    recuoBase: 4,
    colarTopo: -10,
    colarBase: -6,
    escadaBase: [0, 8, 10],
    tremorTopo: true,
  },
};

export const LARGURA_BASE = 720;
export const SAIDA_FRAMES = 7;
export const FPS_PADRAO = 30;

// ---------------------------------------------- bezier (Remotion) ----
// Porte de remotion/dist/cjs/bezier.js (que vem do react-native).
const NEWTON_ITERATIONS = 4;
const NEWTON_MIN_SLOPE = 0.001;
const SUBDIVISION_PRECISION = 0.0000001;
const SUBDIVISION_MAX_ITERATIONS = 10;
const kSplineTableSize = 11;
const kSampleStepSize = 1.0 / (kSplineTableSize - 1.0);
const float32ArraySupported = typeof Float32Array === "function";

const coefA = (aA1, aA2) => 1.0 - 3.0 * aA2 + 3.0 * aA1;
const coefB = (aA1, aA2) => 3.0 * aA2 - 6.0 * aA1;
const coefC = (aA1) => 3.0 * aA1;
const calcBezier = (aT, aA1, aA2) =>
  ((coefA(aA1, aA2) * aT + coefB(aA1, aA2)) * aT + coefC(aA1)) * aT;
const getSlope = (aT, aA1, aA2) =>
  3.0 * coefA(aA1, aA2) * aT * aT + 2.0 * coefB(aA1, aA2) * aT + coefC(aA1);

function binarySubdivide(aX, _aA, _aB, mX1, mX2) {
  let currentX;
  let currentT;
  let i = 0;
  let aA = _aA;
  let aB = _aB;
  do {
    currentT = aA + (aB - aA) / 2.0;
    currentX = calcBezier(currentT, mX1, mX2) - aX;
    if (currentX > 0.0) aB = currentT;
    else aA = currentT;
  } while (Math.abs(currentX) > SUBDIVISION_PRECISION && ++i < SUBDIVISION_MAX_ITERATIONS);
  return currentT;
}

function newtonRaphsonIterate(aX, _aGuessT, mX1, mX2) {
  let aGuessT = _aGuessT;
  for (let i = 0; i < NEWTON_ITERATIONS; ++i) {
    const currentSlope = getSlope(aGuessT, mX1, mX2);
    if (currentSlope === 0.0) return aGuessT;
    const currentX = calcBezier(aGuessT, mX1, mX2) - aX;
    aGuessT -= currentX / currentSlope;
  }
  return aGuessT;
}

export function bezier(mX1, mY1, mX2, mY2) {
  if (!(mX1 >= 0 && mX1 <= 1 && mX2 >= 0 && mX2 <= 1)) {
    throw new Error("bezier x values must be in [0, 1] range");
  }
  // a tabela é Float32Array como no Remotion: muda o chute inicial do
  // Newton e, portanto, os últimos dígitos do resultado
  const sampleValues = float32ArraySupported
    ? new Float32Array(kSplineTableSize)
    : new Array(kSplineTableSize);
  if (mX1 !== mY1 || mX2 !== mY2) {
    for (let i = 0; i < kSplineTableSize; ++i) {
      sampleValues[i] = calcBezier(i * kSampleStepSize, mX1, mX2);
    }
  }
  function getTForX(aX) {
    let intervalStart = 0.0;
    let currentSample = 1;
    const lastSample = kSplineTableSize - 1;
    for (; currentSample !== lastSample && sampleValues[currentSample] <= aX; ++currentSample) {
      intervalStart += kSampleStepSize;
    }
    --currentSample;
    const dist = (aX - sampleValues[currentSample])
      / (sampleValues[currentSample + 1] - sampleValues[currentSample]);
    const guessForT = intervalStart + dist * kSampleStepSize;
    const initialSlope = getSlope(guessForT, mX1, mX2);
    if (initialSlope >= NEWTON_MIN_SLOPE) return newtonRaphsonIterate(aX, guessForT, mX1, mX2);
    if (initialSlope === 0.0) return guessForT;
    return binarySubdivide(aX, intervalStart, intervalStart + kSampleStepSize, mX1, mX2);
  }
  return function (x) {
    const clampedX = Math.min(1, Math.max(0, x));
    if (mX1 === mY1 && mX2 === mY2) return clampedX; // linear
    if (clampedX === 0) return 0;
    if (clampedX === 1) return 1;
    return calcBezier(getTForX(clampedX), mY1, mY2);
  };
}

// ---------------------------------------------- Easing (Remotion) ----
export const Easing = {
  linear: (t) => t,
  quad: (t) => t * t,
  bezier: (x1, y1, x2, y2) => bezier(x1, y1, x2, y2),
  in: (easing) => easing,
  out: (easing) => (t) => 1 - easing(1 - t),
};

// ----------------------------------------- interpolate (Remotion) ----
// Só o caminho numérico de dois pontos que o componente usa (clamp/extend,
// easing opcional) -- o mesmo `interpolateFunction` do Remotion.
export function interpolate(input, inputRange, outputRange, options = {}) {
  const extrapolateLeft = options.extrapolateLeft ?? "extend";
  const extrapolateRight = options.extrapolateRight ?? "extend";
  const easing = options.easing ?? ((n) => n);
  let result = input;
  const [inputMin, inputMax] = inputRange;
  const [outputMin, outputMax] = outputRange;
  if (result < inputMin) {
    if (extrapolateLeft === "identity") return result;
    if (extrapolateLeft === "clamp") result = inputMin;
  }
  if (result > inputMax) {
    if (extrapolateRight === "identity") return result;
    if (extrapolateRight === "clamp") result = inputMax;
  }
  if (outputMin === outputMax) return outputMin;
  result = (result - inputMin) / (inputMax - inputMin);
  result = easing(result);
  return result * (outputMax - outputMin) + outputMin;
}

const CLAMP = { extrapolateLeft: "clamp", extrapolateRight: "clamp" };
export const easeOut = Easing.bezier(0.16, 1, 0.3, 1);
export const saidaEasing = Easing.in(Easing.quad);

/** Entrada de palavra/destaque: 0→1 em `duracao` quadros com o easeOut. */
export const progresso = (frame, inicio, duracao) =>
  interpolate(frame, [inicio, inicio + duracao], [0, 1], { ...CLAMP, easing: easeOut });

/** Halo do destaque: acende de inicio+3 a inicio+22, linear. */
export const brilhoDestaque = (frame, inicio, forcaBrilho) =>
  interpolate(frame, [inicio + 3, inicio + 22], [0, forcaBrilho], CLAMP);

/** Saída do bloco nos últimos SAIDA_FRAMES quadros. */
export const saidaBloco = (frame, fim) =>
  interpolate(frame, [fim - SAIDA_FRAMES, fim], [0, 1], { ...CLAMP, easing: saidaEasing });

/** Mesmo arredondamento do componente Remotion. */
export const msParaFrame = (ms, fps = FPS_PADRAO) => Math.round((ms / 1000) * fps);

/** Quadro mostrado no tempo `t` (s) do preview. */
export const frameEm = (t, fps = FPS_PADRAO) => Math.floor(t * fps + 1e-6);

/** Quadros de entrada e de fim do bloco (fim exclusivo). */
export function janelaBloco(bloco, fps = FPS_PADRAO) {
  const todas = [...(bloco.topo || []), bloco.destaque, ...(bloco.base || [])].filter(Boolean);
  const primeiroMs = Math.min(...todas.map((p) => p.ms));
  return { entrada: msParaFrame(primeiroMs, fps), fim: msParaFrame(bloco.fimMs, fps) };
}

/** Bloco estático para o card da galeria: tudo entra em 0 ms e o tempo de
 *  amostra (TEMPO_AMOSTRA) fica depois de todas as animações de entrada. */
export const TEMPO_AMOSTRA = 2;
export function blocoAmostra(estilo, palavras) {
  const txt = (palavras || []).map((w) => String(w?.text ?? w?.texto ?? "").trim()).filter(Boolean);
  const [t0, t1, d, b0, b1, b2] = txt.length >= 6 ? txt
    : ["assim", "fica", "legenda", "no", "seu", "vídeo"];
  const p = (texto) => ({ texto, ms: 0 });
  return {
    estilo,
    topo: [p(t0), p(t1)],
    destaque: p(d),
    base: [p(b0), p(b1), p(b2)],
    fimMs: 10000,
  };
}
