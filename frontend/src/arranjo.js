// Layout inteligente — gêmeo de motor/arranjo.py. Mesmos nomes, mesmas
// constantes, mesmos casos (casos/arranjo.json). Se mudar um lado, mude o
// outro e rode os dois testes.

export const SEGURA_TOPO = { "9:16": 0.10, "16:9": 0.06, "1:1": 0.06 };
export const SEGURA_BASE = { "9:16": 0.20, "16:9": 0.10, "1:1": 0.10 };
export const MARGEM_LATERAL = 0.04;
export const FOLGA = 0.015;
export const ESCALA_MINIMA = 0.80;      // abaixo disto e tela dividida
export const PASSOS_ESCALA = [1.0, 0.9, ESCALA_MINIMA];
export const PEQUENO_W = 0.36, PEQUENO_H = 0.22;
export const ROSTO_SUPOSTO = [0.30, 0.28, 0.40, 0.30];

import { alturaPara, centroElemento } from "./divisao.js";

const r4 = (v) => Math.round(v * 10000) / 10000;

export function formatoDe(larg, alt) {
  const r = larg / Math.max(1, alt);
  if (r < 0.8) return "9:16";
  if (r > 1.25) return "16:9";
  return "1:1";
}

export function cruza(a, b, folga = 0) {
  return !(a[0] + a[2] + folga <= b[0] || b[0] + b[2] + folga <= a[0]
    || a[1] + a[3] + folga <= b[1] || b[1] + b[3] + folga <= a[1]);
}

export function areaCruzada(a, b) {
  const x0 = Math.max(a[0], b[0]), y0 = Math.max(a[1], b[1]);
  const x1 = Math.min(a[0] + a[2], b[0] + b[2]), y1 = Math.min(a[1] + a[3], b[1] + b[3]);
  return Math.max(0, x1 - x0) * Math.max(0, y1 - y0);
}

export function livre(caixa, ocupadas, limites) {
  const [x0, y0, x1, y1] = limites;
  if (caixa[0] < x0 - 1e-6 || caixa[1] < y0 - 1e-6) return false;
  if (caixa[0] + caixa[2] > x1 + 1e-6 || caixa[1] + caixa[3] > y1 + 1e-6) return false;
  return !ocupadas.some((o) => cruza(caixa, o, FOLGA));
}

function candidatos(rosto, w, h, limites, legenda) {
  // acima da cabeca; ao lado so para elementos pequenos (ver o Python)
  const [x0, , x1] = limites;
  const [rx, ry, rw, rh] = rosto;
  const cxRosto = rx + rw / 2;
  const fora = [];
  const yAcima = ry - FOLGA - h / 2;
  for (const cx of [cxRosto, 0.5, cxRosto - 0.1, cxRosto + 0.1]) fora.push(["acima", cx, yAcima]);
  if (w <= PEQUENO_W && h <= PEQUENO_H) {
    for (const cy of [ry + rh * 0.35, ry + rh * 0.6, ry + rh * 0.1]) {
      const esq = rx - FOLGA - w / 2, dir = rx + rw + FOLGA + w / 2;
      if ((rx - x0) >= (x1 - rx - rw)) fora.push(["lado", esq, cy], ["lado", dir, cy]);
      else fora.push(["lado", dir, cy], ["lado", esq, cy]);
    }
  }
  void legenda;
  return fora;
}

/** Tela dividida (motor/divisao.py): a saida quando nada cabe na frente. */
export function telaDividida(querW, querH, rostoReal, cobrir = false, pessoa = null) {
  const cima = pessoa === "cima" && !cobrir;
  const altura = cobrir ? 1 : alturaPara(querH, cima ? "cima" : null);
  const [cx, cy] = cobrir ? [0.5, 0.5] : centroElemento(altura, cima ? "cima" : null);
  return { x: cx, y: cy, escala: 1, modo: cobrir ? "cobrir" : "tela_dividida",
    regiao: cobrir ? "tela_cheia" : (cima ? "faixa_de_baixo" : "faixa_de_cima"), altura, rosto_suposto: !rostoReal,
    ...(cima ? { pessoa: "cima" } : {}) };
}

