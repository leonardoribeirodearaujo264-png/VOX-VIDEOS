// Trilha A1 desvinculada (CONTRATO-VERSAO-MAO.md, seção 4).
//
// Funções puras: a timeline edita, o preview toca e o backend (motor.py,
// `filtro_audio`) exporta pela MESMA regra:
//   trecho = {id, t0, t1 (tempo da FONTE), em (início na SAÍDA, s),
//             volume (0–2, padrão 1), fade_in (s), fade_out (s)}
// Trechos não se sobrepõem na saída; buraco = silêncio.

import { trechos as mantidos } from "./tempo.js";

const EPS = 1e-6;
const MIN = 0.05;                       // trecho mais curto que se aceita (s)

const arred = (x) => Math.round(x * 1e6) / 1e6;
const dur = (t) => t.t1 - t.t0;
const ordenar = (lista) => [...lista].sort((a, b) => a.em - b.em);

/** Normaliza um trecho: números válidos, volume 0–2, fades dentro do trecho. */
export function normalizar(t) {
  const t0 = Math.max(0, Number(t.t0) || 0);
  const t1 = Math.max(t0, Number(t.t1) || 0);
  const len = t1 - t0;
  const vol = t.volume == null ? 1 : Math.max(0, Math.min(2, Number(t.volume) || 0));
  const fi = Math.max(0, Math.min(len, Number(t.fade_in) || 0));
  const fo = Math.max(0, Math.min(len - fi, Number(t.fade_out) || 0));
  return { ...t, t0: arred(t0), t1: arred(t1), em: arred(Math.max(0, Number(t.em) || 0)),
           volume: vol, fade_in: arred(fi), fade_out: arred(fo) };
}

/** Ao desvincular: um trecho por corte da V1, cada um onde já tocava na
 *  saída. Nada muda no som até a pessoa mexer. */
export function desvincular(cortes, duracao) {
  let em = 0;
  return mantidos(cortes, duracao).map(([a, b], i) => {
    const t = { id: "a" + i, t0: arred(a), t1: arred(b), em: arred(em),
                volume: 1, fade_in: 0, fade_out: 0 };
    em += b - a;
    return t;
  });
}

/** Corta o trecho que passa em `tSaida` em dois. null se não há o que cortar. */
export function cortarEm(lista, tSaida) {
  const i = lista.findIndex((t) => tSaida > t.em + MIN && tSaida < t.em + dur(t) - MIN);
  if (i < 0) return null;
  const t = lista[i];
  const meio = arred(t.t0 + (tSaida - t.em));
  const a = normalizar({ ...t, id: t.id + "a", t1: meio, fade_out: 0 });
  const b = normalizar({ ...t, id: t.id + "b", t0: meio, em: arred(tSaida), fade_in: 0 });
  const nova = [...lista];
  nova.splice(i, 1, a, b);
  return nova;
}

/** Tira o trecho: o lugar dele vira silêncio (sem ripple). */
export function apagar(lista, id) {
  return lista.filter((t) => t.id !== id);
}

/** Move o trecho para `novoEm` na saída, preso entre os vizinhos (sem
 *  sobrepor) e dentro de [0, limite] quando `limite` é dado. */
export function mover(lista, id, novoEm, limite = Infinity) {
  const alvo = lista.find((t) => t.id === id);
  if (!alvo) return lista;
  const len = dur(alvo);
  const outros = ordenar(lista.filter((t) => t.id !== id));
  const centro = alvo.em + len / 2;
  // vizinhos pela posição ATUAL: o trecho não pula por cima de ninguém
  let min = 0;
  let max = Math.max(0, limite - len);
  for (const o of outros) {
    const fimO = o.em + dur(o);
    if (fimO <= centro + EPS && o.em < centro) min = Math.max(min, fimO);
    else if (o.em >= centro - EPS) max = Math.min(max, o.em - len);
  }
  if (max < min) max = min;
  const em = arred(Math.max(min, Math.min(max, Number(novoEm) || 0)));
  return lista.map((t) => (t.id === id ? { ...t, em } : t));
}

export function volume(lista, id, v) {
  return lista.map((t) => (t.id === id ? normalizar({ ...t, volume: v }) : t));
}

export function fades(lista, id, fadeIn, fadeOut) {
  return lista.map((t) => (t.id === id
    ? normalizar({ ...t,
      fade_in: fadeIn == null ? t.fade_in : fadeIn,
      fade_out: fadeOut == null ? t.fade_out : fadeOut })
    : t));
}

/** Ganho do trecho no instante `local` (s desde o início dele): volume × fades.
 *  Rampa linear, igual ao `afade` (curva tri) do ffmpeg. */
export function ganho(t, local) {
  const len = dur(t);
  let g = t.volume == null ? 1 : t.volume;
  if (t.fade_in > 0 && local < t.fade_in) g *= Math.max(0, local / t.fade_in);
  const resta = len - local;
  if (t.fade_out > 0 && resta < t.fade_out) g *= Math.max(0, resta / t.fade_out);
  return g;
}

/** O que tocar no instante `tSaida`: {id, fonteT, volume} ou null (silêncio). */
export function tocarEm(lista, tSaida) {
  for (const t of lista || []) {
    const local = tSaida - t.em;
    if (local >= -EPS && local < dur(t) - EPS) {
      const l = Math.max(0, local);
      return { id: t.id, fonteT: arred(t.t0 + l), volume: ganho(t, l) };
    }
  }
  return null;
}

/** Instantes da saída que o trecho ocupa: [inicio, fim]. */
export function naSaida(t) {
  return [t.em, arred(t.em + dur(t))];
}
