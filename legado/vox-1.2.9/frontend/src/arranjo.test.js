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
        legenda: c.legenda, ocupadas: c.ocupadas, cobrir: !!c.cobrir });
      for (const [k, v] of Object.entries(c.espera)) {
        if (typeof v === "number") expect(Math.abs(r[k] - v), k).toBeLessThan(0.02);
        else expect(r[k], k).toBe(v);
      }
      if (r.modo === "livre" || r.modo === "reduzido") {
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

  it("semRosto (camada atras da pessoa): o rosto nao conta como ocupado, a legenda sim", () => {
    const rosto = [0.30, 0.28, 0.40, 0.26];
    const legenda = [0.06, 0.68, 0.88, 0.12];
    let r = encaixar(0.2, 0.1, { tela: [1080, 1920], rosto, legenda, preferido: [0.5, 0.40], semRosto: true });
    expect([r.x, r.y, r.regiao, r.modo]).toEqual([0.5, 0.40, "preferido", "livre"]);
    r = encaixar(0.2, 0.1, { tela: [1080, 1920], rosto, legenda, preferido: [0.5, 0.72], semRosto: true });
    expect(r.regiao).not.toBe("preferido");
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

describe("tela dividida (casos/divisao.json)", async () => {
  const D = await import("./divisao.js");
  const CD = JSON.parse(readFileSync(resolve(aqui, "../../casos/divisao.json"), "utf-8")).casos;
  for (const c of CD) {
    it(c.nome, () => {
      const p = c.pessoa || null;               // casos antigos nao tem o campo: pessoa embaixo
      if (c.h_elemento != null) { expect(D.alturaPara(c.h_elemento, p)).toBe(c.espera.altura); return; }
      const e = D.enquadramento(c.altura, c.rosto, p);
      expect(e).toEqual(c.espera.enquadramento);
      expect(D.rostoNaTela(c.rosto, c.altura, e, p)).toEqual(c.espera.rosto_na_tela);
      expect(D.yPctLegenda(c.altura, c.rosto, e, p)).toBe(c.espera.y_pct_legenda);
      expect(D.centroElemento(c.altura, p)).toEqual(c.espera.centro_elemento);
      if (c.espera.caixa_elemento) expect(D.caixaElemento(c.altura, p)).toEqual(c.espera.caixa_elemento);
    });
  }
  it("nada cabe na frente: tela dividida, nunca sem_espaco", () => {
    const r = encaixar(0.9, 0.26, { tela: [1080, 1920], rosto: [0.08, 0.08, 0.84, 0.55], legenda: [0.06, 0.66, 0.88, 0.14] });
    expect([r.modo, r.altura, r.x, r.y]).toEqual(["tela_dividida", 0.36, 0.5, 0.18]);
    expect(encaixar(0.9, 0.26, { tela: [1080, 1920], rosto: [0.3, 0.28, 0.4, 0.26], cobrir: true }).modo).toBe("cobrir");
  });
});
