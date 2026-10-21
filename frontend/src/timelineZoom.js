// Zoom da timeline e avisos de midia, fora do componente (testavel sem DOM).

export const ZOOM_MIN = 1;       // 1 = o video inteiro na largura da tela
export const ZOOM_MAX = 40;
export const PASSO_ZOOM = 1.6;

/** `direcao` +1 aproxima, -1 afasta. Sempre dentro de [ZOOM_MIN, ZOOM_MAX]. */
export function proximoZoom(z, direcao) {
  const novo = direcao > 0 ? z * PASSO_ZOOM : z / PASSO_ZOOM;
  return Math.min(ZOOM_MAX, Math.max(ZOOM_MIN, novo));
}

const EDITAVEIS = new Set(["INPUT", "TEXTAREA", "SELECT"]);

/** O que uma tecla pede ao zoom: +1, -1 ou 0 (nada). Ignora digitacao em
 *  campo de texto e combinacoes com Ctrl/Alt/Meta (Ctrl + e o zoom do
 *  navegador). `=` conta como `+` (mesma tecla, sem Shift). */
export function direcaoDaTecla(e) {
  if (e.ctrlKey || e.metaKey || e.altKey) return 0;
  const alvo = e.target;
  if (alvo && (EDITAVEIS.has(alvo.tagName) || alvo.isContentEditable)) return 0;
  if (e.key === "+" || e.key === "=" || e.code === "NumpadAdd") return 1;
  if (e.key === "-" || e.key === "_" || e.code === "NumpadSubtract") return -1;
  return 0;
}

/** Texto para a barra quando miniaturas ou onda nao carregaram. Antes a falha
 *  virava so "clipe liso" e a pessoa nao sabia por que. Vazio = tudo certo. */
export function avisoDeMidia({ erroTira, erroOnda } = {}) {
  const partes = [];
  if (erroTira) partes.push(`miniaturas indisponíveis (${erroTira})`);
  if (erroOnda) partes.push(`onda do áudio indisponível (${erroOnda})`);
  return partes.join(" · ");
}
