import { describe, expect, it } from "vitest";
import {
  ESPERA_RENDER_MS, ESPERA_ROSTO_MS, MAX_ROSTO_TENTATIVAS, avisoDosSelos, proximaConsulta, selosNaTela, tempoNoSelo,
} from "./previaDosSelos.js";

const S = (id, t0, t1, estado = "ok", extra = {}) => ({ id, t0, t1, estado, arquivo: estado === "ok" ? `${id}.webm` : null, ...extra });

describe("proximaConsulta", () => {
  it("pergunta de novo enquanto algum selo renderiza; para quando todos estão prontos", () => {
    expect(proximaConsulta({ selos: [S("a", 0, 3), S("b", 14, 17, "fila")] })).toBe(ESPERA_RENDER_MS);
    expect(proximaConsulta({ selos: [S("a", 0, 3, "renderizando")] })).toBe(ESPERA_RENDER_MS);
    expect(proximaConsulta({ selos: [S("a", 0, 3), S("b", 14, 17)] })).toBeNull();
  });

  it("falha e indisponível não repetem a pergunta", () => {
    expect(proximaConsulta({ selos: [S("a", 0, 3, "falhou"), S("b", 1, 2, "indisponivel")] })).toBeNull();
  });

  it("trilha de rosto pendente: volta algumas vezes (a posição pode mudar) e depois desiste", () => {
    const r = { selos: [S("a", 0, 3)], rosto_pendente: true };
    expect(proximaConsulta(r, 0)).toBe(ESPERA_ROSTO_MS);
    expect(proximaConsulta(r, MAX_ROSTO_TENTATIVAS - 1)).toBe(ESPERA_ROSTO_MS);
    expect(proximaConsulta(r, MAX_ROSTO_TENTATIVAS)).toBeNull();
  });

  it("sem selos (projeto sem série) ou sem resposta: nada a perguntar", () => {
    expect(proximaConsulta({ selos: [], rosto_pendente: true })).toBeNull();
    expect(proximaConsulta(null)).toBeNull();
  });
});

describe("selosNaTela", () => {
  const lista = [S("p1", 0, 3), S("c1", 11.8, 14.3), S("p2", 14.3, 17.3), S("p3", 28, 31, "fila")];
  it("só os prontos cuja janela contém o instante", () => {
    expect(selosNaTela(lista, 1).map((s) => s.id)).toEqual(["p1"]);
    expect(selosNaTela(lista, 5)).toEqual([]);
    expect(selosNaTela(lista, 29)).toEqual([]);                       // na fila: ainda não tem o que desenhar
  });
  it("começa em t0 e acaba antes de t1: na emenda entre partes só o PARTE n aparece", () => {
    expect(selosNaTela(lista, 0).map((s) => s.id)).toEqual(["p1"]);
    expect(selosNaTela(lista, 3)).toEqual([]);
    expect(selosNaTela(lista, 14.29).map((s) => s.id)).toEqual(["c1"]);
    expect(selosNaTela(lista, 14.3).map((s) => s.id)).toEqual(["p2"]);
  });
  it("lista ausente não quebra", () => {
    expect(selosNaTela(undefined, 1)).toEqual([]);
  });
});

describe("tempoNoSelo", () => {
  it("sem cortes é a diferença simples", () => {
    expect(tempoNoSelo(S("p2", 14.3, 17.3), 15.8, [], 35.36)).toBeCloseTo(1.5);
  });

  it("com um buraco no meio do selo conta só o que sobrou (a saída pula o corte, como o export)", () => {
    const cortes = [[0, 1.5], [3.5, 35.36]];                          // buraco de 2 s dentro da janela 0-5
    expect(tempoNoSelo(S("p1", 0, 5), 4, cortes, 35.36)).toBeCloseTo(2.0);   // 1,5 s + 0,5 s depois do buraco
    expect(tempoNoSelo(S("p1", 0, 5), 1, cortes, 35.36)).toBeCloseTo(1.0);
  });

  it("cursor dentro de um corte: cai na diferença simples, nunca negativo", () => {
    const cortes = [[0, 1.5], [3.5, 35.36]];
    expect(tempoNoSelo(S("p1", 0, 5), 2.5, cortes, 35.36)).toBeCloseTo(2.5);
    expect(tempoNoSelo(S("p1", 2, 5), 1, [], 35.36)).toBe(0);
  });
});

describe("avisoDosSelos", () => {
  it("vazio quando tudo certo; diz o motivo quando algum não pôde ser desenhado", () => {
    expect(avisoDosSelos([S("a", 0, 3)])).toBe("");
    expect(avisoDosSelos([S("a", 0, 3, "falhou", { erro: "chrome caiu" })])).toBe("Selo da série fora da prévia: chrome caiu");
    expect(avisoDosSelos([S("a", 0, 3, "indisponivel")])).toBe("Selo da série fora da prévia: o Remotion não está instalado");
    expect(avisoDosSelos(undefined)).toBe("");
  });
});
