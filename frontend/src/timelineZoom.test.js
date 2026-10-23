import { describe, expect, it } from "vitest";
import {
  ALVO_BLOCO_PX, ZOOM_LEGIVEL_MAX, ZOOM_MAX, ZOOM_MIN, avisoDeMidia, direcaoDaTecla, fatorDaRoda, medianaDeDuracoes,
  planoLegivel, proximoZoom, scrollAoZoomar, scrollParaAgulha, zoomLegivel, zoomPorFator,
} from "./timelineZoom.js";

const tecla = (key, extra = {}) => ({ key, target: { tagName: "DIV" }, ...extra });

describe("proximoZoom", () => {
  it("aproxima e afasta em passos de 1,6 e nunca sai dos limites", () => {
    expect(proximoZoom(1, 1)).toBeCloseTo(1.6);
    expect(proximoZoom(1.6, -1)).toBeCloseTo(1);
    expect(proximoZoom(ZOOM_MIN, -1)).toBe(ZOOM_MIN);
    expect(proximoZoom(ZOOM_MAX, 1)).toBe(ZOOM_MAX);
    expect(proximoZoom(30, 1)).toBe(ZOOM_MAX);
  });
});

describe("direcaoDaTecla", () => {
  it("+ e = aproximam; - afasta; o teclado numerico tambem", () => {
    expect(direcaoDaTecla(tecla("+"))).toBe(1);
    expect(direcaoDaTecla(tecla("="))).toBe(1);
    expect(direcaoDaTecla(tecla("-"))).toBe(-1);
    expect(direcaoDaTecla(tecla("Add", { code: "NumpadAdd" }))).toBe(1);
    expect(direcaoDaTecla(tecla("Subtract", { code: "NumpadSubtract" }))).toBe(-1);
  });

  it("outras teclas nao fazem nada", () => {
    expect(direcaoDaTecla(tecla("a"))).toBe(0);
    expect(direcaoDaTecla(tecla("Enter"))).toBe(0);
  });

  it("nao rouba a tecla de quem esta digitando", () => {
    for (const tagName of ["INPUT", "TEXTAREA", "SELECT"]) {
      expect(direcaoDaTecla({ key: "+", target: { tagName } })).toBe(0);
    }
    expect(direcaoDaTecla({ key: "-", target: { tagName: "DIV", isContentEditable: true } })).toBe(0);
  });

  it("Ctrl/Alt/Meta + e do navegador, nao da timeline", () => {
    expect(direcaoDaTecla(tecla("+", { ctrlKey: true }))).toBe(0);
    expect(direcaoDaTecla(tecla("-", { metaKey: true }))).toBe(0);
    expect(direcaoDaTecla(tecla("+", { altKey: true }))).toBe(0);
  });
});

describe("avisoDeMidia", () => {
  it("tudo certo = vazio", () => {
    expect(avisoDeMidia({})).toBe("");
    expect(avisoDeMidia()).toBe("");
  });

  it("diz qual midia falhou e por que", () => {
    expect(avisoDeMidia({ erroTira: "Bad Gateway" })).toBe("miniaturas indisponíveis (Bad Gateway)");
    expect(avisoDeMidia({ erroTira: "x", erroOnda: "y" }))
      .toBe("miniaturas indisponíveis (x) · onda do áudio indisponível (y)");
  });
});

// ---------------------------------------------------------------- Etapa 2 ----

const bloco = (inicio, dur) => ({ inicio, fim: inicio + dur });

describe("medianaDeDuracoes", () => {
  it("mediana dos blocos, que ignora um bloco gigante isolado", () => {
    const b = [bloco(0, 0.5), bloco(1, 0.7), bloco(2, 0.9), bloco(3, 8)];
    expect(medianaDeDuracoes(b)).toBeCloseTo(0.9);              // lista par: o de cima do meio
    expect(medianaDeDuracoes([bloco(0, 2)])).toBe(2);
  });

  it("sem blocos devolve 0", () => {
    expect(medianaDeDuracoes([])).toBe(0);
    expect(medianaDeDuracoes(undefined)).toBe(0);
  });
});

