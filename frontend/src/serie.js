// Série ("PARTE 1", "PARTE 2"...): um vídeo dividido em partes DENTRO do mesmo
// projeto. Funções puras, sem React e sem rede.
//
// Formato guardado no project.json (aditivo, ausente = projeto sem série):
//   serie: { pontos: [14.3, 28.6],            // tempo da FONTE, na grade de quadros
//            selo: { formato: "parte" | "parte_de_total", continua: true } }
//
// Os pontos de divisão estão em tempo da FONTE, como os cortes. A duração de
// cada parte NA SAÍDA descontando o que o corte já tirou: é ela que o
// espectador vê, e é com ela que se compara ao alvo e ao mínimo.

import { EPS, quantizar, recortar } from "./tempo.js";
import { terminaFrase } from "./emendas.js";

export const ALVO_PADRAO_S = 60;      // duração de saída que a parte tenta ter
export const MINIMO_SAIDA_S = 6;      // 3 s de selo + 2,5 s de "Continua" + folga
export const SELO_PADRAO = { formato: "parte", continua: true };

const arred = (n) => Math.round(n * 1e6) / 1e6;
const soma = (trechos) => arred(trechos.reduce((s, [a, b]) => s + (b - a), 0));
const um = (s) => s.toFixed(1).replace(".", ",");

/** Ordenados, sem repetir (a menos de EPS), só números finitos. */
function normalizar(pontos) {
  const v = (Array.isArray(pontos) ? pontos : []).map(Number).filter(Number.isFinite).sort((a, b) => a - b);
  return v.filter((p, i) => i === 0 || p - v[i - 1] > EPS);
}

/** "PARTE 2" ou "PARTE 2/3". */
export function rotuloDaParte(n, total, formato = "parte") {
  return formato === "parte_de_total" ? `PARTE ${n}/${total}` : `PARTE ${n}`;
}

/** [0, ...pontos, dur]: as fronteiras das partes, em tempo da fonte. */
export function limites(serie, dur) {
  const pontos = normalizar(serie?.pontos).filter((p) => p > EPS && p < dur - EPS);
  return [0, ...pontos, dur];
}

/**
 * As partes da série. Sem série (ou sem pontos) é UMA parte: o vídeo inteiro.
 * `trechos` são os trechos mantidos dentro da parte e `saida` a duração dela no
 * arquivo final, já sem o que o corte tirou.
 */
export function partesDaSerie({ serie, cortes, dur }) {
  const lim = limites(serie, dur);
  const partes = [];
  for (let i = 0; i < lim.length - 1; i++) {
    const trechos = recortar(cortes, dur, lim[i], lim[i + 1]);
    partes.push({ n: i + 1, ini: lim[i], fim: lim[i + 1], trechos, saida: soma(trechos) });
  }
  return partes;
}

/** Em que parte (1, 2, ...) cai o instante `t` da fonte. O ponto pertence à parte de depois. */
export function parteEm(serie, t, dur) {
  const pontos = normalizar(serie?.pontos).filter((p) => p > EPS && p < dur - EPS);
  return pontos.filter((p) => p <= t + EPS).length + 1;
}

function palavrasDeVerdade(palavras) {
  return (palavras || [])
    .filter((w) => w && (w.type ?? "word") === "word" && Number.isFinite(Number(w.start)) && Number.isFinite(Number(w.end)))
    .map((w) => ({ text: String(w.text || w.word || ""), start: Number(w.start), end: Number(w.end) }))
    .sort((a, b) => a.start - b.start || a.end - b.end);
}

/**
 * Um ponto de divisão em `t` é aceitável? Devolve { ok, ponto } (o ponto já na
 * grade de quadros) ou { ok: false, motivo } com a razão escrita para a tela.
 * Recusa: fora do vídeo, no meio de uma palavra, repetido, e qualquer parte que
 * ficasse sem trecho mantido ou menor que `minimoSaida` (na SAÍDA).
 */
