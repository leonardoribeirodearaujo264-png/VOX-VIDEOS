// Mapa de tempo: FONTE <-> SAÍDA.
//
// Gêmeo de motor/tempo.py. Os dois leem os mesmos casos de casos/tempo.json
// nos testes; se divergirem, o teste de paridade quebra.
//
// O PROBLEMA QUE ISTO RESOLVE
//
// Os cortes guardam os trechos MANTIDOS em tempo da fonte. O player tocava o
// proxy inteiro e ignorava os buracos: num projeto com cortes em
// [0-14,1] [14,6-22,7] [23-34,9], o preview passava reto por 14,1 -> 15,4,
// mostrando material que não vai para o arquivo final. O contador dizia
// 35,1 s e o MP4 saía com 34,1 s. Quem editava não via o que ia exportar.
//
// A partir daqui existe UM lugar que converte entre os dois tempos, e
// preview, timeline, legendas, elementos e export passam todos por ele.
//
// VOCABULÁRIO
//   fonte  tempo no arquivo original (e no proxy, que tem a mesma duração)
//   saída  tempo no vídeo final, já sem os trechos removidos
//
// Tudo aqui é função pura: sem estado, sem rede, sem React.

// Abaixo disto dois instantes são o mesmo instante. Um quadro a 60 fps dura
// 16,7 ms; 1 ms é fino o bastante para não confundir quadros e grosso o
// bastante para absorver erro de ponto flutuante.
export const EPS = 0.001;

const arred = (n) => Math.round(n * 1e6) / 1e6;

/**
 * Prende o instante na grade de quadros.
 *
 * Um corte em 14,1037 s num vídeo de 30 fps não existe: o quadro mais
 * próximo começa em 14,1000 e o seguinte em 14,1333. Guardar o valor cru faz
 * o `select` do ffmpeg escolher um quadro e o player do preview escolher
 * outro — meio quadro de descompasso que ninguém consegue explicar.
 *
 * Arredondamento para o quadro MAIS PRÓXIMO, igual nos dois gêmeos.
 */
export function quantizar(t, fps) {
  const f = Number(fps) || 0;
  if (f <= 0) return arred(Number(t) || 0);
  return arred(Math.round((Number(t) || 0) * f) / f);
}

/** Alinha os dois lados de cada corte à grade de quadros. */
export function quantizarCortes(cortes, fps) {
  return (cortes || []).map((c) => {
    if (c && typeof c === "object" && !Array.isArray(c)) {
      return { ...c, inicio: quantizar(c.inicio, fps), fim: quantizar(c.fim, fps) };
    }
    return [quantizar(c[0], fps), quantizar(c[1], fps)];
  });
}

/**
 * Instante da FONTE do último quadro que o vídeo final mostra.
 *
 * Não é o fim do último trecho: aquele instante é a BORDA depois do último
 * quadro. Mandar o player para lá mostra preto, ou faz o <video> disparar
 * `ended` e voltar ao início. O que se quer ver é o quadro de antes.
 */
export function ultimoQuadro(cortes, duracao, fps) {
  const tr = trechos(cortes, duracao);
  if (!tr.length) return 0;
  const [inicio, fim] = tr[tr.length - 1];
  const passo = Number(fps) > 0 ? 1 / Number(fps) : 0;
  return quantizar(Math.max(inicio, fim - passo), fps);
}

/**
 * Normaliza os trechos mantidos: ordenados, dentro do vídeo, sem sobrepor.
 * Lista vazia significa "o vídeo inteiro" — a convenção que a timeline já usa.
 */
