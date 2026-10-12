import { describe, expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { BarraVersoes, TimelineVersao, descreverAjustes } from "./VersaoIA.jsx";
import { mensagemDoEvento, paraTela } from "./EditarComIA.jsx";

const EDICAO = {
  versao: "v3", duracao_fonte: 35.36, duracao_saida: 33.2, pedido: "sobe a legenda",
  manter: [[0, 1.46], [2.18, 35.3]],
  legenda: { estilo: "08-juridico-premium", ajustes: { y_pct: 70, cor_destaque: "D4AF37" } },
  camadas: [{ tipo: "motion", rotulo: "card da notícia", saida_t0: 5, saida_t1: 10 }],
};

describe("versões do agente", () => {
  it("a linha do tempo mostra trechos, emendas, camadas e a legenda em palavras", () => {
    const html = renderToStaticMarkup(<TimelineVersao edicao={EDICAO} tempo={0} aoBuscar={() => {}} />);
    expect((html.match(/data-trecho/g) || []).length).toBe(2);
    expect((html.match(/data-emenda/g) || []).length).toBe(1);
    expect(html).toContain("card da notícia");
    expect(html).toContain("altura 70%");
    expect(html).toContain("destaque #D4AF37");
    expect(html).not.toContain("{&quot;");
  });

  it("descreve os ajustes da legenda sem JSON", () => {
    expect(descreverAjustes({ y_pct: 62, tamanho: 80, maiusculas: true })).toEqual(
      ["altura 62%", "letra 80px", "caixa alta"]);
    expect(descreverAjustes(null)).toEqual([]);
  });

  it("a barra só aparece com versões e marca a atual", () => {
    expect(renderToStaticMarkup(<BarraVersoes versoes={[]} />)).toBe("");
    const html = renderToStaticMarkup(<BarraVersoes versoes={[{ versao: "v1" }, { versao: "v2" }]} atual="v2"
      aoEscolher={() => {}} aoEditor={() => {}} aoAjustar={() => {}} />);
    expect(html).toMatch(/data-versao="v2"[^>]*|aria-pressed="true"[^>]*data-versao="v2"/);
    expect(html).toContain("Ajustar à mão");
  });

  it("eventos do kit viram mensagens do chat, e o histórico volta igual", () => {
    expect(mensagemDoEvento({ tipo: "quadro", texto: "folha", arquivo: "previas/f.jpg" }))
      .toEqual({ papel: "quadro", texto: "folha", arquivo: "previas/f.jpg", t: undefined });
    expect(mensagemDoEvento({ tipo: "versao", texto: "v2 pronta", versao: "v2", arquivo: "x" }).papel).toBe("versao");
    expect(mensagemDoEvento({ tipo: "bloqueado", texto: "Bloqueado: fora" }).papel).toBe("bloqueado");
    expect(mensagemDoEvento({ tipo: "texto", delta: "x" })).toBeNull();
    const tela = paraTela([{ papel: "eu", texto: "edita" }, { papel: "passo", texto: "cortando" },
      { papel: "versao", texto: "v1 pronta", versao: "v1" }, { papel: "fim", uso: {} }]);
    expect(tela.map((m) => m.papel)).toEqual(["eu", "etapa", "versao"]);
  });
});
