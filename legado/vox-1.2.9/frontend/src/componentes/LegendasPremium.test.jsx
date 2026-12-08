import { describe, expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import LegendasPremium from "./LegendasPremium.jsx";
import { ESTILOS, TEMPO_AMOSTRA, blocoAmostra } from "../legendaPremium.js";

// bloco que entra em 1,0 s (quadro 30), destaque em 1,2 s (quadro 36), fim em 3,0 s (quadro 90)
const bloco = (estilo = "brilho-laranja", extra = {}) => ({
  estilo,
  topo: [{ texto: "O", ms: 1000 }, { texto: "editor", ms: 1100 }],
  destaque: { texto: "conteúdo", ms: 1200 },
  base: [{ texto: "sabe", ms: 1500 }, { texto: "fazer", ms: 1600 }, { texto: "cortes", ms: 1700 }],
  fimMs: 3000,
  ...extra,
});

const html = (blocos, tempo, largura = 360, altura = 640) =>
  renderToStaticMarkup(<LegendasPremium blocos={blocos} tempo={tempo} largura={largura} altura={altura} />);

/** estilo inline de um elemento marcado por um atributo data-* */
const estiloDe = (h, marca) => {
  const m = h.match(new RegExp(`<[a-z]+ [^>]*${marca}[^>]*style="([^"]*)"`))
    || h.match(new RegExp(`<[a-z]+ [^>]*style="([^"]*)"[^>]*${marca}`));
  return m ? m[1] : null;
};
const opacidade = (estilo) => Number(/(?:^|;)opacity:([^;]+)/.exec(estilo)?.[1]);

describe("LegendasPremium", () => {
  it("só aparece dentro de [entrada, fim)", () => {
    expect(html([bloco()], 0.99)).not.toContain("data-bloco-premium");   // quadro 29
    expect(html([bloco()], 1.0)).toContain('data-bloco-premium="brilho-laranja"'); // 30
    expect(html([bloco()], 2.99)).toContain("data-bloco-premium");       // 89
    expect(html([bloco()], 3.0)).not.toContain("data-bloco-premium");    // 90 = fim
  });

  it("caixa transparente sem cliques, no tamanho do palco", () => {
    const h = html([bloco()], 2);
    expect(h).toContain("pointer-events:none");
    expect(h).toContain("width:360px;height:640px");
  });

  it("halo do destaque: 0 antes de inicio+3 e forcaBrilho depois de inicio+22", () => {
    const forca = ESTILOS["brilho-laranja"].forcaBrilho;
    // destaque no quadro 36: 38/30 s = quadro 38 (< 39), 58/30 s = quadro 58 (= 36+22)
    expect(opacidade(estiloDe(html([bloco()], 38 / 30), 'data-halo="largo"'))).toBe(0);
    expect(opacidade(estiloDe(html([bloco()], 58 / 30), 'data-halo="largo"'))).toBe(forca);
    expect(opacidade(estiloDe(html([bloco()], 80 / 30), 'data-halo="largo"'))).toBe(forca);
    expect(opacidade(estiloDe(html([bloco()], 80 / 30), 'data-halo="curto"'))).toBeCloseTo(forca * 0.9, 12);
  });

  it("escala os valores da base de 720 px pela largura do palco", () => {
    // 360 px de palco = escala 0,5: destaque de 68 px vira 34 px
    const h = html([bloco()], 2.5);
    expect(h).toContain("font-size:34px");
    expect(h).toContain("background-clip:text");
    expect(h).toContain(ESTILOS["brilho-laranja"].gradiente);
  });

  it("posição padrão no centro, 62% da altura; posicao do bloco vence", () => {
    expect(estiloDe(html([bloco()], 2), "data-bloco-premium")).toContain("left:180px;top:396.8px");
    expect(estiloDe(html([bloco("brilho-laranja", { posicao: { x: 0.25, y: 0.5 } })], 2),
      "data-bloco-premium")).toContain("left:90px;top:320px");
  });

  it("saída nos últimos 7 quadros: opacidade cai e o blur cresce", () => {
    const meio = estiloDe(html([bloco()], 2), "data-bloco-premium");
    expect(opacidade(meio)).toBe(1);
    const saindo = estiloDe(html([bloco()], 88 / 30), "data-bloco-premium"); // s = (5/7)^2
    expect(opacidade(saindo)).toBeCloseTo(1 - (5 / 7) ** 2, 12);
  });

  it("'espalhado' distribui a linha de baixo com space-between", () => {
    const linha = estiloDe(html([bloco("editorial-espalhado")], 2.5), 'data-linha="base"');
    expect(linha).toContain("justify-content:space-between");
    expect(linha).not.toContain("gap");
    const normal = estiloDe(html([bloco("impacto-roxo")], 2.5), 'data-linha="base"');
    expect(normal).toContain("justify-content:flex-end");
    expect(normal).toContain("padding-right:15px");
  });

  it("estilo desconhecido ou sem blocos não desenha nada", () => {
    expect(html([bloco("nao-existe")], 2)).not.toContain("data-bloco-premium");
    expect(html([], 2)).toBe("");
    expect(html(null, 2)).toBe("");
  });

  it("amostra da galeria fica toda visível no tempo de amostra", () => {
    const h = renderToStaticMarkup(
      <LegendasPremium blocos={[blocoAmostra("impacto-roxo", [])]} tempo={TEMPO_AMOSTRA}
        largura={150} altura={150 * 16 / 9} />);
    expect(h).toContain('data-bloco-premium="impacto-roxo"');
    expect(h).toContain("vídeo");
    expect(opacidade(estiloDe(h, 'data-halo="largo"'))).toBe(ESTILOS["impacto-roxo"].forcaBrilho);
  });
});
