// Matematica da composicao de fundo e cena.
//
// Este arquivo tem um gemeo em Python: backend/composicao.py. As duas
// implementacoes precisam dar o MESMO numero, porque uma desenha o preview e a
// outra manda no FFmpeg que gera o arquivo final. Se divergirem, o usuario
// posiciona o cenario na tela e recebe outro no MP4.
//
// Tudo e calculado no canvas de referencia 1080x1920 e so depois convertido
// para os pixels da tela por um fator de escala unico.

export const LARG = 1080;
export const ALT = 1920;

export const FUNDO_PADRAO = {
  modo: "nenhum",          // nenhum | cor | imagem | video | desfoque
  cor: "101014",
  arquivo: null,
  desfoque_real: 26,       // desfoque aplicado ao proprio fundo da gravacao
  escala: 1.0,
  pos_x: 0.0,              // fracao da largura, 0 = centro
  pos_y: 0.0,
  profundidade: 6,         // desfoque do cenario, simula distancia
  color_match: 0.45,       // 0..1, quanto a pessoa puxa a luz do cenario
  sombra: 0.4,             // 0..1
  borda: 2.0,              // suavizacao da borda do recorte, em px de 1080
  contencao: 0.55,         // 0..1, quanto a borda e "mordida" para dentro
};

/** Enquadra uma fonte sw x sh cobrindo o canvas, com escala e deslocamento.
 *  Equivale ao `fit: cover` mais um pan/zoom manual. */
export function cobrir(sw, sh, escala = 1, posX = 0, posY = 0,
  W = LARG, H = ALT) {
  if (!sw || !sh) return { x: 0, y: 0, w: W, h: H };
  const r = Math.max(W / sw, H / sh) * (escala || 1);
  const w = sw * r;
  const h = sh * r;
  return {
    x: (W - w) / 2 + posX * W,
    y: (H - h) / 2 + posY * H,
    w,
    h,
  };
}

/** Transicao de entrada/saida de uma cena: 0 fora, 1 totalmente visivel.
 *  Curva suave (smoothstep) nos dois extremos. */
export function opacidadeCena(t, cena) {
  const d = Math.max(0.01, cena.transicao ?? 0.4);
  if (t < cena.t0 - d || t > cena.t1 + d) return 0;
  const sobe = suave((t - (cena.t0 - d)) / d);
  const desce = 1 - suave((t - cena.t1) / d);
  return Math.max(0, Math.min(1, Math.min(sobe, desce)));
}

function suave(x) {
  const c = Math.max(0, Math.min(1, x));
  return c * c * (3 - 2 * c);
}

export function cenaEm(cenas, t) {
  let melhor = null;
  let maior = 0;
  for (const c of cenas || []) {
    const o = opacidadeCena(t, c);
    if (o > maior) { maior = o; melhor = c; }
  }
  return melhor ? { cena: melhor, opacidade: maior } : null;
}

/** Ganho por canal que aproxima a media da pessoa da media do cenario.
 *
 *  Nao e um color grade completo: e um empurrao na direcao certa, que e o que
 *  resolve o "recorte colado" sem inventar uma correcao que o render nao
 *  consiga reproduzir. O FFmpeg aplica o mesmo numero com colorchannelmixer.
 */
export function ganhoColorMatch(mediaPessoa, mediaFundo, intensidade) {
  const k = Math.max(0, Math.min(1, intensidade ?? 0));
  const g = [0, 1, 2].map((i) => {
    const p = Math.max(8, mediaPessoa[i]);
    const f = Math.max(8, mediaFundo[i]);
    return 1 + k * (f / p - 1);
  });
  // teto e piso evitam que uma cena muito escura apague a pessoa
  return g.map((v) => Math.max(0.6, Math.min(1.6, v)));
}

export function hexParaRgb(c) {
  const h = String(c || "000000").replace("#", "");
  const n = parseInt(h.length === 3
    ? h.split("").map((x) => x + x).join("") : h, 16);
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
}

/** Media de cor de um ImageData, ignorando pixels quase transparentes. */
export function mediaCor(dados) {
  const d = dados.data;
  let r = 0, g = 0, b = 0, n = 0;
  // amostra 1 pixel a cada 16: a media nao muda e fica ~16x mais rapido
  for (let i = 0; i < d.length; i += 64) {
    if (d[i + 3] < 24) continue;
    r += d[i]; g += d[i + 1]; b += d[i + 2]; n++;
  }
  return n ? [r / n, g / n, b / n] : [128, 128, 128];
}
