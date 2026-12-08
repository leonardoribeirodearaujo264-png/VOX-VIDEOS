// Onde cada mídia fica na tela, e com que tamanho.
//
// Gêmeo de motor/layout.py. Os dois leem casos/layout.json nos testes.
//
// O PROBLEMA QUE ISTO RESOLVE
//
// O preview desenhava imagem com `object-cover` fixo, sem alternativa. Uma
// manchete 16:9 ou um print quadrado entravam num quadro 9:16 ampliados até
// cobrir, e o que sobrava era cortado — em geral justamente o texto, que
// fica nas bordas. Não havia como pedir "cabe inteira".
//
// Aqui existe um modo por item:
//
//   contain   cabe INTEIRA, sobra espaço. Padrão para imagem e print: uma
//             manchete cortada não serve para nada.
//   cover     COBRE a tela, corta o excedente. Padrão para B-roll em tela
//             cheia, onde a borda não carrega informação.
//   livre     a pessoa manda na escala; nada é ajustado automaticamente.
//
// A mesma função calcula o retângulo para o preview (em pixels de tela) e
// para o `filter_complex` (em pixels do vídeo de saída).

export const MODOS = ["contain", "cover", "livre"];

// Modo de quem não disse nada. Projetos antigos não têm o campo, e abrir um
// deles NÃO pode mudar o que a pessoa já viu: o comportamento antigo era
// cover para tudo.
export const PADRAO_ANTIGO = "cover";

// Modos para material NOVO, por tipo.
export const PADRAO_NOVO = { imagem: "contain", video: "cover", cena: "cover" };

/** Fator de escala que leva sw×sh para dentro de lw×lh. */
export function razao(sw, sh, lw, lh, encaixe) {
  if (!sw || !sh) return 1;
  if (encaixe === "livre") return 1;
  const porLargura = lw / sw;
  const porAltura = lh / sh;
  // cover pega o MAIOR: o menor lado passa a caber, o maior sobra e é
  // cortado. contain pega o MENOR: o maior lado cabe, o menor sobra vazio.
  return encaixe === "cover"
    ? Math.max(porLargura, porAltura)
    : Math.min(porLargura, porAltura);
}

/**
 * Retângulo da mídia dentro do canvas.
 * Devolve {x, y, w, h} em pixels. x e y podem ser negativos: em `cover`
 * parte da mídia fica fora, e é isso mesmo.
 */
export function encaixar(sw, sh, lw, lh, encaixe = PADRAO_ANTIGO,
  escala = 1, posX = 0, posY = 0) {
  const modo = MODOS.includes(encaixe) ? encaixe : PADRAO_ANTIGO;
  if (!sw || !sh) return { x: 0, y: 0, w: lw, h: lh };

  const r = razao(sw, sh, lw, lh, modo) * (escala || 1);
  const w = sw * r;
  const h = sh * r;
  return {
    x: (lw - w) / 2 + posX * lw,
    y: (lh - h) / 2 + posY * lh,
    w,
    h,
  };
}

/**
 * O encaixe de um item, respeitando quem não tem o campo.
 * Item antigo (sem `encaixe`) continua em cover — abrir um projeto antigo
 * não pode reposicionar nada.
 */
export function modoDe(item, tipo = "imagem") {
  const m = item?.encaixe;
  if (MODOS.includes(m)) return m;
  if (item && !("encaixe" in item)) return PADRAO_ANTIGO;
  return PADRAO_NOVO[tipo] || "contain";
}

/** Para desenhar num <canvas>: os argumentos de drawImage. */
export function paraCanvas(sw, sh, lw, lh, encaixe, escala, posX, posY) {
  const r = encaixar(sw, sh, lw, lh, encaixe, escala, posX, posY);
  return [r.x, r.y, r.w, r.h];
}

// Folga de proporção abaixo da qual não vale trocar de modo. 4% cobre
// arredondamento de resolução sem criar barra por nada.
export const FOLGA_PROPORCAO = 0.04;

/**
 * Como o VÍDEO PRINCIPAL entra no quadro de saída.
 *
 * Não é o mesmo caso de uma imagem solta:
 *   sem composição  sempre cover — encaixar deixaria tarjas pretas em volta
 *                   da pessoa, pior do que cortar a borda.
 *   com composição  depende da proporção. Gravação vertical indo para o
 *                   YouTube precisa CABER (a pessoa inteira) e deixar as
 *                   laterais para o fundo desfocado.
 *
 * O preview e o filter_complex chamam esta função — é o que impede o
 * enquadramento de divergir entre a tela e o arquivo.
 */
export function modoDoQuadro(sw, sh, lw, lh, compondo) {
  if (!(compondo && sw && sh && lw && lh)) return "cover";
  const alvo = lw / lh;
  const origem = sw / sh;
  return Math.abs(origem - alvo) / alvo > FOLGA_PROPORCAO ? "contain" : "cover";
}
