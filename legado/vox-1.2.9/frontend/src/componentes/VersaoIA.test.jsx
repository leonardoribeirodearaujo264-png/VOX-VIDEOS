import { describe, expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { BarraModoMao, BarraVersoes, TimelineVersao, descreverAjustes, prepararModoMao, rotuloVersao } from "./VersaoIA.jsx";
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

  it("a barra mostra o rótulo da versão à mão e marca a que ainda não tem render", () => {
    const html = renderToStaticMarkup(<BarraVersoes
      versoes={[{ versao: "v3" }, { versao: "v4", rotulo: "v4 à mão", origem: "mao", sem_render: true }]}
      aoEscolher={() => {}} aoEditor={() => {}} aoAjustar={() => {}} />);
    expect(html).toContain("v4 à mão");
    expect((html.match(/data-sem-render/g) || []).length).toBe(1);
    expect(html).toMatch(/data-versao="v4"[^>]*data-origem="mao"/);
    expect(rotuloVersao({ versao: "v2" })).toBe("v2");
  });

  it("clicar numa versão sem render entra no modo à mão em vez de tocar", () => {
    const chamadas = [];
    const el = BarraVersoes({
      versoes: [{ versao: "v3" }, { versao: "v4", rotulo: "v4 à mão", origem: "mao", sem_render: true }],
      aoEscolher: (v) => chamadas.push(["tocar", v]), aoEditor: () => {}, aoAjustar: (v) => chamadas.push(["mao", v]),
    });
    const botoes = [];
    const varrer = (n) => {
      if (!n || typeof n !== "object") return;
      if (Array.isArray(n)) { n.forEach(varrer); return; }
      if (n.props?.["data-versao"]) botoes.push(n);
      varrer(n.props?.children);
    };
    varrer(el);
    botoes.forEach((b) => b.props.onClick());
    expect(chamadas).toEqual([["tocar", "v3"], ["mao", "v4"]]);
  });

  it("a faixa do modo à mão diz de onde partiu e oferece salvar", () => {
    expect(renderToStaticMarkup(<BarraModoMao modo={null} aoSalvar={() => {}} />)).toBe("");
    const html = renderToStaticMarkup(<BarraModoMao modo={{ base: "v3" }} aoSalvar={() => {}} />);
    expect(html).toContain("Modo à mão — partindo da v3");
    expect(html).toContain("Salvar versão à mão");
    expect(html).toContain("exportar renderiza");
  });

  it("o projeto do modo à mão ganha padrões seguros sem trocar o que veio", () => {
    const p = prepararModoMao({
      id: "x", modo_mao: { base: "v3" },
      motion: [{ tipo: "card", arquivo: "a.webm", t0: 1, t1: 4, escala: 1.2 }],
      elementos: [{ id: "k1", arquivo: "f.png", t0: 2, t1: 5, x: 0.5, y: 0.3 }],
      marca: { arroba: "@dra", x: 0.8, y: 0.1 },
    });
    expect(p.motion[0]).toMatchObject({ id: "k0", estado: "ok", escala: 1.2, t0: 1, t1: 4 });
    expect(p.elementos[0]).toMatchObject({ id: "k1", escala: 0.8, rot: 0, opacidade: 1 });
    expect(p.marca).toMatchObject({ ativa: true, arroba: "@dra", tamanho: 34, x: 0.8 });
    expect(prepararModoMao({ id: "y", marca: { ativa: false, arroba: "@a" } }).marca.ativa).toBe(false);
  });
});

describe("plano do agente no chat", () => {
  it("evento plano vira mensagem do editor com os passos", () => {
    const m = mensagemDoEvento({ tipo: "plano", texto: "1. cortar\n2. legenda" });
    expect(m.papel).toBe("ia");
    expect(m.texto).toContain("1. cortar");
  });
});