describe("zoomLegivel", () => {
  // o caso medido: 42 blocos, mediana de 0,77 s, 35,36 s numa faixa de 1376 px
  const medido = Array.from({ length: 42 }, (_, i) => bloco(i * 0.84, 0.77));

  it("escolhe o menor zoom em que o bloco mediano chega ao alvo", () => {
    const z = zoomLegivel({ blocos: medido, larg: 1376, dur: 35.36 });
    const pxPorS = (1376 * z) / 35.36;
    expect(pxPorS * 0.77).toBeGreaterThanOrEqual(ALVO_BLOCO_PX - 0.5);
    expect(z).toBeCloseTo(2.34, 1);                              // ANTES: 1,0 (blocos de 30 px)
  });

  it("nunca passa do limite nem fica abaixo de 1", () => {
    const minusculos = Array.from({ length: 10 }, (_, i) => bloco(i, 0.02));
    expect(zoomLegivel({ blocos: minusculos, larg: 1000, dur: 100 })).toBe(ZOOM_LEGIVEL_MAX);
    const gigantes = [bloco(0, 30), bloco(30, 30)];
    expect(zoomLegivel({ blocos: gigantes, larg: 1000, dur: 60 })).toBe(1);
  });

  it("sem blocos fica no ajuste (1)", () => {
    expect(zoomLegivel({ blocos: [], larg: 1000, dur: 60 })).toBe(1);
  });

  it("entrada ruim nao vira NaN", () => {
    expect(zoomLegivel({ blocos: medido, larg: 0, dur: 35 })).toBe(1);
    expect(zoomLegivel({ blocos: medido, larg: 1000, dur: 0 })).toBe(1);
  });
});

describe("scrollAoZoomar", () => {
  it("mantem o instante sob a ancora no mesmo lugar da tela", () => {
    // ancora a 300 px da borda, rolado 500 px, 40 px/s -> 100 px/s
    const novo = scrollAoZoomar({ scrollLeft: 500, ancoraX: 300, pxAntes: 40, pxDepois: 100 });
    const tAntes = (500 + 300) / 40;
    expect((novo + 300) / 100).toBeCloseTo(tAntes);
  });

  it("nunca devolve rolagem negativa", () => {
    expect(scrollAoZoomar({ scrollLeft: 0, ancoraX: 600, pxAntes: 100, pxDepois: 40 })).toBe(0);
  });
});

describe("scrollParaAgulha", () => {
  it("agulha visivel: nao rola (null)", () => {
    expect(scrollParaAgulha({ scrollLeft: 100, visivel: 1000, xAgulha: 600 })).toBeNull();
  });

  it("agulha alem da direita: rola so o necessario, com margem", () => {
    const n = scrollParaAgulha({ scrollLeft: 0, visivel: 1000, xAgulha: 1200, margem: 50 });
    expect(n).toBe(250);                                         // agulha a 50 px da borda direita
  });

  it("agulha antes da esquerda: volta para ela, sem passar de 0", () => {
    expect(scrollParaAgulha({ scrollLeft: 800, visivel: 1000, xAgulha: 300, margem: 50 })).toBe(250);
    expect(scrollParaAgulha({ scrollLeft: 800, visivel: 1000, xAgulha: 10, margem: 50 })).toBe(0);
  });

  it("agulha dentro da margem tambem conta como fora", () => {
    expect(scrollParaAgulha({ scrollLeft: 0, visivel: 1000, xAgulha: 980, margem: 50 })).not.toBeNull();
  });
});

