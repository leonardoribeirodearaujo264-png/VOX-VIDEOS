/** Tela dividida -- GEMEO de motor/divisao.py (casos em casos/divisao.json).
 *
 *  A pessoa vai para a faixa de baixo (quadro cortado, escala 1, rosto
 *  centrado), o elemento para a de cima, a legenda para a divisa. Quando a
 *  pessoa PEDE, a divisao guarda `pessoa: "cima"`: a pessoa fica em cima e o
 *  elemento embaixo, dentro da area segura. Sem o campo, e "baixo".
 *  Tudo em fracao da tela. Ver o docstring do Python. */

export const ALTURA_MIN = 0.35;
export const ALTURA_MAX = 0.50;
export const TRANSICAO = 0.3;
export const FOLGA_ELEMENTO = 0.05;
export const FOLGA_LEGENDA = 0.075;
export const FOLGA_TESTA = 0.05;
export const ROSTO_SUPOSTO_CY = 0.40;
export const COR_PADRAO = "0B0B0F";

// --- pessoa em cima (so quando pedida) ---
export const SEGURA_BAIXO = 0.20;
export const RESERVA_LEGENDA_CIMA = 0.14;
export const FOLGA_CABELO = 0.15;
export const TOPO_CABELO_MIN = 0.01;
export const FOLGA_LEGENDA_CIMA = 0.02;
export const BLOCO_LEGENDA = 0.06;
export const LEGENDA_SOB_O_CARD = 0.88;
export const ROSTO_SUPOSTO_H = 0.25;

const r4 = (v) => Math.round((Number(v) + 1e-12) * 10000) / 10000;

/** So a string exata "cima" vira pessoa em cima. */
export const ehCima = (pessoa) => pessoa === "cima";

export function alturaPara(hElemento, pessoa = null) {
  if (ehCima(pessoa)) {
    return r4(Math.min(ALTURA_MAX, Math.max(ALTURA_MIN, Number(hElemento) + FOLGA_ELEMENTO + SEGURA_BAIXO)));
  }
  return r4(Math.min(ALTURA_MAX, Math.max(ALTURA_MIN, Number(hElemento) + 2 * FOLGA_ELEMENTO)));
}

/** A divisao ativa no instante t (tempo da fonte), ou null. */
export function em(divisoes, t) {
  for (const d of divisoes || []) {
    if (Number(d.t0 || 0) <= t && t < Number(d.t1 || 0)) return d;
  }
  return null;
}

function rostoOuSuposto(rosto) {
  if (rosto) return rosto.map(Number);
  return [0.30, ROSTO_SUPOSTO_CY - ROSTO_SUPOSTO_H / 2, 0.40, ROSTO_SUPOSTO_H];
}

export function enquadramento(altura, rosto = null, pessoa = null) {
  const a = Math.max(0, Math.min(1, Number(altura)));
  const hb = r4(1 - a);
  const cima = ehCima(pessoa);
  if (hb <= 0) return { altura: 1, hb: 0, oy: 0, ...(cima ? { pessoa: "cima" } : {}) };
  if (!cima) {
    const cy = rosto ? Number(rosto[1]) + Number(rosto[3]) / 2 : ROSTO_SUPOSTO_CY;
    let oy = cy - hb / 2;
    oy = Math.max(0, Math.min(1 - hb, oy));
    return { altura: r4(a), hb, oy: r4(oy) };
  }
  const [, fy, , fh] = rostoOuSuposto(rosto);
  const cy = fy + fh / 2, base = fy + fh;
  const oyMin = base - (hb - RESERVA_LEGENDA_CIMA);
  const oyMax = fy - FOLGA_CABELO * fh - TOPO_CABELO_MIN;
  let oy;
  if (oyMin <= oyMax) oy = Math.max(oyMin, Math.min(oyMax, cy - (hb - RESERVA_LEGENDA_CIMA) / 2));
  else oy = cy - hb / 2;
  oy = Math.max(0, Math.min(1 - hb, oy));
  return { altura: r4(a), hb, oy: r4(oy), pessoa: "cima" };
}

export function rostoNaTela(rosto, altura, enq = null, pessoa = null) {
  if (!rosto) return null;
  const e = enq || enquadramento(altura, rosto, pessoa);
  if (e.hb <= 0) return null;
  const [x, y, w, h] = rosto.map(Number);
  let topo, base;
  if (ehCima(e.pessoa || pessoa)) {
    const y2 = y - e.oy;                       // a janela comeca em y = 0
    topo = Math.max(0, y2);
    base = Math.min(e.hb, y2 + h);
  } else {
    const y2 = e.altura + (y - e.oy);
    topo = Math.max(e.altura, y2);
    base = Math.min(1, y2 + h);
  }
  if (base <= topo) return null;
  return [r4(x), r4(topo), r4(w), r4(base - topo)];
}

export function caixaElemento(altura, pessoa = null) {
  const a = Number(altura);
  if (ehCima(pessoa)) {
    const topo = (1 - a) + FOLGA_ELEMENTO;
    return [0.04, r4(topo), 0.92, r4(Math.max(0.05, (1 - SEGURA_BAIXO) - topo))];
  }
  return [0.04, FOLGA_ELEMENTO, 0.92, r4(Math.max(0.05, a - 2 * FOLGA_ELEMENTO))];
}

export function centroElemento(altura, pessoa = null) {
  if (ehCima(pessoa)) {
    const [, y, , h] = caixaElemento(altura, pessoa);
    return [0.5, r4(y + h / 2)];
  }
  return [0.5, r4(Number(altura) / 2)];
}

export function yPctLegenda(altura, rosto = null, enq = null, pessoa = null) {
  const a = Number(altura);
  if (a >= 1) return r4(78);
  if (ehCima((enq && enq.pessoa) || pessoa)) {
    const hb = 1 - a;
    let pe = hb - FOLGA_LEGENDA_CIMA;
    const r = rostoNaTela(rosto, a, enq, "cima");
    if (r && r[1] + r[3] > pe - BLOCO_LEGENDA - 0.01) pe = LEGENDA_SOB_O_CARD;
    return r4(pe * 100);
  }
  let pe = a + FOLGA_LEGENDA;
  const r = rostoNaTela(rosto, a, enq);
  if (r) pe = Math.min(pe, r[1] - FOLGA_TESTA);
  pe = Math.max(a + 0.02, pe);
  return r4(pe * 100);
}

/** Estilo CSS do <video> da pessoa durante a divisao: corta a janela
 *  [oy, oy+hb] do quadro e a desenha a partir de y = altura (pessoa embaixo)
 *  ou de y = 0 (pessoa em cima). */
export function estiloPessoa(enq) {
  if (!enq || enq.hb <= 0) return { opacity: 0 };
  const topo = enq.oy * 100, fundo = Math.max(0, (1 - enq.oy - enq.hb)) * 100;
  const inicio = ehCima(enq.pessoa) ? 0 : enq.altura;
  return {
    clipPath: `inset(${topo.toFixed(3)}% 0 ${fundo.toFixed(3)}% 0)`,
    transform: `translateY(${((inicio - enq.oy) * 100).toFixed(3)}%)`,
  };
}
