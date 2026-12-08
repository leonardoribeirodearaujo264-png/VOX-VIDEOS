import { describe, expect, it } from "vitest";
import { alvoEmSegundos, opcoesDoDialogo } from "./dialogoParte.js";

const W = (text, start, end) => ({ type: "word", text, start, end });
const PALAVRAS = [
  W("Oi", 0.5, 0.8), W("hoje", 2.0, 2.5), W("vou", 3.0, 3.3), W("mostrar", 3.4, 4.2), W("tudo", 5.0, 5.6),
  W("isso", 12.0, 12.6), W("semi-aberto.", 13.4, 14.06),
  W("Voce,", 14.56, 15.0), W("precisa", 18.0, 18.8), W("de", 20.0, 20.2), W("ajuda", 21.0, 21.6), W("beneficio.", 22.4, 22.68),
  W("Quem", 22.96, 23.3), W("pede", 25.0, 25.5), W("judiciario.", 27.9, 28.66),
  W("Entao,", 28.66, 29.2), W("fiquem", 30.0, 30.5), W("atentos", 31.5, 32.4), W("branco.", 34.2, 34.94),
];
const proj = (extra = {}) => ({ video: { duracao: 35.36, fps: 30 }, cortes: [], ...extra });
const op = (extra = {}, p = proj()) => opcoesDoDialogo({ projeto: p, palavras: PALAVRAS, tempoAtual: 14.31, ...extra });

describe("alvoEmSegundos", () => {
  it("30/60/90 são segundos; metade é metade do que resta; inválido cai no padrão", () => {
    expect(alvoEmSegundos("30", 100)).toBe(30);
    expect(alvoEmSegundos("90", 100)).toBe(90);
    expect(alvoEmSegundos("metade", 35.36)).toBeCloseTo(17.68, 2);
    expect(alvoEmSegundos("xx", 100)).toBe(60);
  });
});

describe("opcoesDoDialogo", () => {
  it("sem série: parte 2 vai nascer; sugestões dentro do vídeo inteiro", () => {
    const o = op({ alvoId: "30" });
    expect(o.n).toBe(2);
    expect(o.partes).toHaveLength(1);
    expect(o.cabe).toBe(true);
    expect(o.sugestoes.length).toBeGreaterThan(0);
    expect(o.sugestoes[0]).toMatchObject({ saidaAntes: expect.any(Number), saidaDepois: expect.any(Number) });
    expect(o.sugestoes[0].saidaAntes + o.sugestoes[0].saidaDepois).toBeCloseTo(35.36, 1);
  });

  it("o alvo muda a ordem: 'metade' (17,7 s) prefere ~14,3 s; 30 s prefere ~28,7 s", () => {
    expect(op({ alvoId: "metade" }).sugestoes[0].t).toBeCloseTo(14.3, 1);
    expect(op({ alvoId: "30" }).sugestoes[0].t).toBeCloseTo(28.66, 1);
  });

  it("com uma série já criada, a parte 3 nasce e as sugestões ficam depois do último ponto", () => {
    const o = op({ alvoId: "metade" }, proj({ serie: { pontos: [14.3] } }));
    expect(o.n).toBe(3);
    expect(o.partes).toHaveLength(2);
    expect(o.sugestoes.every((s) => s.t > 14.3)).toBe(true);
    expect(o.ultimaSaida).toBeCloseTo(35.36 - 14.3, 2);
  });

  it("cursor válido devolve o ponto na grade; no meio de palavra devolve o motivo", () => {
    expect(op({ tempoAtual: 14.31 }).cursor).toMatchObject({ ok: true });
    const ruim = op({ tempoAtual: 13.8 }).cursor;
    expect(ruim.ok).toBe(false);
    expect(ruim.motivo).toMatch(/palavra/i);
  });

  it("não cabe outra parte quando o que resta é menor que 2 mínimos", () => {
    expect(op({}, proj({ serie: { pontos: [25] } })).cabe).toBe(false);   // sobram 10,36 s < 12
  });

  it("sem transcrição: sem sugestão, mas o cursor ainda vale", () => {
    const o = opcoesDoDialogo({ projeto: proj(), palavras: [], tempoAtual: 14.3 });
    expect(o.semTranscricao).toBe(true);
    expect(o.sugestoes).toEqual([]);
    expect(o.cursor.ok).toBe(true);
  });

  it("projeto sem duração: nada a oferecer, sem quebrar", () => {
    const o = opcoesDoDialogo({ projeto: { video: {} }, palavras: [], tempoAtual: 0 });
    expect(o.cabe).toBe(false);
    expect(o.cursor).toBeNull();
  });
});

describe("cursor numa parte anterior", () => {
  it("com uma série, o cursor antes do último ponto é recusado com o motivo", () => {
    const o = op({ tempoAtual: 10 }, proj({ serie: { pontos: [14.3] } }));
    expect(o.cursor.ok).toBe(false);
    expect(o.cursor.motivo).toMatch(/parte anterior/);
    expect(op({ tempoAtual: 22.8 }, proj({ serie: { pontos: [14.3] } })).cursor.ok).toBe(true);
  });
});
