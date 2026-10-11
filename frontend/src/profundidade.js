// Profundidade das camadas no PREVIEW: gemeo de backend/profundidade.py.
//
// Toda camada (icone/imagem em `elementos`, 3D em `elementos3d`, motion em
// `motion`) tem `profundidade`: "frente" (padrao, por cima de tudo),
// "atras" (atras da pessoa recortada) ou "fundo" (atras da pessoa e abaixo
// do cenario -- igual a "atras" quando o cenario cobre o quadro).
//
// Ordem de desenho, a mesma do render (grafo.montar):
//   fundo -> camadas "fundo" -> cena do trecho -> camadas "atras" -> sombra
//   -> pessoa recortada -> camadas "frente" (HTML do Preview) -> legenda -> @
//
// O Palco.jsx so desenha o que recebe pronto em `camadasAtras`:
//   { id, profundidade: "atras" | "fundo", tipo: "imagem" | "video", src,
//     elemento?, x, y, w, h, rot, opacidade, escalaAnim?, pivo?, t0?,
//     desfoque?, revelado?, encaixe?: "fill" | "contain" }
// com x, y = centro em fracao da tela, w, h = tamanho em fracao da tela,
// rot em graus (horario), opacidade 0..1 ja com a entrada/saida aplicada.
// `prepararCamadasAtras` monta essa lista a partir do projeto no instante
// `t`, com a MESMA geometria que o Preview usa para as camadas da frente
// (e que o ffmpeg usa no render): por isso o titulo atras da cabeca fica
// no mesmo lugar nas duas pontas.

import { estado as estadoAnim, normalizar as normalizarAnim } from "./animacao.js";

export const PROFUNDIDADES = ["frente", "atras", "fundo"];
export const PADRAO = "frente";
const LISTAS = [["elemento", "elementos"], ["3d", "elementos3d"], ["motion", "motion"]];

export function profundidadeDe(item) {
  const p = item?.profundidade;
  return PROFUNDIDADES.includes(p) ? p : PADRAO;
}

/** {frente: [{tipo, item}], atras: [...], fundo: [...]}, na ordem do projeto
 *  (elementos, depois 3D, depois motion -- a ordem que o render sempre usou). */
export function separar(projeto) {
  const out = { frente: [], atras: [], fundo: [] };
  for (const [tipo, lista] of LISTAS) {
    for (const item of projeto?.[lista] || []) {
      if (item && typeof item === "object") out[profundidadeDe(item)].push({ tipo, item });
    }
  }
  return out;
}

/** As camadas atras da pessoa, de baixo para cima: "fundo" e depois "atras". */
export function camadasAtras(projeto) {
  const s = separar(projeto);
  return [...s.fundo, ...s.atras];
}

/** O canvas do Palco (e a segmentacao) precisa entrar? Fundo trocado, cena
 *  atras com arquivo, ou qualquer camada atras/fundo. B-roll nao conta. */
export function precisaRecorte(projeto) {
  const modo = projeto?.fundo?.modo || "nenhum";
  if (modo !== "nenhum") return true;
  for (const c of projeto?.cenas || []) {
    if ((c.arquivo || c.url) && (c.modo || "atras") !== "cobrir") return true;
  }
  return camadasAtras(projeto).length > 0;
}

/** Geometria de UMA camada no instante t: {x, y, w, h, rot, opacidade,
 *  escalaAnim, desfoque, revelado, visivel, pivo?}. Fracoes da tela.
 *  `baseL`/`baseA` = quadro de referencia (1080x1920 ou 1920x1080). */
export function geometria(tipo, item, t, baseL, baseA) {
  const t0 = Number(item.t0 || 0), t1 = Number(item.t1 || 0);
  if (t < t0 || t > t1) return null;
  const razao = baseL / baseA;
  if (tipo === "elemento") {
    const deArquivo = !!item.arquivo;
    const an = estadoAnim(normalizarAnim(item, deArquivo ? "imagem" : "icone"), t - t0, t1 - t0);
    const w = deArquivo ? (item.escala ?? 0.8) : (item.tamanho ?? 180) / baseL;
    const h = deArquivo ? w * (item.proporcao ?? 0.36) * razao : (item.tamanho ?? 180) / baseA;
    return {
      x: item.x + an.dx, y: item.y + an.dy, w, h, rot: item.rot ?? 0,
      opacidade: (item.opacidade ?? 1) * an.opacidade, escalaAnim: an.escala,
      desfoque: an.desfoque, revelado: an.revelado, visivel: an.visivel,
      encaixe: deArquivo ? "contain" : "fill",
    };
  }
  if (tipo === "3d") {
    const an = estadoAnim(normalizarAnim(item, "3d"), t - t0, t1 - t0);
    const w = item.escala ?? 0.42;
    return {
      x: (item.x ?? 0.5) + an.dx, y: (item.y ?? 0.32) + an.dy, w, h: w * razao, rot: item.rot ?? 0,
      opacidade: (item.opacidade ?? 1) * an.opacidade, escalaAnim: an.escala,
      desfoque: an.desfoque, revelado: an.revelado, visivel: an.visivel, encaixe: "fill",
    };
  }
  if (tipo === "motion") {
    // o WebM e do tamanho da tela com o conteudo em props.x/y; mover =
    // deslocar o quadro inteiro pela diferenca; girar/escalar e em torno do
    // ponto renderizado (pivo), a mesma conta do Preview e do Remotion
    const px = item.props?.x ?? 0.5, py = item.props?.y ?? 0.3;
    const pe = item.props?.escala ?? 1, pr = item.props?.rot ?? 0;
    const an = estadoAnim(normalizarAnim(item, "motion"), t - t0, t1 - t0);
    const dx = (item.x ?? px) - px, dy = (item.y ?? py) - py;
    return {
      x: 0.5 + dx + an.dx, y: 0.5 + dy + an.dy, w: 1, h: 1,
      rot: (item.rot ?? pr) - pr, escalaAnim: an.escala * ((item.escala ?? pe) / pe),
      pivo: { x: px + dx + an.dx, y: py + dy + an.dy },
      opacidade: (item.opacidade ?? 1) * an.opacidade,
      desfoque: an.desfoque, revelado: an.revelado, visivel: an.visivel, encaixe: "fill",
    };
  }
  return null;
}

/** Lista pronta para o Palco (`camadasAtras`), de baixo para cima, no
 *  instante `t`. `fonte(tipo, item)` e dado pelo Preview e devolve
 *  {tipo: "imagem"|"video", src} ou {tipo, elemento} (um <img>/<video> ja
 *  sincronizado) -- null pula a camada (motion sem arquivo, por exemplo). */
export function prepararCamadasAtras(projeto, t, baseL, baseA, fonte) {
  const out = [];
  for (const { tipo, item } of camadasAtras(projeto)) {
    const g = geometria(tipo, item, t, baseL, baseA);
    if (!g || !g.visivel || g.opacidade <= 0) continue;
    const f = fonte ? fonte(tipo, item) : null;
    if (!f) continue;
    out.push({ id: `${tipo}:${item.id}`, origem: tipo, profundidade: profundidadeDe(item),
               t0: Number(item.t0 || 0), ...g, ...f });
  }
  return out;
}
