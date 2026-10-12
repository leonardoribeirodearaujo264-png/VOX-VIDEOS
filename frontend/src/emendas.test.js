// Cortes invisíveis em JS, contra os MESMOS casos do Python (casos/emendas.json).
import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";
import { ajustar, INTENSIDADES, parametros, terminaFrase } from "./emendas.js";

const aqui = dirname(fileURLToPath(import.meta.url));
const DADOS = JSON.parse(readFileSync(resolve(aqui, "../../casos/emendas.json"), "utf-8"));

describe("casos compartilhados com o Python", () => {
  for (const c of DADOS.casos) {
    it(c.nome, () => {
      const r = ajustar(c.blocos, c.palavras, c.duracao, c.margem, c.pausa_frase, c.fim_frase);
      expect(r).toEqual(c.esperado);
    });
  }
  it("as intensidades são as mesmas do Python", () => {
    expect(INTENSIDADES).toEqual(DADOS.intensidades);
  });
});

describe("parametros", () => {
  it("desconhecida vira normal; maiúsculas valem", () => {
    expect(parametros(null)).toEqual(INTENSIDADES.normal);
    expect(parametros("AGRESSIVA").silencio_minimo).toBe(0.45);
  });
  it("fim de frase", () => {
    expect(terminaFrase("regime.")).toBe(true);
    expect(terminaFrase("regime,")).toBe(false);
  });
});
