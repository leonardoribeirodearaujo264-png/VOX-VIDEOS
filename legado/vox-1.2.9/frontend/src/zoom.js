/**
 * Zoom e tremor no PREVIEW: gemeo de motor.expressao_zoom /
 * expressoes_tremor / janelas_pb (Python). As mesmas contas, no mesmo tempo
 * (o da SAIDA, depois dos cortes), para o quadro da tela bater com o MP4.
 *
 * Numeros compartilhados com o Python: rampa 0.5 s, teto 1.45, tremor
 * amplitude 0.012 e frequencias 41/29.
 */
import * as T from "./tempo.js";

export const RAMPA = 0.5;
export const TETO = 1.45;
export const TREMOR_AMPL = 0.012;
export const TREMOR_FX = 41.0;
export const TREMOR_FY = 29.0;

/** {z, dx, dy, pb} no instante `t` da FONTE. dx/dy em fracao do quadro. */
export function estadoZoom(projeto, t) {
  const auto = projeto?.auto || {};
  const dur = Math.max(1, Number(projeto?.video?.duracao || 1));
  const cortes = projeto?.cortes || [];
  const it = T.fonteParaSaida(t, cortes, dur);
  const fora = { z: 1, dx: 0, dy: 0, pb: false };
  if (it == null) return fora;
  let soma = 0;
  if (auto.zoom_dinamico) {
    const k = Number(auto.zoom_intensidade || 1.06);
    const fim = T.duracaoSaida(cortes, dur) || dur;
    soma += Math.min((k - 1) * it / fim, k - 1);
  }
  let dx = 0, dy = 0;
  for (const zt of auto.zoom_trechos || []) {
    if (!zt || typeof zt !== "object") continue;
    const t0 = Number(zt.t0), t1 = Number(zt.t1), k = Number(zt.intensidade || 1.12);
    if (!(t1 - t0 >= 0.05) || k <= 1) continue;
    if (t < t0 || t > t1) continue;
    const sa = T.fonteParaSaida(Math.max(t0, 0), cortes, dur);
    if (sa == null) continue;
    const sb = T.fonteParaSaida(Math.min(t1, dur), cortes, dur) ?? sa + (t1 - t0);
    const rampa = Math.max(0.1, Math.min(RAMPA, (sb - sa) / 2));
    soma += (k - 1) * Math.min((it - sa) / rampa, 1);
    if (zt.tremor) {
      dx += TREMOR_AMPL * Math.sin(it * TREMOR_FX);
      dy += TREMOR_AMPL * Math.cos(it * TREMOR_FY);
    }
  }
  // zoom alternado entre blocos vizinhos (cortes invisiveis): os blocos
  // impares ganham o extra, seco -- motor.blocos_alternados
  soma += extraAlternado(auto, cortes, dur, t);
  const z = soma > 0 ? Math.min(1 + soma, TETO) : 1;
  const pb = (auto.pb_trechos || []).some((tr) => Array.isArray(tr) && tr.length === 2
    && t >= Number(tr[0]) && t <= Number(tr[1]));
  return { z, dx, dy, pb };
}

export const ZOOM_ALTERNADO_PADRAO = 1.07;

/** Blocos (tempo da FONTE) que ganham o zoom alternado: [a, b, extra]. */
export function blocosAlternados(auto, cortes, dur) {
  if (!auto?.zoom_alternado) return [];
  let k = Number(auto.zoom_alternado_intensidade || ZOOM_ALTERNADO_PADRAO);
  if (!Number.isFinite(k)) k = ZOOM_ALTERNADO_PADRAO;
  k = Math.max(1, Math.min(1.3, k));
  const tr = T.trechos(cortes, dur);
  if (k <= 1 || tr.length < 2) return [];
  return tr.map(([a, b], i) => (i % 2 === 1 ? [a, b, Math.round((k - 1) * 1e4) / 1e4] : null)).filter(Boolean);
}

function extraAlternado(auto, cortes, dur, t) {
  for (const [a, b, extra] of blocosAlternados(auto, cortes, dur)) {
    // o quadro exato da emenda pertence ao bloco que COMECA nela (gte/lt)
    if (t >= a && t < b) return extra;
  }
  return 0;
}

/** CSS para o <video>: o zoompan amplia em torno do centro e desloca o
 *  recorte por dx/dy (fracao da largura/altura); aqui e scale + translate. */
export function estiloZoom(st) {
  const css = {};
  if (st.z !== 1 || st.dx || st.dy) {
    css.transform = `scale(${st.z}) translate(${(-st.dx * 100).toFixed(3)}%, ${(-st.dy * 100).toFixed(3)}%)`;
    css.transformOrigin = "50% 50%";
  }
  if (st.pb) css.filter = "grayscale(1)";
  return css;
}
