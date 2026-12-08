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

// ---------------------------------------------------------------- legivel ----
/** Largura que um bloco de legenda precisa ter para o texto dele ser lido: com
 *  menos que isto (medido: mediana de 30 px, nenhum de 70) a faixa vira uma
 *  fileira de bloquinhos "O qu", "ensin". */
export const ALVO_BLOCO_PX = 70;
/** Teto do zoom automatico: em video longo, legivel demais vira rolagem sem fim. */
export const ZOOM_LEGIVEL_MAX = 12;

/** Mediana das duracoes (s). Mediana, nao media: um bloco longo isolado nao
 *  pode ditar o zoom. Lista par: o elemento de cima do meio. */
export function medianaDeDuracoes(blocos) {
  const d = (blocos || []).map((b) => b.fim - b.inicio).filter((x) => x > 0).sort((a, b) => a - b);
  return d.length ? d[Math.floor(d.length / 2)] : 0;
}

/** O menor zoom (de `ZOOM_MIN` a `ZOOM_LEGIVEL_MAX`) em que o bloco de legenda
 *  mediano chega a `alvoPx`. `larg` e a largura da faixa em px, `dur` a duracao
 *  do video em s. Sem blocos ou com medida invalida: 1 (ajustar a tela). */
export function zoomLegivel(args) {
  return planoLegivel(args).zoom;
}

/** O mesmo calculo, dizendo tambem se o alvo FOI atingido. Em video longo o
 *  zoom ideal passa do teto (10 min -> ~40x, teto 12x): nesse caso o bloco ainda
 *  fica ilegivel e perde-se a visao geral sem ganhar leitura, entao quem chama
 *  nao deve aplicar o zoom por conta propria. `alcancado: false` tambem quando
 *  nao ha legenda ou a medida e invalida. */
export function planoLegivel({ blocos, larg, dur, alvoPx = ALVO_BLOCO_PX }) {
  const med = medianaDeDuracoes(blocos);
  if (!(med > 0) || !(larg > 0) || !(dur > 0)) return { zoom: ZOOM_MIN, alcancado: false };
  const ideal = (alvoPx * dur) / (larg * med);
  return {
    zoom: Math.min(ZOOM_LEGIVEL_MAX, Math.max(ZOOM_MIN, ideal)),
    alcancado: ideal <= ZOOM_LEGIVEL_MAX + 1e-9,
  };
}

// ------------------------------------------------------------------ roda ----
/** Fator de zoom de UM evento de roda com Ctrl. Continuo, nao em passos fixos:
 *  o pinch do touchpad chega como dezenas de eventos por segundo com `deltaY`
 *  pequeno, e um passo de 1,6x por evento virava um salto de 1x a 40x. Limitado
 *  por evento. `deltaMode` 1 = linhas, 2 = paginas (o resto, pixels). */
export function fatorDaRoda({ deltaY = 0, deltaMode = 0 } = {}) {
  if (!deltaY) return 1;                        // Ctrl + rolagem horizontal: nada
  const px = deltaMode === 1 ? deltaY * 16 : deltaMode === 2 ? deltaY * 400 : deltaY;
  return Math.min(2, Math.max(0.5, Math.exp(-px * 0.01)));
}

export function zoomPorFator(z, fator) {
  return Math.min(ZOOM_MAX, Math.max(ZOOM_MIN, z * fator));
}


/** Nova rolagem horizontal para que o instante que estava sob `ancoraX` (px a
 *  partir da borda esquerda da faixa visivel) continue no mesmo lugar da tela
 *  depois de mudar a escala. Nunca negativa. */
export function scrollAoZoomar({ scrollLeft, ancoraX, pxAntes, pxDepois }) {
  if (!(pxAntes > 0) || !(pxDepois > 0)) return Math.max(0, scrollLeft || 0);   // escala invalida: nao muda
  const t = (scrollLeft + ancoraX) / pxAntes;
  return Math.max(0, t * pxDepois - ancoraX);
}

/** Rolagem que traz a agulha de volta a vista, ou `null` se ela ja esta
 *  visivel (com `margem` de folga nas duas bordas) ou se a rolagem ja e a certa. */
export function scrollParaAgulha({ scrollLeft, visivel, xAgulha, margem = 48 }) {
  let alvo = null;
  if (xAgulha > scrollLeft + visivel - margem) alvo = xAgulha - visivel + margem;
  else if (xAgulha < scrollLeft + margem) alvo = Math.max(0, xAgulha - margem);
  return alvo === null || Math.abs(alvo - scrollLeft) < 0.5 ? null : alvo;
}
