// Cortes invisíveis em JS: gêmeo de motor/emendas.py, contra os MESMOS casos
// (casos/emendas.json). A regra inteira está documentada no Python; aqui só
// a tradução, linha a linha, para o navegador (manter_trechos do chat) dar o
// mesmo resultado que o backend (Fazer tudo, cortar_silencios, plano da IA).
//
// 1. nunca dentro de uma palavra: a emenda cai entre duas palavras, com folga;
// 2. respiro dentro da frase fica: só pausa maior que o limiar da classe sai;
// 3. remoção deliberada (com fala dentro) é respeitada, só as bordas mudam.

export const INTENSIDADES = {
  leve: { silencio_minimo: 1.2, silencio_margem: 0.25, pausa_frase: 1.5 },
  normal: { silencio_minimo: 0.8, silencio_margem: 0.15, pausa_frase: 1.0 },
  agressiva: { silencio_minimo: 0.45, silencio_margem: 0.08, pausa_frase: 0.5 },
};
export const PADRAO = "normal";
const FIM_DE_FRASE = ".!?…";
const EPS = 0.001;
const MIN_REMOCAO = 0.05;
const MIN_BLOCO = 0.08;
const MIN_BLOCO_SEM_FALA = 0.5;

export function parametros(intensidade) {
  return { ...(INTENSIDADES[String(intensidade || "").toLowerCase()] || INTENSIDADES[PADRAO]) };
}

export function terminaFrase(texto) {
  const t = String(texto || "").trim();
  return t.length > 0 && FIM_DE_FRASE.includes(t[t.length - 1]);
}

function palavrasLimpas(palavras) {
  const fora = [];
  for (const w of palavras || []) {
    if (!w || typeof w !== "object") continue;
    let s = Number(w.start), e = Number(w.end ?? w.start);
    if (!Number.isFinite(s) || !Number.isFinite(e)) continue;
    if (e < s) [s, e] = [e, s];
    if (e - s < EPS) continue;
    fora.push([s, e, String(w.text || w.word || "")]);
  }
  fora.sort((a, b) => a[0] - b[0] || a[1] - b[1]);
  return fora;
}

function anterior(P, t) {
  let ult = null;
  for (const w of P) {
    if (w[1] <= t + EPS) ult = w; else break;
  }
  return ult;
}

function seguinte(P, t) {
  for (const w of P) if (w[0] >= t - EPS) return w;
  return null;
}

function pausa(r0, r1, P, margem, pausaFrase, fimFrase, ponta) {
  const A = anterior(P, r0), B = seguinte(P, r1);
  if (!ponta && A && B) {
    const p = B[0] - A[1];
    const limiar = terminaFrase(A[2]) ? fimFrase : pausaFrase;
    if (p < limiar - EPS) return null;
  }
  const n0 = A ? Math.max(r0, A[1] + margem) : r0;
  const n1 = B ? Math.min(r1, B[0] - margem) : r1;
  if (n1 - n0 < MIN_REMOCAO) return null;
  return [n0, n1];
}

function ajustarRemocao(r0, r1, P, margem, pausaFrase, fimFrase, ponta) {
  const dentro = P.filter((w) => w[0] < r1 - EPS && w[1] > r0 + EPS);
  if (!dentro.length) return pausa(r0, r1, P, margem, pausaFrase, fimFrase, ponta);
  const parcialIni = dentro.filter((w) => w[0] < r0 - EPS);
  const parcialFim = dentro.filter((w) => w[1] > r1 + EPS);
  if (parcialIni.length && parcialFim.length && parcialIni[0] === parcialFim[parcialFim.length - 1]) return null;
  if (parcialIni.length) {
    const w = parcialIni[0];
    r0 = (r0 - w[0]) > (w[1] - r0) ? w[1] : w[0];
  }
  if (parcialFim.length) {
    const w = parcialFim[parcialFim.length - 1];
    r1 = (w[1] - r1) > (r1 - w[0]) ? w[0] : w[1];
  }
  if (r1 - r0 < MIN_REMOCAO) return null;
  const removidas = P.filter((w) => w[0] >= r0 - EPS && w[1] <= r1 + EPS);
  // o detector encostou na borda de uma palavra: e pausa, nao remocao deliberada
  if (!removidas.length) return pausa(r0, r1, P, margem, pausaFrase, fimFrase, ponta);
  const A = anterior(P, r0), B = seguinte(P, r1);
  let n0 = A ? Math.max(r0, A[1] + margem) : r0;
  let n1 = B ? Math.min(r1, B[0] - margem) : r1;
  if (removidas.length) {
    n0 = Math.min(n0, removidas[0][0]);
    n1 = Math.max(n1, removidas[removidas.length - 1][1]);
  } else {
    n0 = Math.min(n0, r1); n1 = Math.max(n1, r0);
  }
  if (n1 - n0 < MIN_REMOCAO) return null;
  return [n0, n1];
}

