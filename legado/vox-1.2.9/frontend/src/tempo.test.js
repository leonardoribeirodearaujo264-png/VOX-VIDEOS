// Mapa de tempo em JS, contra os MESMOS casos que o Python usa.
//
//     npm test
//
// O arquivo de casos é um só (casos/tempo.json, na raiz do produto). Se
// alguém mexer em tempo.js sem mexer em tempo.py — ou o contrário — um dos
// dois testes quebra. É a única garantia real de que o preview e o render
// calculam a mesma coisa.

import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, resolve } from "node:path";
import { describe, expect, it } from "vitest";
import {
  acabou, dentro, duracaoSaida, fonteParaSaida, proximoSalto, quantizar, recortar,
  quantizarCortes, saidaParaFonte, trechos, ultimoQuadro,
} from "./tempo.js";

const aqui = dirname(fileURLToPath(import.meta.url));
const CASOS = JSON.parse(
  readFileSync(resolve(aqui, "../../casos/tempo.json"), "utf-8"));
const TOL = 1e-4;

describe("casos compartilhados com o Python", () => {
  for (const c of CASOS.casos) {
    describe(c.nome, () => {
      it("duração de saída", () => {
        expect(duracaoSaida(c.cortes, c.duracao)).toBeCloseTo(c.duracao_saida, 4);
      });

      it("fonte -> saída", () => {
        for (const [origem, esperado] of c.fonte_para_saida) {
          const achado = fonteParaSaida(origem, c.cortes, c.duracao);
          expect(achado, `fonte ${origem}`).not.toBeNull();
          expect(achado).toBeCloseTo(esperado, 4);
        }
      });

      it("saída -> fonte", () => {
        for (const [origem, esperado] of c.saida_para_fonte) {
          expect(saidaParaFonte(origem, c.cortes, c.duracao),
            `saída ${origem}`).toBeCloseTo(esperado, 4);
        }
      });

      it("trecho removido não tem posição na saída", () => {
        for (const t of c.removido || []) {
          expect(fonteParaSaida(t, c.cortes, c.duracao), `fonte ${t}`).toBeNull();
          expect(dentro(t, c.cortes, c.duracao)).toBe(false);
        }
      });

      it("ida e volta não desliza", () => {
        const total = c.duracao_saida;
        const passo = Math.max(total / 50, 0.01);
        for (let t = 0; t < total - TOL; t += passo) {
          const f = saidaParaFonte(t, c.cortes, c.duracao);
          const volta = fonteParaSaida(f, c.cortes, c.duracao);
          expect(volta, `saída ${t}`).not.toBeNull();
          expect(volta).toBeCloseTo(t, 3);
        }
      });

      it("avançar na saída nunca anda para trás na fonte", () => {
        let anterior = -1;
        for (let i = 0; i <= 40; i++) {
          const f = saidaParaFonte(c.duracao_saida * i / 40, c.cortes, c.duracao);
          expect(f).toBeGreaterThanOrEqual(anterior - TOL);
          anterior = f;
        }
      });
    });
  }
});

describe("saltos do player", () => {
  for (const s of CASOS.saltos) {
    it(s.nome, () => {
      const achado = proximoSalto(s.t_fonte, s.cortes, s.duracao);
      if (s.salto === null) expect(achado).toBeNull();
      else expect(achado).toBeCloseTo(s.salto, 4);
    });
  }
});

describe("casos de borda", () => {
  it("sobreposição vira um trecho só", () => {
    expect(trechos([[0, 5], [3, 8]], 10)).toEqual([[0, 8]]);
  });

  it("trechos fora do vídeo são presos", () => {
    expect(trechos([[-5, 3], [8, 99]], 10)).toEqual([[0, 3], [8, 10]]);
  });

  it("corte desativado é ignorado", () => {
    const cortes = [
      { id: "a", inicio: 0, fim: 4, ativo: true },
      { id: "b", inicio: 6, fim: 9, ativo: false },
    ];
    expect(trechos(cortes, 10)).toEqual([[0, 4]]);
  });

  it("lista vazia é o vídeo inteiro", () => {
    expect(trechos([], 7.5)).toEqual([[0, 7.5]]);
    expect(duracaoSaida([], 7.5)).toBeCloseTo(7.5, 4);
  });

  it("vídeo sem duração não estoura", () => {
    expect(trechos([], 0)).toEqual([]);
    expect(duracaoSaida([], 0)).toBe(0);
    expect(saidaParaFonte(5, [], 0)).toBe(0);
    expect(acabou(0, [], 0)).toBe(true);
  });

  it("na emenda, o instante pertence ao próximo trecho", () => {
    // 5.0 é fim do primeiro e começo do segundo. Para um player, o que
    // importa é o quadro que vem a seguir.
    expect(saidaParaFonte(5.0, [[0, 5], [10, 15]], 20)).toBeCloseTo(10, 4);
  });
});

