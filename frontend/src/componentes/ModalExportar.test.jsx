import { describe, expect, it, vi } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { ModalExportar, ModalProgresso, escolherExportacao, rotuloExportado, urlExportado } from "./ModalExportar.jsx";
import { BarraModoMao, sairDoModoMao, versaoMaisNova } from "./VersaoIA.jsx";

const PROJ = { id: "p1", nome: "Meu vídeo", formato: "9:16" };
const RESULTADO = { largura: 1080, altura: 1920, duracao: 30, tamanho_mb: 12, encoder: "libx264" };

describe("exportação segue a seleção", () => {
  it("versão tocando na barra exporta a versão; sem versão, a exportação normal", () => {
    expect(escolherExportacao({ versaoIA: "v3", modoMao: null })).toEqual({ tipo: "versao", versao: "v3" });
    expect(escolherExportacao({ versaoIA: "v3", modoMao: { base: "v2" } }).tipo).toBe("versao");
    expect(escolherExportacao({ versaoIA: null, modoMao: { base: "v2" } })).toEqual({ tipo: "normal", modoMao: true });
    expect(escolherExportacao({ versaoIA: null, modoMao: null })).toEqual({ tipo: "normal", modoMao: false });
  });

  it("o resultado diz o que foi exportado", () => {
    expect(rotuloExportado({ ...RESULTADO, versao: "v3" }, PROJ)).toBe("Exportado: v3");
    expect(rotuloExportado(RESULTADO, { ...PROJ, modo_mao: { base: "v2" } })).toBe("Exportado: edição à mão");
    expect(rotuloExportado(RESULTADO, PROJ)).toBe("Exportado: Meu vídeo");
    expect(urlExportado({ versao: "v3" }, PROJ, 5)).toBe("/api/projetos/p1/agente/arquivo/versoes/v3/final.mp4?t=5");
    expect(urlExportado({}, PROJ, 5)).toBe("/api/projetos/p1/midia/render?t=5");
  });
});

describe("vídeo pronto cabe na janela", () => {
  const html = renderToStaticMarkup(
    <ModalProgresso tarefa={{ estado: "ok", resultado: { ...RESULTADO, versao: "v3" }, etapas: [] }}
      projeto={PROJ} aoFechar={() => {}} aoAbrirPasta={() => {}} aoNova={() => {}} />);

  it("painel com teto de 90vh em coluna e rodapé sempre visível", () => {
    expect(html).toMatch(/data-painel-exportar/);
    expect(html).toMatch(/class="[^"]*max-h-\[90vh\][^"]*flex-col|class="[^"]*flex-col[^"]*max-h-\[90vh\]/);
    expect(html).toContain("data-rodape-exportar");
    expect(html).toMatch(/class="[^"]*sticky bottom-0[^"]*"[^>]*data-rodape-exportar/);
    // os botões estão no rodapé, não no miolo que rola
    const rodape = html.slice(html.indexOf("data-rodape-exportar"));
    expect(rodape).toContain("Abrir pasta");
    expect(rodape).toContain("Concluir");
  });

  it("o vídeo encolhe (altura calculada, contain, min-h-0) e o texto mostra a versão", () => {
    expect(html).toMatch(/<video[^>]*class="[^"]*max-h-\[calc\(90vh-240px\)\][^"]*object-contain/);
    expect(html).toMatch(/<video[^>]*min-h-0/);
    expect(html).toContain("Exportado: v3");
    expect(html).toContain("versoes/v3/final.mp4");
  });

  it("o modal de opções diz o que vai sair", () => {
    const h = renderToStaticMarkup(<ModalExportar projeto={PROJ} versao="v3" aoFechar={() => {}} aoExportar={() => {}} />);
    expect(h).toContain("Vai exportar a v3");
    expect(h).toContain("max-h-[90vh]");
  });
});

describe("sair do modo à mão", () => {
  it("a barra mostra o botão de sair", () => {
    const h = renderToStaticMarkup(<BarraModoMao modo={{ base: "v2" }} aoSalvar={() => {}} aoSair={() => {}} />);
    expect(h).toContain("data-sair-mao");
    expect(h).toContain("Sair do modo à mão");
  });

  it("chama a API, avisa o que salvou e mostra a versão mais nova", async () => {
    const versoes = [{ versao: "v2" }, { versao: "v10" }, { versao: "v11", sem_render: true }];
    const api = { sairModoMao: vi.fn().mockResolvedValue({ projeto: { id: "p1" }, versoes, salvou: "v11" }) };
    const r = await sairDoModoMao(api, "p1");
    expect(api.sairModoMao).toHaveBeenCalledWith("p1");
    expect(r.projeto).toEqual({ id: "p1" });
    expect(r.aviso).toBe("Suas mudanças foram salvas como v11 à mão");
    expect(r.mostrar).toBe("v10");
  });

  it("sem mudanças não avisa nada", async () => {
    const api = { sairModoMao: vi.fn().mockResolvedValue({ projeto: { id: "p1" }, versoes: [{ versao: "v1" }], salvou: null }) };
    const r = await sairDoModoMao(api, "p1");
    expect(r.aviso).toBeNull();
    expect(r.mostrar).toBe("v1");
    expect(versaoMaisNova([])).toBeNull();
  });
});