export function trechos(cortes, duracao) {
  const dur = Math.max(0, Number(duracao) || 0);
  if (!cortes || !cortes.length) return dur > 0 ? [[0, dur]] : [];

  const crus = [];
  for (const c of cortes) {
    let a; let b;
    if (c && typeof c === "object" && !Array.isArray(c)) {
      if (c.ativo === false) continue;
      a = Number(c.inicio) || 0;
      b = Number(c.fim) || 0;
    } else {
      a = Number(c[0]) || 0;
      b = Number(c[1]) || 0;
    }
    a = Math.max(0, Math.min(a, dur));
    b = Math.max(0, Math.min(b, dur));
    if (b - a > EPS) crus.push([a, b]);
  }
  crus.sort((x, y) => x[0] - y[0] || x[1] - y[1]);

  // Sobreposição vira um trecho só: dois trechos que se cruzam fariam o
  // ffmpeg repetir o pedaço comum, e o mapa deixaria de ser monotônico —
  // duas posições de saída para o mesmo instante da fonte.
  const fundidos = [];
  for (const [a, b] of crus) {
    const u = fundidos[fundidos.length - 1];
    if (u && a <= u[1] + EPS) u[1] = Math.max(u[1], b);
    else fundidos.push([a, b]);
  }
  return fundidos;
}

export function duracaoSaida(cortes, duracao) {
  return arred(trechos(cortes, duracao).reduce((s, [a, b]) => s + (b - a), 0));
}

/** Instante da fonte -> instante da saída. null se o trecho foi removido. */
export function fonteParaSaida(t, cortes, duracao) {
  let acc = 0;
  for (const [a, b] of trechos(cortes, duracao)) {
    if (t < a - EPS) return null;      // cai num buraco antes deste trecho
    if (t <= b + EPS) return arred(acc + (t - a));
    acc += b - a;
  }
  return null;                          // depois do último trecho
}

/**
 * Os trechos mantidos que caem dentro de [ini, fim], em tempo da FONTE, sem
 * mudar o que o corte já decidiu: é o que uma parte da série exporta. Um
 * intervalo vazio, invertido ou todo dentro de um buraco devolve [] (quem
 * chama recusa a parte). Gêmeo de `recortar` em motor/tempo.py.
 */
export function recortar(cortes, duracao, ini, fim) {
  const a0 = Number(ini) || 0;
  const b0 = Number(fim) || 0;
  if (b0 - a0 <= EPS) return [];
  const fora = [];
  for (const [a, b] of trechos(cortes, duracao)) {
    const x = Math.max(a, a0);
    const y = Math.min(b, b0);
    if (y - x > EPS) fora.push([arred(x), arred(y)]);
  }
  return fora;
}

/** Instante da saída -> instante da fonte. Preso dentro do vídeo. */
export function saidaParaFonte(t, cortes, duracao) {
  const tt = Math.max(0, Number(t) || 0);
  const tr = trechos(cortes, duracao);
  let acc = 0;
  for (let i = 0; i < tr.length; i++) {
    const [a, b] = tr[i];
    const fim = acc + (b - a);
    if (tt < fim - EPS) return arred(a + (tt - acc));
    if (Math.abs(tt - fim) <= EPS) {
      // EMENDA. Este instante da saída é, ao mesmo tempo, o fim deste trecho
      // e o começo do próximo. Para um player o que importa é o quadro que
      // vem A SEGUIR: quem arrasta o cursor até a emenda quer ver o trecho
      // de baixo começar, não o de cima terminar.
      return arred(i + 1 < tr.length ? tr[i + 1][0] : b);
    }
    acc = fim;
  }
  return tr.length ? arred(tr[tr.length - 1][1]) : 0;
}

/** O instante da fonte sobrevive ao corte? */
export function dentro(t, cortes, duracao) {
  return fonteParaSaida(t, cortes, duracao) !== null;
}

/**
 * Para onde o player deve pular, estando em `t` na fonte.
 * null quer dizer "siga tocando" — ou porque `t` está no meio de um trecho
 * mantido, ou porque o vídeo acabou. Quem chama distingue com `acabou()`.
 */
export function proximoSalto(t, cortes, duracao) {
  for (const [a, b] of trechos(cortes, duracao)) {
    if (t < a - EPS) return arred(a);   // estava num buraco: pula adiante
    if (t < b - EPS) return null;       // dentro de um trecho: segue
  }
  return null;                           // passou do último
}

export function acabou(t, cortes, duracao) {
  const tr = trechos(cortes, duracao);
  return !tr.length || t >= tr[tr.length - 1][1] - EPS;
}