describe("grade de quadros", () => {
  for (const c of CASOS.quadros) {
    it(c.nome, () => {
      for (const [cru, esperado] of c.entradas) {
        expect(quantizar(cru, c.fps), `${cru}s a ${c.fps}fps`)
          .toBeCloseTo(esperado, 5);
      }
    });
  }

  it("alinha os dois lados do corte", () => {
    expect(quantizarCortes([[0.017, 14.1037]], 30)).toEqual([[0.033333, 14.1]]);
  });

  it("preserva o resto do objeto do corte", () => {
    const d = quantizarCortes(
      [{ id: "c1", inicio: 0.017, fim: 14.1037, ativo: true }], 30)[0];
    expect(d.id).toBe("c1");
    expect(d.ativo).toBe(true);
    expect(d.inicio).toBeCloseTo(0.033333, 5);
    expect(d.fim).toBeCloseTo(14.1, 5);
  });

  it("é idempotente: reabrir o projeto não move os cortes", () => {
    for (const fps of [24, 30, 60]) {
      for (const t of [0, 1.234, 14.1037, 35.36]) {
        const uma = quantizar(t, fps);
        expect(quantizar(uma, fps)).toBeCloseTo(uma, 9);
      }
    }
  });
});

describe("último quadro", () => {
  for (const c of CASOS.ultimo_quadro) {
    it(c.nome, () => {
      expect(ultimoQuadro(c.cortes, c.duracao, c.fps)).toBeCloseTo(c.esperado, 5);
    });

    it(`${c.nome} — dentro do último trecho`, () => {
      const tr = trechos(c.cortes, c.duracao);
      const u = ultimoQuadro(c.cortes, c.duracao, c.fps);
      if (!tr.length) { expect(u).toBe(0); return; }
      const [inicio, fim] = tr[tr.length - 1];
      expect(u).toBeGreaterThanOrEqual(inicio);
      expect(u).toBeLessThanOrEqual(fim);
      expect(dentro(u, c.cortes, c.duracao)).toBe(true);
    });
  }
});

describe("arredondamento", () => {
  it("Math.round, caso a caso (o Python imita exatamente isto)", () => {
    for (const [cru, esperado] of CASOS.arredondamento.entradas) {
      expect(Math.round(cru), String(cru)).toBe(esperado);
    }
  });
});

describe("recortar: os trechos mantidos dentro de [ini, fim] (a parte de uma série)", () => {
  for (const c of CASOS.recortes.filter((x) => x.nome)) {
    it(c.nome, () => {
      const r = recortar(c.cortes, c.duracao, c.ini, c.fim);
      expect(r).toHaveLength(c.esperado.length);
      r.forEach(([a, b], i) => {
        expect(a).toBeCloseTo(c.esperado[i][0], 4);
        expect(b).toBeCloseTo(c.esperado[i][1], 4);
      });
    });
  }

  it("a soma dos recortes de todas as partes é a duração de saída inteira", () => {
    const cortes = [[0, 10], [14, 25], [28, 35.36]];
    const limites = [0, 14.31, 28.66, 35.36];
    let soma = 0;
    for (let i = 0; i < limites.length - 1; i++) {
      for (const [a, b] of recortar(cortes, 35.36, limites[i], limites[i + 1])) soma += b - a;
    }
    expect(soma).toBeCloseTo(duracaoSaida(cortes, 35.36), 4);
  });

  it("não altera a lista de cortes recebida", () => {
    const cortes = [{ id: "a", inicio: 0, fim: 10, ativo: true }];
    const copia = JSON.parse(JSON.stringify(cortes));
    recortar(cortes, 20, 2, 8);
    expect(cortes).toEqual(copia);
  });
});
