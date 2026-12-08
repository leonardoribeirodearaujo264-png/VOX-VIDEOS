import { describe, expect, it } from "vitest";
import {
  ALVO_PADRAO_S, MINIMO_SAIDA_S, adicionarPonto, parteEm, partesDaSerie, removerPonto,
  rotuloDaParte, sugerirPontos, validarPonto,
} from "./serie.js";

// Falas SINTETICAS com os mesmos instantes de fim de frase medidos no video de teste
// (35,36 s, 30 fps): "-aberto." 14,06 (proxima palavra em 14,56), "beneficio." 22,68
// (22,96), "judiciario." 28,66 (a proxima comeca no mesmo instante: pausa zero) e
// "branco." 34,94. O texto nao e o do video: so o tempo importa.
const W = (text, start, end) => ({ type: "word", text, start, end });
const PALAVRAS = [
  W("Oi", 0.5, 0.8), W("pessoal,", 0.85, 1.6), W("hoje", 2.0, 2.5), W("vou", 3.0, 3.3),
  W("mostrar", 3.4, 4.2), W("tudo", 5.0, 5.6), W("sobre", 8.0, 8.4), W("isso", 12.0, 12.6),
  W("semi-aberto.", 13.4, 14.06),
  W("Voce,", 14.56, 15.0), W("que", 16.0, 16.3), W("precisa", 18.0, 18.8), W("de", 20.0, 20.2),
  W("ajuda", 21.0, 21.6), W("tem", 22.0, 22.3), W("beneficio.", 22.4, 22.68),
  W("Quem", 22.96, 23.3), W("pede", 25.0, 25.5), W("ao", 26.5, 26.7), W("judiciario.", 27.9, 28.66),
  W("Entao,", 28.66, 29.2), W("fiquem", 30.0, 30.5), W("atentos", 31.5, 32.4), W("ao", 33.0, 33.2),
  W("branco.", 34.2, 34.94),
];
const DUR = 35.36;
const FPS = 30;
const base = { palavras: PALAVRAS, cortes: [], dur: DUR, fps: FPS };

describe("rotuloDaParte", () => {
  it("PARTE n ou PARTE n/N", () => {
    expect(rotuloDaParte(2, 3, "parte")).toBe("PARTE 2");
    expect(rotuloDaParte(2, 3, "parte_de_total")).toBe("PARTE 2/3");
    expect(rotuloDaParte(1, 1, "parte_de_total")).toBe("PARTE 1/1");
    expect(rotuloDaParte(2, 3)).toBe("PARTE 2");               // padrao: sem total
  });
});

describe("partesDaSerie / parteEm", () => {
  it("sem série: uma parte só, o vídeo inteiro", () => {
    const p = partesDaSerie({ serie: undefined, cortes: [], dur: DUR, fps: FPS });
    expect(p).toHaveLength(1);
    expect(p[0]).toMatchObject({ n: 1, ini: 0, fim: DUR });
    expect(p[0].saida).toBeCloseTo(DUR, 3);
  });

  it("com um ponto: duas partes; a duração de saída de cada uma soma a do vídeo", () => {
    const p = partesDaSerie({ serie: { pontos: [14.3] }, cortes: [], dur: DUR, fps: FPS });
    expect(p.map((x) => [x.n, x.ini, x.fim])).toEqual([[1, 0, 14.3], [2, 14.3, DUR]]);
    expect(p[0].saida + p[1].saida).toBeCloseTo(DUR, 3);
  });

  it("a duração de saída desconta o que o corte já tirou", () => {
    const cortes = [[0, 10], [14, 35.36]];
    const p = partesDaSerie({ serie: { pontos: [22.8] }, cortes, dur: DUR, fps: FPS });
    expect(p[0].saida).toBeCloseTo(10 + (22.8 - 14), 3);       // o buraco 10-14 nao conta
    expect(p[1].saida).toBeCloseTo(DUR - 22.8, 3);
  });

  it("pontos fora de ordem ou repetidos são normalizados", () => {
    const p = partesDaSerie({ serie: { pontos: [28.6, 14.3, 14.3] }, cortes: [], dur: DUR, fps: FPS });
    expect(p.map((x) => x.n)).toEqual([1, 2, 3]);
    expect(p[1]).toMatchObject({ ini: 14.3, fim: 28.6 });
  });

  it("parteEm: o ponto pertence à parte de depois; o fim do vídeo à última", () => {
    const s = { pontos: [14.3, 28.6] };
    expect(parteEm(s, 0, DUR)).toBe(1);
    expect(parteEm(s, 14.29, DUR)).toBe(1);
    expect(parteEm(s, 14.3, DUR)).toBe(2);
    expect(parteEm(s, 30, DUR)).toBe(3);
    expect(parteEm(s, DUR, DUR)).toBe(3);
    expect(parteEm(undefined, 10, DUR)).toBe(1);
  });
});

