// Profundidade das camadas no preview (profundidade.js), gemeo de
// backend/profundidade.py: separacao, quando o recorte precisa ligar e a
// geometria das camadas que o Palco desenha atras da pessoa.
import { describe, expect, it } from "vitest";
import {
  camadasAtras, geometria, precisaRecorte, prepararCamadasAtras, profundidadeDe, separar,
} from "./profundidade.js";

const nen = { tipo: "nenhuma", dur: 0 };

describe("separar / profundidadeDe", () => {
  it("padrao e frente, desconhecido vira frente, ordem do projeto e mantida", () => {
    const p = {
      elementos: [{ id: "a" }, { id: "b", profundidade: "atras" }, { id: "c", profundidade: "fundo" }, { id: "d", profundidade: "x" }],
      elementos3d: [{ id: "e", profundidade: "atras" }],
      motion: [{ id: "f" }, { id: "g", profundidade: "fundo" }],
    };
    const s = separar(p);
    expect(s.frente.map((c) => c.item.id)).toEqual(["a", "d", "f"]);
    expect(s.atras.map((c) => [c.tipo, c.item.id])).toEqual([["elemento", "b"], ["3d", "e"]]);
    expect(s.fundo.map((c) => [c.tipo, c.item.id])).toEqual([["elemento", "c"], ["motion", "g"]]);
    expect(camadasAtras(p).map((c) => c.item.id)).toEqual(["c", "g", "b", "e"]);
    expect(profundidadeDe(null)).toBe("frente");
    expect(separar(undefined).frente).toEqual([]);
  });
});

describe("precisaRecorte", () => {
  it("liga para fundo trocado, cena atras e camada atras; nao para B-roll nem frente", () => {
    expect(precisaRecorte({})).toBe(false);
    expect(precisaRecorte({ fundo: { modo: "nenhum" }, elementos: [{ id: "a" }] })).toBe(false);
    expect(precisaRecorte({ cenas: [{ url: "x.mp4", modo: "cobrir" }] })).toBe(false);
    expect(precisaRecorte({ cenas: [{ url: null }] })).toBe(false);
    expect(precisaRecorte({ fundo: { modo: "cenario" } })).toBe(true);
    expect(precisaRecorte({ cenas: [{ url: "x.mp4" }] })).toBe(true);
    expect(precisaRecorte({ elementos: [{ id: "a", profundidade: "atras" }] })).toBe(true);
    expect(precisaRecorte({ motion: [{ id: "m", profundidade: "fundo" }] })).toBe(true);
  });
});

describe("geometria", () => {
  it("icone: tamanho em px de 1080 vira fracao; fora do tempo e null", () => {
    const el = { id: "i", icone: "estrela", tamanho: 216, x: 0.5, y: 0.3, t0: 1, t1: 3, entrada: nen, saida: nen, opacidade: 0.8 };
    const g = geometria("elemento", el, 2, 1080, 1920);
    expect(g.w).toBeCloseTo(0.2); expect(g.h).toBeCloseTo(216 / 1920);
    expect(g.x).toBe(0.5); expect(g.y).toBe(0.3); expect(g.opacidade).toBeCloseTo(0.8);
    expect(g.rot).toBe(0); expect(g.escalaAnim).toBe(1); expect(g.encaixe).toBe("fill");
    expect(geometria("elemento", el, 0.5, 1080, 1920)).toBeNull();
  });
  it("imagem: escala da largura e proporcao; entrada 'aparecer' reduz a opacidade", () => {
    const el = { id: "m", arquivo: "manchete.png", escala: 0.8, proporcao: 0.5, x: 0.5, y: 0.6, rot: 10,
      t0: 0, t1: 4, entrada: { tipo: "aparecer", dur: 1, ease: "linear" }, saida: nen };
    const g = geometria("elemento", el, 0.5, 1080, 1920);
    expect(g.w).toBeCloseTo(0.8); expect(g.h).toBeCloseTo(0.8 * 0.5 * (1080 / 1920));
    expect(g.opacidade).toBeCloseTo(0.5); expect(g.rot).toBe(10); expect(g.encaixe).toBe("contain");
  });
  it("3D: quadrado em fracao da largura", () => {
    const g = geometria("3d", { id: "d", escala: 0.4, x: 0.3, y: 0.2, t0: 0, t1: 2, entrada: nen, saida: nen }, 1, 1080, 1920);
    expect(g.w).toBe(0.4); expect(g.h).toBeCloseTo(0.4 * 1080 / 1920); expect(g.x).toBe(0.3);
  });
  it("motion: quadro inteiro deslocado pela diferenca para props, girando em torno do pivo", () => {
    const m = { id: "t", props: { x: 0.5, y: 0.3, escala: 1, rot: 0 }, x: 0.6, y: 0.4, rot: 15, escala: 1.5,
      t0: 0, t1: 5, entrada: nen, saida: nen };
    const g = geometria("motion", m, 2, 1080, 1920);
    expect(g.w).toBe(1); expect(g.h).toBe(1);
    expect(g.x).toBeCloseTo(0.6); expect(g.y).toBeCloseTo(0.6);
    expect(g.pivo.x).toBeCloseTo(0.6); expect(g.pivo.y).toBeCloseTo(0.4);
    expect(g.rot).toBe(15); expect(g.escalaAnim).toBe(1.5);
  });
});

