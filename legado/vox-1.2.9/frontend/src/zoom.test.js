import { describe, expect, it } from "vitest";
import { blocosAlternados, estadoZoom, estiloZoom, TREMOR_AMPL } from "./zoom.js";

/** Gemeo de motor.expressao_zoom / expressoes_tremor / janelas_pb: as mesmas
 *  contas, no tempo da saida. Os numeros aqui sao os da expressao do
 *  zoompan que o render usa. */
const projeto = (auto, cortes = []) => ({
  video: { duracao: 20, fps: 30 }, cortes,
  auto: { zoom_dinamico: true, zoom_intensidade: 1.06,
    zoom_trechos: [{ t0: 4, t1: 6, intensidade: 1.15, tremor: true }, { t0: 10, t1: 12, intensidade: 1.1 }],
    pb_trechos: [[8, 10]], ...auto },
});

describe("estadoZoom", () => {
  it("zoom global cresce ate a intensidade no fim da saida", () => {
    const p = projeto({ zoom_trechos: [], pb_trechos: [] });
    expect(estadoZoom(p, 0).z).toBeCloseTo(1, 6);
    expect(estadoZoom(p, 10).z).toBeCloseTo(1.03, 6);
    expect(estadoZoom(p, 20).z).toBeCloseTo(1.06, 6);
  });
  it("zoom por trecho entra com rampa de 0,5 s e soma ao global", () => {
    const p = projeto({});
    // em 4,25 s: global 0.06*4.25/20 + trecho 0.15*0.5
    expect(estadoZoom(p, 4.25).z).toBeCloseTo(1 + 0.06 * 4.25 / 20 + 0.15 * 0.5, 6);
    expect(estadoZoom(p, 5.5).z).toBeCloseTo(1 + 0.06 * 5.5 / 20 + 0.15, 6);
    expect(estadoZoom(p, 7).z).toBeCloseTo(1 + 0.06 * 7 / 20, 6);
  });
  it("tremor so no trecho marcado, com a amplitude e as frequencias do render", () => {
    const p = projeto({});
    const s = estadoZoom(p, 5);
    expect(Math.abs(s.dx)).toBeLessThanOrEqual(TREMOR_AMPL + 1e-9);
    expect(s.dx).toBeCloseTo(TREMOR_AMPL * Math.sin(5 * 41), 9);
    expect(s.dy).toBeCloseTo(TREMOR_AMPL * Math.cos(5 * 29), 9);
    expect(estadoZoom(p, 11).dx).toBe(0);
  });
  it("preto e branco so dentro do trecho", () => {
    const p = projeto({});
    expect(estadoZoom(p, 9).pb).toBe(true);
    expect(estadoZoom(p, 7.9).pb).toBe(false);
  });
  it("com cortes o tempo e o da saida", () => {
    // mantido so [2, 20]: 4 s da fonte = 2 s da saida
    const p = projeto({ zoom_trechos: [], pb_trechos: [] }, [{ id: "c", inicio: 2, fim: 20, ativo: true }]);
    expect(estadoZoom(p, 4).z).toBeCloseTo(1 + 0.06 * 2 / 18, 6);
    expect(estadoZoom(p, 1).z).toBe(1);        // fora do que fica
  });
  it("estiloZoom vira scale/translate e grayscale", () => {
    expect(estiloZoom({ z: 1, dx: 0, dy: 0, pb: false })).toEqual({});
    const css = estiloZoom({ z: 1.2, dx: 0.01, dy: -0.01, pb: true });
    expect(css.transform).toBe("scale(1.2) translate(-1.000%, 1.000%)");
    expect(css.filter).toBe("grayscale(1)");
  });
});


describe("zoom alternado (cortes invisiveis)", () => {
  const p = (auto, cortes) => ({ video: { duracao: 20, fps: 30 }, cortes, auto });
  it("blocos impares ganham o extra, seco, no tempo da fonte", () => {
    const q = p({ zoom_alternado: true, zoom_alternado_intensidade: 1.07 }, [[0, 4], [5, 8], [10, 20]]);
    expect(blocosAlternados(q.auto, q.cortes, 20)).toEqual([[5, 8, 0.07]]);
    expect(estadoZoom(q, 2).z).toBe(1);
    expect(estadoZoom(q, 5).z).toBeCloseTo(1.07, 6);       // o quadro da emenda e do bloco que comeca
    expect(estadoZoom(q, 7.9).z).toBeCloseTo(1.07, 6);
    expect(estadoZoom(q, 8).z).toBe(1);
    expect(estadoZoom(q, 12).z).toBe(1);
  });
  it("sem corte, com um bloco so ou desligado: nada", () => {
    expect(estadoZoom(p({ zoom_alternado: true }, []), 3).z).toBe(1);
    expect(estadoZoom(p({ zoom_alternado: false }, [[0, 4], [5, 20]]), 6).z).toBe(1);
  });
  it("intensidade presa em 1.3 e somada ao global com teto 1.45", () => {
    const q = p({ zoom_dinamico: true, zoom_intensidade: 1.06, zoom_alternado: true,
      zoom_alternado_intensidade: 9 }, [[0, 4], [5, 20]]);
    expect(blocosAlternados(q.auto, q.cortes, 20)[0][2]).toBeCloseTo(0.3, 6);
    expect(estadoZoom(q, 6).z).toBeLessThanOrEqual(1.45);
  });
});
