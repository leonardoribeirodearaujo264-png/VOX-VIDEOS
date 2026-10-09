// Encaixe de mídia em JS, contra os MESMOS casos que o Python usa.
//
//     npm test
//
// Se as duas implementações divergirem, a imagem sai num lugar no preview e
// noutro no MP4. É para isso que este arquivo existe.

import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, resolve } from "node:path";
import { describe, expect, it } from "vitest";
import { encaixar, modoDe, modoDoQuadro, MODOS } from "./layout.js";

const aqui = dirname(fileURLToPath(import.meta.url));
const CASOS = JSON.parse(
  readFileSync(resolve(aqui, "../../casos/layout.json"), "utf-8"));
const TOL = 3;   // casas decimais

const chamar = (c) => encaixar(
  c.midia[0], c.midia[1], c.canvas[0], c.canvas[1], c.encaixe,
  c.escala ?? 1, c.pos_x ?? 0, c.pos_y ?? 0);

describe("casos compartilhados com o Python", () => {
  for (const c of CASOS.casos) {
    describe(c.nome, () => {
      it("retângulo", () => {
        const r = chamar(c);
        for (const [k, esperado] of Object.entries(c.esperado)) {
          expect(r[k], k).toBeCloseTo(esperado, TOL);
        }
      });

      it("não distorce", () => {
        const [sw, sh] = c.midia;
        if (!sw || !sh) return;
        const r = chamar(c);
        expect(r.w / r.h).toBeCloseTo(sw / sh, 6);
      });

      it("centrado quando não há deslocamento", () => {
        if (c.pos_x || c.pos_y) return;
        const r = chamar(c);
        expect(r.x + r.w / 2).toBeCloseTo(c.canvas[0] / 2, TOL);
        expect(r.y + r.h / 2).toBeCloseTo(c.canvas[1] / 2, TOL);
      });
    });
  }
});

describe("propriedades dos modos", () => {
  const midias = [[1920, 1080], [1000, 1000], [4000, 500], [300, 2000]];

  it("contain cabe inteira dentro do canvas", () => {
    for (const [sw, sh] of midias) {
      const r = encaixar(sw, sh, 1080, 1920, "contain");
      expect(r.x).toBeGreaterThanOrEqual(-0.001);
      expect(r.y).toBeGreaterThanOrEqual(-0.001);
      expect(r.x + r.w).toBeLessThanOrEqual(1080.001);
      expect(r.y + r.h).toBeLessThanOrEqual(1920.001);
    }
  });

  it("cover não deixa buraco", () => {
    for (const [sw, sh] of midias) {
      const r = encaixar(sw, sh, 1080, 1920, "cover");
      expect(r.x).toBeLessThanOrEqual(0.001);
      expect(r.y).toBeLessThanOrEqual(0.001);
      expect(r.x + r.w).toBeGreaterThanOrEqual(1079.999);
      expect(r.y + r.h).toBeGreaterThanOrEqual(1919.999);
    }
  });
});

describe("compatibilidade com projetos antigos", () => {
  it("item sem o campo continua em cover", () => {
    expect(modoDe({ arquivo: "x.png" })).toBe("cover");
  });

  it("item novo de imagem entra em contain", () => {
    expect(modoDe({ encaixe: null }, "imagem")).toBe("contain");
    expect(modoDe({ encaixe: null }, "video")).toBe("cover");
  });

  it("campo explícito manda", () => {
    for (const m of MODOS) expect(modoDe({ encaixe: m }, "imagem")).toBe(m);
  });
});

describe("enquadramento do vídeo principal", () => {
  for (const c of CASOS.quadro_principal) {
    it(c.nome, () => {
      expect(modoDoQuadro(c.midia[0], c.midia[1], c.canvas[0], c.canvas[1],
        c.compondo)).toBe(c.esperado);
    });
  }
});
