import { describe, expect, it, vi } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";

// sem DOM na bateria: os hooks viram estado fixo para chamar o componente
// direto e disparar o onClick/onSubmit de verdade da árvore que ele devolve
vi.mock("react", async (orig) => {
  const r = await orig();
  return { ...r, useState: (v) => [typeof v === "function" ? v() : v, () => {}], useEffect: () => {} };
});

const { default: GaleriaModelos, pedidoDoCard } = await import("./GaleriaModelos.jsx");
const { BarraVersoes, SalvarEstilo } = await import("./VersaoIA.jsx");
const { deveEnviarSozinho } = await import("./EditarComIA.jsx");

/** Todos os elementos da árvore (sem renderizar componentes filhos). */
function achar(el, ok, out = []) {
  if (!el || typeof el !== "object") return out;
  if (Array.isArray(el)) { el.forEach((x) => achar(x, ok, out)); return out; }
  if (ok(el)) out.push(el);
  achar(el.props?.children, ok, out);
  return out;
}

const MODELOS = [{ id: "juridico", nome: "Jurídico premium", descricao: "sóbrio", tema: {}, marca: {} }];
const MEUS = [{ id: "meu-estilo-1-abc123", nome: "Meu estilo 1", criado_em: "2026-10-12T10:00:00", miniatura: "miniatura.jpg" },
  { id: "sem-capa-def456", nome: "Sem capa", criado_em: "2026-10-11T10:00:00", miniatura: null }];

describe("galeria de modelos: Prontos e Meus estilos", () => {
  it("mostra as duas seções, os meus estilos com miniatura", () => {
    const html = renderToStaticMarkup(<GaleriaModelos modelos={MODELOS} estilos={[]} meusEstilos={MEUS}
      aoPedir={() => {}} miniaturaEstilo={(id) => `/api/estilos-meus/${id}/miniatura`} />);
    expect(html).toContain(">Prontos<");
    expect(html).toContain("Meus estilos");
    expect(html).toContain('data-modelo="juridico"');
    expect(html).toContain('data-meu-estilo="meu-estilo-1-abc123"');
    expect(html).toContain('src="/api/estilos-meus/meu-estilo-1-abc123/miniatura"');
    expect(html).toContain("sem capa");
  });

  it("sem estilos salvos, explica como salvar", () => {
    const html = renderToStaticMarkup(<GaleriaModelos modelos={MODELOS} estilos={[]} meusEstilos={[]} aoPedir={() => {}} />);
    expect(html).toContain("data-meus-estilos-vazio");
    expect(html).toContain("Salvar como meu estilo");
  });

  it("clicar num estilo ou num modelo pede ao agente (não aplica pelas ferramentas do app)", () => {
    const aoPedir = vi.fn();
    const arvore = GaleriaModelos({ modelos: MODELOS, estilos: [], meusEstilos: MEUS, aoPedir, aoSalvar: () => {} });
    const botaoMeu = achar(arvore, (e) => e.type === "button" && String(e.props?.title || "").startsWith("Pede ao Editar"))[0];
    botaoMeu.props.onClick();
    expect(aoPedir).toHaveBeenLastCalledWith("aplica o estilo Meu estilo 1");
    const cartao = achar(arvore, (e) => e.props?.modelo?.id === "juridico")[0];
    cartao.props.aoAplicar();
    expect(aoPedir).toHaveBeenLastCalledWith("usa o modelo Jurídico premium");
    expect(pedidoDoCard("meu", "X")).toBe("aplica o estilo X");
  });
});

describe("Salvar como meu estilo (barra de versões)", () => {
  const V = [{ versao: "v1" }, { versao: "v2", origem: "mao", rotulo: "v2 à mão" }];

  it("só aparece com uma versão escolhida", () => {
    const sem = renderToStaticMarkup(<BarraVersoes versoes={V} atual={null} aoSalvarEstilo={() => {}}
      aoEscolher={() => {}} aoEditor={() => {}} aoAjustar={() => {}} />);
    expect(sem).not.toContain("Salvar como meu estilo");
    const com = renderToStaticMarkup(<BarraVersoes versoes={V} atual="v1" aoSalvarEstilo={() => {}}
      aoEscolher={() => {}} aoEditor={() => {}} aoAjustar={() => {}} />);
    expect(com).toContain("Salvar como meu estilo");
    const mao = renderToStaticMarkup(<BarraVersoes versoes={V} atual={null} base="v2" aoSalvarEstilo={() => {}}
      aoEscolher={() => {}} aoEditor={() => {}} aoAjustar={() => {}} />);
    expect(mao).toContain("Salvar como meu estilo");
  });

  it("pede o nome e salva a versão escolhida com ele", () => {
    const aoSalvarEstilo = vi.fn();
    const arvore = BarraVersoes({ versoes: V, atual: "v1", aoSalvarEstilo, nomeInicial: "  Meu estilo 1 ",
      aoEscolher: () => {}, aoEditor: () => {}, aoAjustar: () => {} });
    const se = achar(arvore, (e) => e.type === SalvarEstilo)[0];
    expect(se.props.versao).toBe("v1");
    const form = se.type(se.props);
    expect(form.type).toBe("form");
    expect(achar(form, (e) => e.type === "input")[0].props.placeholder).toBe("nome do estilo");
    form.props.onSubmit({ preventDefault: () => {} });
    expect(aoSalvarEstilo).toHaveBeenCalledWith("v1", "Meu estilo 1");
  });
});

describe("Editar com IA envia sozinho o pedido com `enviar`", () => {
  const p = { texto: "aplica o estilo Meu estilo 1", enviar: true, em: 7 };
  it("só depois de carregar a conversa, sem rodada, uma vez", () => {
    expect(deveEnviarSozinho(p, null, { carregou: true, rodando: false })).toBe(true);
    expect(deveEnviarSozinho(p, null, { carregou: false, rodando: false })).toBe(false);
    expect(deveEnviarSozinho(p, null, { carregou: true, rodando: true })).toBe(false);
    expect(deveEnviarSozinho(p, 7, { carregou: true, rodando: false })).toBe(false);
    expect(deveEnviarSozinho({ texto: "só preenche" }, null, { carregou: true, rodando: false })).toBe(false);
  });
});