describe("sugerirPontos", () => {
  it("alvo de 15 s: o melhor ponto é o meio da pausa depois de '-aberto.' (~14,3 s), na grade de quadros", () => {
    const s = sugerirPontos({ ...base, alvoSaida: 15 });
    expect(s[0].t).toBeCloseTo(14.3, 1);
    expect(Math.abs(s[0].t * FPS - Math.round(s[0].t * FPS))).toBeLessThan(1e-6);   // quadro exato
    expect(s[0].saidaPrimeira).toBeCloseTo(14.3, 1);
    expect(s[0].saidaResto).toBeCloseTo(DUR - 14.3, 1);
    expect(s[0].fraseAntes).toContain("aberto.");
  });

  it("ordena por distância do alvo na SAÍDA, não na fonte (o corte muda a conta)", () => {
    // sem corte, para 15 s ganha 14,3 s; com 10-14 s cortados, 14,3 s so tem 10,3 s de saida
    // e o ponto de 22,8 s (18,8 s de saida) fica mais perto de 15 s
    const cortes = [[0, 10], [14, DUR]];
    const s = sugerirPontos({ ...base, cortes, alvoSaida: 15 });
    expect(s[0].t).toBeCloseTo(22.8, 1);
    expect(s[0].saidaPrimeira).toBeCloseTo(10 + (22.8 - 14), 1);
  });

  it("pausa zero: o ponto cai exatamente no fim da frase", () => {
    const s = sugerirPontos({ ...base, alvoSaida: 28.6, minimoSaida: 6 });
    const p = s.find((x) => x.fraseAntes.includes("judiciario."));
    expect(p).toBeTruthy();
    expect(p.t).toBeCloseTo(28.66, 1);
  });

  it("respeita o mínimo de saída das duas pontas", () => {
    const s = sugerirPontos({ ...base, alvoSaida: 15, minimoSaida: 8 });
    expect(s.every((x) => x.saidaPrimeira >= 8 && x.saidaResto >= 8)).toBe(true);
    expect(s.some((x) => x.fraseAntes.includes("branco."))).toBe(false);   // sobraria 0,4 s
    expect(s.some((x) => x.fraseAntes.includes("judiciario."))).toBe(false); // sobraria 6,7 s < 8
  });

  it("com pontos já criados, só sugere dentro da última parte e conta a partir dela", () => {
    const s = sugerirPontos({ ...base, pontos: [14.3], alvoSaida: 8, minimoSaida: 6 });
    expect(s.length).toBeGreaterThan(0);
    expect(s.every((x) => x.t > 14.3)).toBe(true);
    expect(s[0].saidaPrimeira).toBeCloseTo(s[0].t - 14.3, 1);               // so a parte nova
  });

  it("sem transcrição não há sugestão (sobra só 'No cursor')", () => {
    expect(sugerirPontos({ ...base, palavras: [], alvoSaida: 15 })).toEqual([]);
    expect(sugerirPontos({ ...base, palavras: undefined, alvoSaida: 15 })).toEqual([]);
  });

  it("devolve no máximo `max` sugestões, sem repetir o mesmo ponto", () => {
    const s = sugerirPontos({ ...base, alvoSaida: 15, minimoSaida: 1, max: 2 });
    expect(s).toHaveLength(2);
    expect(new Set(s.map((x) => x.t)).size).toBe(2);
  });

  it("padrões: alvo de 60 s e mínimo de 6 s", () => {
    expect(ALVO_PADRAO_S).toBe(60);
    expect(MINIMO_SAIDA_S).toBe(6);
  });
});

describe("validarPonto", () => {
  const v = (extra) => validarPonto({ ...base, pontos: [], minimoSaida: 6, ...extra });

  it("ponto bom: ok, e já devolvido na grade de quadros", () => {
    const r = v({ t: 14.31 });
    expect(r.ok).toBe(true);
    expect(r.ponto).toBeCloseTo(14.3, 1);
  });

  it("no meio de uma palavra: recusado, com o motivo", () => {
    const r = v({ t: 13.8 });                                   // dentro de "semi-aberto." (13,4-14,06)
    expect(r.ok).toBe(false);
    expect(r.motivo).toMatch(/palavra/i);
  });

  it("uma parte ficaria menor que o mínimo: recusado, diz qual parte e quanto", () => {
    const r = v({ t: 33.5 });                                   // entre "ao" e "branco.": a parte 2 teria 1,86 s
    expect(r.ok).toBe(false);
    expect(r.motivo).toMatch(/parte 2/i);
    expect(r.motivo).toMatch(/1,9/);
  });

  it("perto demais de outro ponto: recusado", () => {
    const r = v({ pontos: [14.3], t: 18.0 });                   // a parte 2 teria 3,7 s
    expect(r.ok).toBe(false);
    expect(r.motivo).toMatch(/parte 2/i);
  });

  it("parte sem nenhum trecho mantido: recusado", () => {
    const r = v({ cortes: [[0, 10]], t: 20, minimoSaida: 1 });  // 10-35,36 foi cortado: a parte 2 ficaria vazia
    expect(r.ok).toBe(false);
    expect(r.motivo).toMatch(/nenhum trecho|vazia|sem/i);
  });

  it("fora do vídeo ou nas pontas: recusado", () => {
    expect(v({ t: 0 }).ok).toBe(false);
    expect(v({ t: DUR }).ok).toBe(false);
    expect(v({ t: -3 }).ok).toBe(false);
    expect(v({ t: NaN }).ok).toBe(false);
  });

  it("pausa zero: o quadro mais próximo entra uns ms na palavra vizinha e é aceito (meio quadro de folga)", () => {
    const r = v({ t: 28.66 });                                  // "judiciario." termina onde "Entao," começa
    expect(r.ok).toBe(true);
    expect(r.ponto).toBeCloseTo(28.6667, 3);
    expect(v({ t: 28.7 }).ok).toBe(false);                      // 40 ms dentro de "Entao,": isso e meio da palavra
  });

  it("sem transcrição: não acusa palavra (só vale o resto)", () => {
    expect(v({ palavras: [], t: 14.31 }).ok).toBe(true);
  });
});

