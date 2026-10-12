import { describe, expect, it } from "vitest";
import { COBERTURA_MINIMA, decidirRecorte, QUADROS_DECISAO } from "./segmentacao.js";

/** A GPU que "carrega" mas devolve mascara vazia em todo quadro deixava o
 *  preview preto com so o cenario (prints de 12/10/2026). A decisao e pura. */
describe("decidirRecorte: mascara vazia nao pode virar preview preto", () => {
  const vazios = (n) => Array.from({ length: n }, () => 0);

  it("espera ate ver quadros suficientes", () => {
    expect(decidirRecorte([], "GPU")).toBe("esperar");
    expect(decidirRecorte(vazios(QUADROS_DECISAO - 1), "GPU")).toBe("esperar");
  });

  it("tudo vazio na GPU: tenta a CPU", () => {
    expect(decidirRecorte(vazios(QUADROS_DECISAO), "GPU")).toBe("cpu");
  });

  it("tudo vazio tambem na CPU: mostra o video sem recorte, com aviso", () => {
    expect(decidirRecorte(vazios(QUADROS_DECISAO), "CPU")).toBe("sem_pessoa");
  });

  it("basta UM quadro com pessoa para o recorte valer", () => {
    const h = vazios(QUADROS_DECISAO);
    h[7] = COBERTURA_MINIMA;
    expect(decidirRecorte(h, "GPU")).toBe("ok");
  });

  it("uma pessoa de verdade cobre bem mais que o minimo", () => {
    expect(decidirRecorte(Array.from({ length: QUADROS_DECISAO }, () => 0.3), "GPU")).toBe("ok");
  });
});
