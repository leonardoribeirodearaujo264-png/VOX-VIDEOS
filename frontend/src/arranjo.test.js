// Layout inteligente em JS, contra os MESMOS casos do Python (casos/arranjo.json).
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, resolve } from "node:path";
import { describe, expect, it } from "vitest";
import { caixaEm, caixaLegenda, cobreRosto, cruza, encaixar, formatoDe,
  ROSTO_SUPOSTO, SEGURA_BASE, SEGURA_TOPO, uniao } from "./arranjo.js";

const aqui = dirname(fileURLToPath(import.meta.url));
const CASOS = JSON.parse(readFileSync(resolve(aqui, "../../casos/arranjo.json"), "utf-8")).casos;

describe("casos compartilhados com o Python", () => {
  for (const c of CASOS) {
    it(c.nome, () => {
      const r = encaixar(c.quer[0], c.quer[1], { tela: c.tela, rosto: c.rosto,
        legenda: c.legenda, ocupadas: c.ocupadas });
      for (const [k, v] of Object.entries(c.espera)) {
        if (typeof v === "number") expect(Math.abs(r[k] - v), k).toBeLessThan(0.02);
        else expect(r[k], k).toBe(v);
      }
      if (r.modo !== "sem_espaco") {
        const w = c.quer[0] * r.escala, h = c.quer[1] * r.escala;
        const caixa = [r.x - w / 2, r.y - h / 2, w, h];
        expect(cobreRosto(caixa, c.rosto || ROSTO_SUPOSTO)).toBe(false);
        if (c.legenda) expect(cruza(caixa, c.legenda)).toBe(false);
        for (const o of c.ocupadas) expect(cruza(caixa, o)).toBe(false);
        const fmt = formatoDe(...c.tela);
        expect(caixa[1]).toBeGreaterThanOrEqual(SEGURA_TOPO[fmt] - 1e-6);
        expect(caixa[1] + caixa[3]).toBeLessThanOrEqual(1 - SEGURA_BASE[fmt] + 1e-6);
      }
    });
  }
});

describe("preferido, legenda e trilha", () => {
  it("preferido vale quando livre, move quando tapa o rosto, forcado fica", () => {
    const rosto = [0.30, 0.28, 0.40, 0.26];
    let r = encaixar(0.2, 0.1, { tela: [1080, 1920], rosto, preferido: [0.5, 0.15] });
    expect([r.x, r.y, r.regiao]).toEqual([0.5, 0.15, "preferido"]);
    r = encaixar(0.2, 0.1, { tela: [1080, 1920], rosto, preferido: [0.5, 0.40] });
    expect(r.regiao).not.toBe("preferido");
    r = encaixar(0.2, 0.1, { tela: [1080, 1920], rosto, preferido: [0.5, 0.40], forcar: true });
    expect(r.modo).toBe("forcado");
  });

  it("caixa da legenda", () => {
    const c = caixaLegenda({ tamanho: 82, y_pct: 73, margem_lateral_pct: 6.3 }, [1080, 1920]);
    expect(c[0]).toBeCloseTo(0.063, 3);
    expect(c[1] + c[3]).toBeCloseTo(0.73, 3);
  });

  it("caixaEm interpola e uniao cobre o intervalo", () => {
    const a = [0.3, 0.3, 0.4, 0.3], b = [0.5, 0.3, 0.4, 0.3];
    const t = { amostras_por_s: 5, caixas: [a, b, b, b] };
    expect(caixaEm(t, 0.1)[0]).toBeCloseTo(0.4, 4);
    expect(uniao(t, 0, 0.6, 0)).toEqual([0.3, 0.3, 0.6, 0.3]);
    expect(caixaEm(null, 1)).toBeNull();
  });
});