// ------------------------------------------- revisao da Etapa 2 (correcoes) ----
describe("planoLegivel: so aplica sozinho quando da para ler de verdade", () => {
  const med = Array.from({ length: 42 }, (_, i) => bloco(i * 0.84, 0.77));

  it("video curto: alcancado, com o mesmo zoom de zoomLegivel", () => {
    const p = planoLegivel({ blocos: med, larg: 1376, dur: 35.36 });
    expect(p.alcancado).toBe(true);
    expect(p.zoom).toBe(zoomLegivel({ blocos: med, larg: 1376, dur: 35.36 }));
  });

  it("video longo: o ideal passa do teto, NAO alcancado (o zoom devolvido e o teto)", () => {
    const p = planoLegivel({ blocos: med, larg: 1376, dur: 600 });     // 10 min: ideal ~39x
    expect(p.alcancado).toBe(false);
    expect(p.zoom).toBe(ZOOM_LEGIVEL_MAX);
  });

  it("exatamente no teto conta como alcancado", () => {
    // ideal = 12 -> dur = 12 * larg * med / alvo
    const dur = (12 * 1376 * 0.77) / ALVO_BLOCO_PX;
    expect(planoLegivel({ blocos: med, larg: 1376, dur }).alcancado).toBe(true);
  });

  it("sem legenda ou com medida invalida: nao alcancado, zoom 1", () => {
    expect(planoLegivel({ blocos: [], larg: 1376, dur: 35 })).toEqual({ zoom: 1, alcancado: false });
    expect(planoLegivel({ blocos: med, larg: 0, dur: 35 })).toEqual({ zoom: 1, alcancado: false });
  });
});

describe("fatorDaRoda", () => {
  it("evento pequeno (pinch do touchpad) da fator pequeno, nao um salto de 1,6x", () => {
    expect(fatorDaRoda({ deltaY: -10 })).toBeCloseTo(1.105, 2);
    expect(fatorDaRoda({ deltaY: 10 })).toBeCloseTo(0.905, 2);
  });

  it("roda de mouse (deltaY grande) e limitada por evento", () => {
    expect(fatorDaRoda({ deltaY: -100 })).toBe(2);
    expect(fatorDaRoda({ deltaY: 100 })).toBe(0.5);
  });

  it("deltaY 0 (Ctrl + rolagem horizontal) nao mexe", () => {
    expect(fatorDaRoda({ deltaY: 0 })).toBe(1);
    expect(fatorDaRoda({})).toBe(1);
  });

  it("converte linhas e paginas para pixels", () => {
    expect(fatorDaRoda({ deltaY: -3, deltaMode: 1 })).toBeCloseTo(Math.exp(0.48), 2);
    expect(fatorDaRoda({ deltaY: -1, deltaMode: 2 })).toBe(2);
  });
});

describe("zoomPorFator", () => {
  it("multiplica e respeita os limites", () => {
    expect(zoomPorFator(2, 1.5)).toBeCloseTo(3);
    expect(zoomPorFator(1, 0.5)).toBe(ZOOM_MIN);
    expect(zoomPorFator(30, 2)).toBe(ZOOM_MAX);
  });
});

describe("scrollParaAgulha: bordas que faltavam", () => {
  it("rolagem que ja e a certa devolve null (sem tremor)", () => {
    expect(scrollParaAgulha({ scrollLeft: 250, visivel: 1000, xAgulha: 1200, margem: 50 })).toBeNull();
  });

  it("agulha no comeco com rolagem 0: null", () => {
    expect(scrollParaAgulha({ scrollLeft: 0, visivel: 1000, xAgulha: 0 })).toBeNull();
  });

  it("vista menor que duas margens nao oscila: leva a agulha para a margem esquerda", () => {
    const n = scrollParaAgulha({ scrollLeft: 0, visivel: 60, xAgulha: 500, margem: 48 });
    expect(Number.isFinite(n)).toBe(true);
  });
});

describe("scrollAoZoomar com escala invalida", () => {
  it("pxAntes zero nao vira NaN", () => {
    expect(Number.isFinite(scrollAoZoomar({ scrollLeft: 0, ancoraX: 100, pxAntes: 0, pxDepois: 50 }))).toBe(true);
  });
});