/** Decide centro (x, y), escala e modo. Ver o docstring do Python. */
export function encaixar(querW, querH, { tela, rosto = null, legenda = null, ocupadas = [],
  preferido = null, forcar = false, semRosto = false, cobrir = false, pessoa = null } = {}) {
  const [larg, alt] = tela;
  const fmt = formatoDe(larg, alt);
  const limites = [MARGEM_LATERAL, SEGURA_TOPO[fmt], 1 - MARGEM_LATERAL, 1 - SEGURA_BASE[fmt]];
  const rostoReal = rosto != null;
  const r = rosto ? [...rosto] : [...ROSTO_SUPOSTO];
  // semRosto: camada ATRAS da pessoa -- o rosto nao conta como ocupado
  const ocup = [...ocupadas.map((o) => [...o]), ...(semRosto ? [] : [r]), ...(legenda ? [[...legenda]] : [])];
  if (cobrir) return telaDividida(querW, querH, rostoReal, true);
  if (forcar && preferido) {
    return { x: preferido[0], y: preferido[1], escala: 1, modo: "forcado", regiao: "preferido",
      rosto_suposto: !rostoReal };
  }
  if (pessoa === "cima") return telaDividida(querW, querH, rostoReal, false, "cima");
  for (const esc of PASSOS_ESCALA) {
    const w = querW * esc, h = querH * esc;
    if (w > limites[2] - limites[0] || h > limites[3] - limites[1]) continue;
    if (preferido) {
      const [cx, cy] = preferido;
      if (livre([cx - w / 2, cy - h / 2, w, h], ocup, limites)) {
        return { x: r4(cx), y: r4(cy), escala: esc, modo: esc === 1 ? "livre" : "reduzido",
          regiao: "preferido", rosto_suposto: !rostoReal };
      }
    }
    for (let [regiao, cx, cy] of candidatos(r, w, h, limites, legenda)) {
      cx = Math.min(Math.max(cx, limites[0] + w / 2), limites[2] - w / 2);
      cy = Math.min(Math.max(cy, limites[1] + h / 2), limites[3] - h / 2);
      if (livre([cx - w / 2, cy - h / 2, w, h], ocup, limites)) {
        return { x: r4(cx), y: r4(cy), escala: esc, modo: esc === 1 ? "livre" : "reduzido",
          regiao, rosto_suposto: !rostoReal };
      }
    }
  }
  return telaDividida(querW, querH, rostoReal);
}

export function caixaLegenda(preset, tela, linhas = 2) {
  if (!preset) return null;
  const [larg, alt] = tela;
  const tam = Number(preset.tamanho || 80) * (larg / 1080);
  const h = (tam * 1.25 * Math.max(1, linhas)) / alt;
  const yPe = Number(preset.y_pct || 73) / 100;
  const m = Number(preset.margem_lateral_pct || 6) / 100;
  return [m, r4(Math.max(0, yPe - h)), r4(1 - 2 * m), r4(h)];
}

export function cobreRosto(caixaEl, rosto, tolerancia = 0) {
  if (!rosto || !caixaEl) return false;
  return areaCruzada(caixaEl, rosto) > tolerancia;
}

// ------------------------------------------------- trilha de rosto (leitura)
export function caixaEm(trilha, t) {
  if (!trilha?.caixas?.length) return null;
  const fps = Number(trilha.amostras_por_s || 5);
  const cx = trilha.caixas;
  const p = Math.max(0, t * fps);
  const i = Math.floor(p);
  if (i >= cx.length - 1) return cx[cx.length - 1] ? [...cx[cx.length - 1]] : null;
  const a = cx[i], b = cx[i + 1];
  if (!a || !b) return (a || b) ? [...(a || b)] : null;
  const f = p - i;
  return [0, 1, 2, 3].map((d) => r4(a[d] + (b[d] - a[d]) * f));
}

export function uniao(trilha, t0, t1, margem = 0.08) {
  if (!trilha?.caixas?.length) return null;
  const fps = Number(trilha.amostras_por_s || 5);
  const cx = trilha.caixas;
  const i0 = Math.max(0, Math.floor(t0 * fps));
  const i1 = Math.min(cx.length - 1, Math.floor(t1 * fps) + 1);
  let xs0 = 1, ys0 = 1, xs1 = 0, ys1 = 0, achou = false;
  for (let i = i0; i <= i1; i++) {
    const c = cx[i];
    if (!c) continue;
    achou = true;
    xs0 = Math.min(xs0, c[0]); ys0 = Math.min(ys0, c[1]);
    xs1 = Math.max(xs1, c[0] + c[2]); ys1 = Math.max(ys1, c[1] + c[3]);
  }
  if (!achou) return null;
  const x0 = Math.max(0, xs0 - margem), y0 = Math.max(0, ys0 - margem);
  const x1 = Math.min(1, xs1 + margem), y1 = Math.min(1, ys1 + margem);
  return [r4(x0), r4(y0), r4(x1 - x0), r4(y1 - y0)];
}