function normalizar(blocos, duracao) {
  const dur = Math.max(0, Number(duracao) || 0);
  if (!blocos || !blocos.length) return dur > 0 ? [[0, dur]] : [];
  const crus = [];
  for (const b of blocos) {
    let a, c;
    if (b && typeof b === "object" && !Array.isArray(b)) {
      if (b.ativo === false) continue;
      a = Number(b.inicio) || 0; c = Number(b.fim) || 0;
    } else {
      a = Number(b[0]); c = Number(b[1]);
    }
    a = Math.max(0, Math.min(a, dur)); c = Math.max(0, Math.min(c, dur));
    if (c - a > EPS) crus.push([a, c]);
  }
  crus.sort((x, y) => x[0] - y[0] || x[1] - y[1]);
  const fora = [];
  for (const [a, c] of crus) {
    if (fora.length && a <= fora[fora.length - 1][1] + EPS) {
      fora[fora.length - 1][1] = Math.max(fora[fora.length - 1][1], c);
    } else fora.push([a, c]);
  }
  return fora;
}

const r3 = (x) => Math.round(x * 1000) / 1000;

/** Blocos MANTIDOS (tempo da fonte) -> blocos com as emendas no lugar certo. */
export function ajustar(blocos, palavras, duracao, margem = 0.15, pausaFrase = 1.0, fimFrase = 0.8) {
  const dur = Math.max(0, Number(duracao) || 0);
  const base = normalizar(blocos, dur);
  if (!base.length || dur <= 0) return base;
  const P = palavrasLimpas(palavras);
  if (!P.length) return base.map((b) => [...b]);

  const remocoes = [];
  if (base[0][0] > EPS) remocoes.push([0, base[0][0], true]);
  for (let i = 0; i < base.length - 1; i++) remocoes.push([base[i][1], base[i + 1][0], false]);
  if (dur - base[base.length - 1][1] > EPS) remocoes.push([base[base.length - 1][1], dur, true]);

  const ajustadas = [];
  for (const [r0, r1, ponta] of remocoes) {
    const r = ajustarRemocao(r0, r1, P, margem, pausaFrase, fimFrase, ponta);
    if (!r) continue;
    let n0 = Math.max(0, r[0]);
    const n1 = Math.min(dur, r[1]);
    if (ajustadas.length && n0 < ajustadas[ajustadas.length - 1][1]) n0 = ajustadas[ajustadas.length - 1][1];
    if (n1 - n0 >= MIN_REMOCAO) ajustadas.push([n0, n1]);
  }

  const fora = [];
  let t = 0;
  for (const [n0, n1] of ajustadas) {
    if (n0 - t > MIN_BLOCO) fora.push([r3(t), r3(n0)]);
    t = n1;
  }
  if (dur - t > MIN_BLOCO) fora.push([r3(t), r3(dur)]);
  // 4. pedaco mudo e curto entre duas remocoes nao e material: some
  return fora.filter((b) => (b[1] - b[0]) >= MIN_BLOCO_SEM_FALA
    || P.some((w) => w[0] < b[1] - EPS && w[1] > b[0] + EPS));
}
