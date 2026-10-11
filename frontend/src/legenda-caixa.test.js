import { describe, expect, it } from "vitest";
import { caixaLegenda, presetDaCaixa } from "./legenda.js";

/** A legenda como camada: a caixa sai do preset e volta para o preset sem
 *  perder nada -- e a mesma conta das margens do ASS. */
const preset = { margem_lateral_pct: 6.3, y_pct: 73, desloc_x_pct: 0, tamanho: 60, contorno_px: 3 };

describe("caixaLegenda", () => {
  it("largura = tela menos as margens; base do bloco em y_pct", () => {
    const c = caixaLegenda(preset, 1080, 1920, 1);
    expect(c.w).toBeCloseTo(1 - 0.126, 6);
    expect(c.x).toBeCloseTo(0.5, 6);
    expect(c.h).toBeCloseTo((60 * 1.18 + 6) / 1920, 6);
    expect(c.y + c.h / 2).toBeCloseTo(0.73, 6);
  });
  it("desloc_x_pct desloca o centro; duas linhas dobram a altura do texto", () => {
    const c = caixaLegenda({ ...preset, desloc_x_pct: 4 }, 1080, 1920, 2);
    expect(c.x).toBeCloseTo(0.54, 6);
    expect(c.h).toBeCloseTo((2 * 60 * 1.18 + 6) / 1920, 6);
  });
});

describe("presetDaCaixa", () => {
  it("ida e volta: a caixa do preset devolve o mesmo preset", () => {
    const c = caixaLegenda(preset, 1080, 1920, 1);
    const p = presetDaCaixa(c, preset, 1080, 1920, 1);
    expect(p.y_pct).toBeCloseTo(73, 2);
    expect(p.desloc_x_pct).toBeCloseTo(0, 2);
    expect(p.tamanho).toBeUndefined();          // nao mudou: nao escreve
    expect(p.margem_lateral_pct).toBeUndefined();
  });
  it("mover muda y_pct e desloc_x_pct; a altura muda o tamanho da letra; a largura, as margens", () => {
    const c = caixaLegenda(preset, 1080, 1920, 1);
    const p = presetDaCaixa({ ...c, x: 0.53, y: c.y + 0.1 }, preset, 1080, 1920, 1);
    expect(p.desloc_x_pct).toBeCloseTo(3, 2);
    expect(p.y_pct).toBeCloseTo(83, 2);
    const q = presetDaCaixa({ ...c, h: c.h * 1.5 }, preset, 1080, 1920, 1);
    expect(q.tamanho).toBeGreaterThan(80);
    const r = presetDaCaixa({ ...c, w: 0.6 }, preset, 1080, 1920, 1);
    expect(r.margem_lateral_pct).toBeCloseTo(20, 2);
  });
  it("respeita os limites do ASS: desloc ate a margem, y entre 8 e 92, tamanho 30..200", () => {
    const c = caixaLegenda(preset, 1080, 1920, 1);
    const p = presetDaCaixa({ ...c, x: 0.9, y: 0.99 }, preset, 1080, 1920, 1);
    expect(p.desloc_x_pct).toBe(6.3);
    expect(p.y_pct).toBe(92);
    const q = presetDaCaixa({ ...c, h: 0.9 }, preset, 1080, 1920, 1);
    expect(q.tamanho).toBe(200);
  });
});
