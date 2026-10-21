import { describe, expect, it } from "vitest";
import { ZOOM_MAX, ZOOM_MIN, avisoDeMidia, direcaoDaTecla, proximoZoom } from "./timelineZoom.js";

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
