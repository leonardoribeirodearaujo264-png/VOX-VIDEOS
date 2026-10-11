// Entrada e saída em JS contra os estados que o Python calculou (casos/animacao.json).
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, resolve } from "node:path";
import { describe, expect, it } from "vitest";
import { ease, estado, estiloCss, normalizar, TIPOS, EASES } from "./animacao.js";

const aqui = dirname(fileURLToPath(import.meta.url));
const D = JSON.parse(readFileSync(resolve(aqui, "../../casos/animacao.json"), "utf-8"));

describe("suavizações iguais ao Python", () => {
  for (const [nome, valores] of Object.entries(D.eases)) {
    it(nome, () => {
      const ps = [0, 0.1, 0.25, 0.5, 0.75, 0.9, 1];
      ps.forEach((p, i) => expect(ease(nome, p)).toBeCloseTo(valores[i], 5));
    });
  }
});

describe("estado por instante igual ao Python", () => {
  for (const c of D.casos.filter((x) => x.anim)) {
    it(`${c.anim.entrada.tipo} / ${c.anim.entrada.ease}`, () => {
      for (const a of c.amostras) {
        const s = estado(c.anim, a.t, c.dur);
        for (const k of ["opacidade", "dx", "dy", "escala", "desfoque", "revelado"]) {
          expect(s[k], `${k} em t=${a.t}`).toBeCloseTo(a.estado[k], 4);
        }
        expect(s.visivel).toBe(a.estado.visivel);
      }
    });
  }
  it("formato antigo dos ícones é lido igual", () => {
    for (const c of D.casos.filter((x) => x.legado)) {
      expect(normalizar({ entrada: c.legado, transicao: 0.25 }, "icone")).toEqual(c.normalizado);
    }
  });
  it("cobre todos os tipos e eases", () => {
    expect(TIPOS.length).toBe(10);
    expect(EASES.length).toBe(4);
  });
  it("estilo CSS traduz o estado", () => {
    const css = estiloCss({ visivel: true, opacidade: 0.5, dx: 0.1, dy: -0.05, escala: 0.8, desfoque: 12, revelado: 0.5 }, 1080, 1920, 15);
    expect(css.opacity).toBe(0.5);
    expect(css.transform).toContain("108px");
    expect(css.transform).toContain("-96px");
    expect(css.transform).toContain("rotate(15deg) scale(0.8)");
    expect(css.filter).toBe("blur(12.00px)");
    expect(css.clipPath).toBe("inset(0 50.00% 0 0)");
    expect(estiloCss({ visivel: false }, 1, 1).display).toBe("none");
  });
});