describe("adicionarPonto / removerPonto (puros)", () => {
  it("adiciona ordenado, sem duplicar e sem mexer na série original", () => {
    const s0 = { pontos: [28.6], selo: { formato: "parte", continua: true } };
    const s1 = adicionarPonto(s0, 14.3);
    expect(s1.pontos).toEqual([14.3, 28.6]);
    expect(adicionarPonto(s1, 14.3).pontos).toEqual([14.3, 28.6]);
    expect(s0.pontos).toEqual([28.6]);
    expect(s1.selo).toEqual({ formato: "parte", continua: true });          // o resto da serie fica
  });

  it("de uma série vazia nasce uma com selo padrão", () => {
    const s = adicionarPonto(undefined, 14.3);
    expect(s.pontos).toEqual([14.3]);
    expect(s.selo).toEqual({ formato: "parte", continua: true });
  });

  it("juntar a parte n com a seguinte tira o ponto; sem pontos a série some", () => {
    const s = { pontos: [14.3, 28.6], selo: { formato: "parte", continua: true } };
    expect(removerPonto(s, 1).pontos).toEqual([28.6]);                       // junta 1 e 2
    expect(removerPonto(s, 2).pontos).toEqual([14.3]);                       // junta 2 e 3
    expect(removerPonto({ pontos: [14.3], selo: {} }, 1)).toEqual({});       // volta a ser projeto sem serie
    expect(removerPonto(s, 9).pontos).toEqual([14.3, 28.6]);                 // parte inexistente: nada
  });
});

describe("serie malformada vinda do project.json", () => {
  it("pontos que não são lista não derrubam: viram série vazia", () => {
    for (const pontos of ["14.3", { length: 2 }, null, 7]) {
      const p = partesDaSerie({ serie: { pontos }, cortes: [], dur: DUR });
      expect(p).toHaveLength(1);
    }
  });
});

describe("sugerirPontos com cortes e removerPonto com duracao", () => {
  it("frase inteiramente cortada não vira sugestão", () => {
    // 12-23 s cortado: a frase de "semi-aberto." (14,06) e "beneficio." (22,68) some do arquivo final
    const s = sugerirPontos({ ...base, cortes: [[0, 12], [23, DUR]], alvoSaida: 15, minimoSaida: 1 });
    // fraseAntes inclui as 5 palavras anteriores, entao o que vale e o INSTANTE: nenhum ponto na pausa das frases cortadas
    expect(s.some((x) => Math.abs(x.t - 14.3) < 0.2 || Math.abs(x.t - 22.8) < 0.2)).toBe(false);
    expect(s.length).toBeGreaterThan(0);
  });

  it("não repete sugestões que dão o mesmo resultado no arquivo final", () => {
    const s = sugerirPontos({ ...base, alvoSaida: 15, minimoSaida: 1, max: 10 });
    const chaves = s.map((x) => `${x.saidaPrimeira.toFixed(2)}|${x.saidaResto.toFixed(2)}`);
    expect(new Set(chaves).size).toBe(chaves.length);
  });

  it("removerPonto com dur ignora ponto fora do vídeo: o n da tela é o das partes", () => {
    const s = { pontos: [14.3, 99], selo: { formato: "parte", continua: true } };   // 99 > duração
    expect(removerPonto(s, 1, DUR).pontos).toEqual([99]);       // tira o 14,3 (a parte 1 da tela)
    expect(removerPonto(s, 2, DUR)).toBe(s);                    // só há 2 partes: não existe a 2ª fronteira
  });
});

// ---- paridade com backend/selos.py: os MESMOS casos (casos/serie.json) ----
import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const CASOS_SERIE = JSON.parse(readFileSync(
  resolve(dirname(fileURLToPath(import.meta.url)), "../../casos/serie.json"), "utf-8"));

describe("partesDaSerie: casos compartilhados com o Python", () => {
  for (const c of CASOS_SERIE.partes) {
    it(c.nome, () => {
      const got = partesDaSerie({ serie: c.serie, cortes: c.cortes, dur: c.dur })
        .map((p) => [p.n, p.ini, p.fim, p.saida]);
      expect(got).toHaveLength(c.partes.length);
      got.forEach((linha, i) => linha.forEach((v, j) => expect(v).toBeCloseTo(c.partes[i][j], 5)));
    });
  }
});