describe("prepararCamadasAtras", () => {
  it("monta a lista de baixo para cima, pula o que a fonte nao resolve e o que esta fora do tempo", () => {
    const p = {
      elementos: [
        { id: "a", icone: "x", tamanho: 100, x: 0.5, y: 0.5, t0: 0, t1: 2, profundidade: "atras", entrada: nen, saida: nen },
        { id: "b", icone: "x", tamanho: 100, x: 0.5, y: 0.5, t0: 5, t1: 6, profundidade: "atras", entrada: nen, saida: nen },
      ],
      motion: [{ id: "m", t0: 0, t1: 2, profundidade: "fundo", entrada: nen, saida: nen, props: { x: 0.5, y: 0.3 } },
               { id: "sem", t0: 0, t1: 2, profundidade: "fundo", entrada: nen, saida: nen }],
    };
    const fonte = (tipo, item) => {
      if (tipo === "motion") return item.id === "m" ? { tipo: "video", src: "/m.webm" } : null;
      return { tipo: "imagem", src: "/api/elemento.png?icone=" + item.icone };
    };
    const lista = prepararCamadasAtras(p, 1, 1080, 1920, fonte);
    expect(lista.map((c) => c.id)).toEqual(["motion:m", "elemento:a"]);
    expect(lista[0].tipo).toBe("video"); expect(lista[0].src).toBe("/m.webm"); expect(lista[0].t0).toBe(0);
    expect(lista[1].tipo).toBe("imagem"); expect(lista[1].w).toBeCloseTo(100 / 1080);
    expect(prepararCamadasAtras(p, 10, 1080, 1920, fonte)).toEqual([]);
  });
});

describe("ganhoColorMatch (gemeo de composicao.py)", () => {
  it("da os mesmos numeros do teste em testes/test_cenarios.py", async () => {
    const { ganhoColorMatch } = await import("./composicao.js");
    const g = ganhoColorMatch([120, 100, 90], [60, 70, 100], 1.0).map((x) => Math.round(x * 10000) / 10000);
    expect(g).toEqual([0.7, 0.8217, 1.3043]);
    expect(ganhoColorMatch([120, 100, 90], [60, 70, 100], 0)).toEqual([1, 1, 1]);
    expect(Math.min(...ganhoColorMatch([200, 200, 200], [10, 10, 10], 1))).toBeGreaterThanOrEqual(0.7);
    expect(Math.max(...ganhoColorMatch([120, 120, 120], [200, 120, 40], 1))).toBeLessThanOrEqual(1.35);
  });
});