export function validarPonto({ palavras, cortes, dur, fps, pontos = [], t, minimoSaida = MINIMO_SAIDA_S }) {
  if (!Number.isFinite(Number(t))) return { ok: false, motivo: "Instante inválido." };
  const p = quantizar(Number(t), fps);
  if (p <= EPS || p >= dur - EPS) {
    return { ok: false, motivo: "O ponto precisa ficar dentro do vídeo, longe do começo e do fim." };
  }
  // Tolerancia de meio quadro nas bordas: numa pausa de 0 s (a proxima palavra comeca onde a
  // anterior termina) nenhum quadro cai exatamente na emenda, e o mais proximo entra alguns
  // milissegundos na palavra vizinha. Isso e a grade de quadros, nao "no meio da palavra".
  const folga = Number(fps) > 0 ? 0.5 / Number(fps) : EPS;
  const palavra = palavrasDeVerdade(palavras).find((w) => w.start + folga < p && p < w.end - folga);
  if (palavra) {
    return { ok: false, motivo: `O ponto cai no meio da palavra “${palavra.text}”. Escolha uma pausa entre frases.` };
  }
  const existentes = normalizar(pontos);
  if (existentes.some((q) => Math.abs(q - p) <= EPS)) return { ok: false, motivo: "Já existe um ponto aqui." };

  const partes = partesDaSerie({ serie: { pontos: [...existentes, p] }, cortes, dur });
  for (const parte of partes) {
    if (!parte.trechos.length) {
      return { ok: false, motivo: `A parte ${parte.n} ficaria sem nenhum trecho mantido (tudo nela foi cortado).` };
    }
    if (parte.saida < minimoSaida - 1e-6) {
      return { ok: false, motivo: `A parte ${parte.n} ficaria com ${um(parte.saida)} s, menos que o mínimo de ${um(minimoSaida)} s.` };
    }
  }
  return { ok: true, ponto: p };
}

/**
 * Sugestões de onde começar a próxima parte: no meio da pausa depois de um fim
 * de frase (se a pausa é zero, exatamente no fim dela), dentro da ÚLTIMA parte
 * (depois do último ponto). Ordenadas pela distância entre a duração de saída
 * da parte nova e `alvoSaida`, não pela distância na fonte: o corte muda a conta.
 * Sem transcrição não há o que sugerir ([]): sobra "No cursor".
 */
export function sugerirPontos({ palavras, cortes, dur, fps, alvoSaida = ALVO_PADRAO_S, pontos = [],
  minimoSaida = MINIMO_SAIDA_S, max = 5 }) {
  const ws = palavrasDeVerdade(palavras);
  const existentes = normalizar(pontos);
  const inicio = existentes.length ? existentes[existentes.length - 1] : 0;

  const achados = [];
  for (let i = 0; i < ws.length - 1; i++) {
    const w = ws[i];
    if (!terminaFrase(w.text)) continue;
    if (!recortar(cortes, dur, w.start, w.end).length) continue;   // frase cortada: o espectador nunca a vê
    const prox = ws[i + 1];
    const meio = prox.start > w.end ? (w.end + prox.start) / 2 : w.end;
    const p = quantizar(meio, fps);
    if (p <= inicio + EPS) continue;
    const v = validarPonto({ palavras, cortes, dur, fps, pontos: existentes, t: p, minimoSaida });
    if (!v.ok) continue;
    const saidaPrimeira = soma(recortar(cortes, dur, inicio, v.ponto));
    achados.push({
      t: v.ponto,
      saidaPrimeira,
      saidaResto: soma(recortar(cortes, dur, v.ponto, dur)),
      fraseAntes: ws.slice(Math.max(0, i - 5), i + 1).map((x) => x.text).join(" "),
      palavraDepois: prox.text,
      distancia: Math.abs(saidaPrimeira - alvoSaida),
    });
  }
  achados.sort((a, b) => a.distancia - b.distancia || a.t - b.t);
  const chave = (a) => `${a.saidaPrimeira.toFixed(2)}|${a.saidaResto.toFixed(2)}`;   // mesmo resultado no arquivo final
  const unicos = achados.filter((a, i) => achados.findIndex((b) => Math.abs(b.t - a.t) <= EPS || chave(b) === chave(a)) === i);
  return unicos.slice(0, max);
}

/** Série nova com o ponto acrescentado (ordenado, sem repetir). Não altera a original. */
export function adicionarPonto(serie, ponto) {
  const base = serie && typeof serie === "object" ? serie : {};
  return { selo: { ...SELO_PADRAO }, ...base, pontos: normalizar([...(base.pontos || []), ponto]) };
}

/**
 * "Juntar": a parte `n` volta a ser uma só com a seguinte (tira o ponto n).
 * Sem pontos sobrando a série some ({}): o projeto volta a ser um vídeo só.
 * Parte inexistente: devolve a série como está.
 */
export function removerPonto(serie, n, dur) {
  const todos = normalizar(serie?.pontos);
  // com `dur`, so os pontos que partesDaSerie conta (o `n` da tela e o indice deles)
  const pontos = Number.isFinite(dur) ? todos.filter((p) => p > EPS && p < dur - EPS) : todos;
  if (!Number.isInteger(n) || n < 1 || n > pontos.length) return serie;
  const alvo = pontos[n - 1];
  const resto = todos.filter((p) => p !== alvo);
  return resto.length ? { ...serie, pontos: resto } : {};
}
