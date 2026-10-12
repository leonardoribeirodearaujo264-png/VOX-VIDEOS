import { describe, expect, it } from "vitest";
import { anotar, MEMORIA, precisaBuscar } from "./relogio.js";

describe("relogio: o video manda, o estado so acompanha", () => {
  it("tempo que o proprio video reportou nao vira busca (era o preview travando)", () => {
    // o video anda: reporta 3.20, 3.29, 3.35; o estado React chega com 3.20
    // atrasado enquanto o video ja esta em 3.47
    let rep = [];
    for (const t of [3.2, 3.29, 3.35]) rep = anotar(rep, t);
    expect(precisaBuscar(3.2, 3.47, rep)).toBe(false);
    expect(precisaBuscar(3.35, 3.47, rep)).toBe(false);
  });

  it("tempo pedido de fora (timeline, seta, chat) busca", () => {
    let rep = anotar([], 3.2);
    expect(precisaBuscar(10.0, 3.47, rep)).toBe(true);
    expect(precisaBuscar(0, 3.47, rep)).toBe(true);
  });

  it("ja esta la: nao busca (meio quadro de tolerancia)", () => {
    expect(precisaBuscar(3.47, 3.475, [])).toBe(false);
    expect(precisaBuscar(3.47, 3.52, [])).toBe(true);
  });

  it("a memoria e curta e nao cresce", () => {
    let rep = [];
    for (let i = 0; i < 100; i++) rep = anotar(rep, i * 0.25);
    expect(rep.length).toBe(MEMORIA);
    // o mais antigo saiu: pedir por ele agora e uma busca de verdade
    expect(precisaBuscar(0, 24.75, rep)).toBe(true);
    expect(precisaBuscar(24.75, 24.75, rep)).toBe(false);
  });

  it("entrada invalida nunca busca", () => {
    expect(precisaBuscar(null, 1, [])).toBe(false);
    expect(precisaBuscar(NaN, 1, [])).toBe(false);
  });
});
