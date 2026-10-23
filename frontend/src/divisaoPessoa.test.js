import { describe, expect, it } from "vitest";
import { encaixar } from "./arranjo.js";
import { enquadramento, estiloPessoa, ehCima, caixaElemento } from "./divisao.js";

const ROSTO_MEIO = [0.30, 0.28, 0.40, 0.26];

describe("tela dividida com a pessoa em cima (gemeo de motor/divisao.py e arranjo.py)", () => {
  it("encaixar com pessoa 'cima' força a divisão: mesmos números do Python", () => {
    const r = encaixar(0.5, 0.12, { tela: [1080, 1920], rosto: ROSTO_MEIO, pessoa: "cima" });
    // valores gerados por motor/arranjo.py: encaixar(0.5, 0.12, tela=(1080,1920), rosto=[.30,.28,.40,.26], pessoa="cima")
    expect(r).toMatchObject({ x: 0.5, y: 0.74, escala: 1, modo: "tela_dividida", regiao: "faixa_de_baixo", altura: 0.37, pessoa: "cima" });
  });

  it("sem pedir, o mesmo card cabe acima da cabeça e o resultado não tem a chave pessoa", () => {
    const r = encaixar(0.5, 0.12, { tela: [1080, 1920], rosto: ROSTO_MEIO });
    expect(["livre", "reduzido"]).toContain(r.modo);
    expect("pessoa" in r).toBe(false);
  });

  it("cobrir e forçar ganham do pedido; outros valores de pessoa não mudam nada", () => {
    expect(encaixar(0.5, 0.12, { tela: [1080, 1920], rosto: ROSTO_MEIO, cobrir: true, pessoa: "cima" }).modo).toBe("cobrir");
    expect(encaixar(0.5, 0.12, { tela: [1080, 1920], rosto: ROSTO_MEIO, forcar: true, preferido: [0.5, 0.2], pessoa: "cima" }).modo).toBe("forcado");
    const base = encaixar(0.5, 0.12, { tela: [1080, 1920], rosto: ROSTO_MEIO });
    for (const v of [null, "baixo", "CIMA", true]) {
      expect(encaixar(0.5, 0.12, { tela: [1080, 1920], rosto: ROSTO_MEIO, pessoa: v })).toEqual(base);
    }
  });

  it("estiloPessoa: embaixo a janela desce para y = altura; em cima ela sobe para y = 0", () => {
    const baixo = estiloPessoa(enquadramento(0.40, [0.3, 0.2, 0.4, 0.3]));
    const cima = estiloPessoa(enquadramento(0.40, [0.3, 0.2, 0.4, 0.3], "cima"));
    const oyB = enquadramento(0.40, [0.3, 0.2, 0.4, 0.3]).oy, oyC = enquadramento(0.40, [0.3, 0.2, 0.4, 0.3], "cima").oy;
    expect(baixo.transform).toBe(`translateY(${((0.40 - oyB) * 100).toFixed(3)}%)`);
    expect(cima.transform).toBe(`translateY(${((0 - oyC) * 100).toFixed(3)}%)`);
    expect(cima.clipPath).toContain("inset(");
    expect(estiloPessoa({ hb: 0 })).toEqual({ opacity: 0 });
  });

  it("só a string exata 'cima' é pessoa em cima; o card respeita a área segura", () => {
    expect(ehCima("cima")).toBe(true);
    for (const v of ["CIMA", "baixo", null, undefined, true, 1]) expect(ehCima(v)).toBe(false);
    const [, y, , h] = caixaElemento(0.40, "cima");
    expect(y + h).toBeLessThanOrEqual(0.80 + 1e-9);
    expect(y).toBeGreaterThanOrEqual(0.60);
  });
});
