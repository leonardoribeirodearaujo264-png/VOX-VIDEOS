/** Tela dividida -- GEMEO de motor/divisao.py (casos em casos/divisao.json).
 *
 *  A pessoa vai para a faixa de baixo (quadro cortado, escala 1, rosto
 *  centrado), o elemento para a faixa de cima, a legenda para a divisa.
 *  Tudo em fracao da tela. Ver o docstring do Python. */

export const ALTURA_MIN = 0.35;
export const ALTURA_MAX = 0.50;
export const TRANSICAO = 0.3;
export const FOLGA_ELEMENTO = 0.05;
export const FOLGA_LEGENDA = 0.075;
export const FOLGA_TESTA = 0.05;
export const ROSTO_SUPOSTO_CY = 0.40;
export const COR_PADRAO = "0B0B0F";

const r4 = (v) => Math.round((Number(v) + 1e-12) * 10000) / 10000;

export function alturaPara(hElemento) {
  return r4(Math.min(ALTURA_MAX, Math.max(ALTURA_MIN, Number(hElemento) + 2 * FOLGA_ELEMENTO)));
}

/** A divisao ativa no instante t (tempo da fonte), ou null. */
export function em(divisoes, t) {
  for (const d of divisoes || []) {
    if (Number(d.t0 || 0) <= t && t < Number(d.t1 || 0)) return d;
  }
  return null;
}

export function enquadramento(altura, rosto = null) {
  const a = Math.max(0, Math.min(1, Number(altura)));
  const hb = r4(1 - a);
  if (hb <= 0) return { altura: 1, hb: 0, oy: 0 };
  const cy = rosto ? Number(rosto[1]) + Number(rosto[3]) / 2 : ROSTO_SUPOSTO_CY;
  let oy = cy - hb / 2;
  oy = Math.max(0, Math.min(1 - hb, oy));
  return { altura: r4(a), hb, oy: r4(oy) };
}

export function rostoNaTela(rosto, altura, enq = null) {
  if (!rosto) return null;
  const e = enq || enquadramento(altura, rosto);
  if (e.hb <= 0) return null;
  const [x, y, w, h] = rosto.map(Number);
  const y2 = e.altura + (y - e.oy);
  const topo = Math.max(e.altura, y2);
  const base = Math.min(1, y2 + h);
  if (base <= topo) return null;
  return [r4(x), r4(topo), r4(w), r4(base - topo)];
}

export function caixaElemento(altura) {
  const a = Number(altura);
  return [0.04, FOLGA_ELEMENTO, 0.92, r4(Math.max(0.05, a - 2 * FOLGA_ELEMENTO))];
}

export function centroElemento(altura) {
  return [0.5, r4(Number(altura) / 2)];
}

export function yPctLegenda(altura, rosto = null, enq = null) {
  const a = Number(altura);
  if (a >= 1) return r4(78);
  let pe = a + FOLGA_LEGENDA;
  const r = rostoNaTela(rosto, a, enq);
  if (r) pe = Math.min(pe, r[1] - FOLGA_TESTA);
  pe = Math.max(a + 0.02, pe);
  return r4(pe * 100);
}

/** Estilo CSS do <video> da pessoa durante a divisao: corta a janela
 *  [oy, oy+hb] do quadro e a desenha a partir de y = altura. `base` e a
 *  altura do palco em px (so para a transicao, que e por opacidade do fundo). */
export function estiloPessoa(enq) {
  if (!enq || enq.hb <= 0) return { opacity: 0 };
  const topo = enq.oy * 100, fundo = Math.max(0, (1 - enq.oy - enq.hb)) * 100;
  return {
    clipPath: `inset(${topo.toFixed(3)}% 0 ${fundo.toFixed(3)}% 0)`,
    transform: `translateY(${((enq.altura - enq.oy) * 100).toFixed(3)}%)`,
  };
}
