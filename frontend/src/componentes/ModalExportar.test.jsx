import { describe, expect, it, vi } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import {
  ModalExportar, ModalProgresso, escolherExportacao, estimativaExportar, nomeArquivoExportado,
  opcoesFps, rotuloExportado, salvarComo, tituloExportando, urlExportado,
} from "./ModalExportar.jsx";
import { AvisoProjetoAntigo } from "./AvisoProjetoAntigo.jsx";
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

  it("versão EXPORTADA mostra o render bom, não o final.mp4 de conferência da versão", () => {
    expect(urlExportado({ versao: "v3", exportado: true }, PROJ, 5)).toBe("/api/projetos/p1/midia/render?t=5");
  });

  it("mostra onde o vídeo foi salvo na Área de Trabalho", () => {
    const html = renderToStaticMarkup(
      <ModalProgresso tarefa={{ estado: "ok", etapas: [],
        resultado: { ...RESULTADO, versao: "v3", exportado: true, copia_cliente: "C:\\Users\\x\\Desktop\\VOX Exportados\\Meu vídeo-v3.mp4" } }}
        projeto={PROJ} versao="v3" aoFechar={() => {}} aoAbrirPasta={() => {}} aoNova={() => {}} />,
    );
    expect(html).toContain("data-copia-cliente");
    expect(html).toContain("VOX Exportados");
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

describe("opções de exportação", () => {
  const modal = (props) => renderToStaticMarkup(
    <ModalExportar aoFechar={() => {}} aoExportar={() => {}} {...props} />);

  it("FPS padrão é o original; qualidade padrão é Alta (CRF 20)", () => {
    const h = modal({ projeto: { ...PROJ, video: { fps: 29.97, duracao: 30 } } });
    expect(h).toMatch(/<option value="" selected="">Original \(30\)<\/option>/);
    expect(h).toMatch(/<option value="alta" selected="">Alta \(CRF 20\)<\/option>/);
    for (const r of ["Máxima (CRF 18)", "Média", "Rápida"]) expect(h).toContain(r);
    expect(h).not.toContain("libx264");
  });

  it("60 só aparece quando o original tem 60 quadros", () => {
    expect(opcoesFps({ video: { fps: 30 } }).map((o) => o.v)).not.toContain("60");
    expect(opcoesFps({ video: { fps: 59.94 } }).map((o) => o.v)).toContain("60");
    expect(modal({ projeto: { ...PROJ, video: { fps: 30 } } })).not.toContain('value="60"');
    const h60 = modal({ projeto: { ...PROJ, video: { fps: 60 } } });
    expect(h60).toContain("30 (recomendado para Reels)");
    expect(h60).toContain('value="60"');
  });

  it("acima de 30 fps (iPhone 120) o padrão é 30, com 60 como opção", () => {
    const o = opcoesFps({ video: { fps: 120 } });
    expect(o[0]).toEqual({ v: "30", r: "30 (recomendado para Reels)" });
    expect(o.map((x) => x.v)).toContain("60");
    expect(opcoesFps({ video: { fps: 30 } })[0].v).toBe("");          // até 30: o original
  });

  it("Salvar como... pede ao VOX a janela do Windows e copia o vídeo", async () => {
    const { salvarNoComputador } = await import("./ModalExportar.jsx");
    const buscar = vi.fn().mockResolvedValue({ ok: true, json: async () => ({ ok: true, caminho: "C:/x/Ok.mp4" }) });
    expect(await salvarNoComputador("p1", "v3", "Ok-v3.mp4", buscar)).toEqual({ caminho: "C:/x/Ok.mp4" });
    expect(buscar.mock.calls[0][0]).toBe("/api/projetos/p1/salvar-como");
    expect(JSON.parse(buscar.mock.calls[0][1].body)).toEqual({ versao: "v3", nome: "Ok-v3.mp4" });
    const cancelou = vi.fn().mockResolvedValue({ ok: true, json: async () => ({ ok: false, cancelado: true }) });
    expect(await salvarNoComputador("p1", null, "a.mp4", cancelou)).toEqual({ cancelado: true });
  });

  it("estimativa antes de exportar", () => {
    expect(estimativaExportar(30, null)).toBe("cerca de 3 min");
    expect(estimativaExportar(30, { tempo_por_segundo: 1 })).toBe("menos de 1 min");
    expect(estimativaExportar(61, { tempo_por_segundo: 1 })).toBe("cerca de 2 min");
    const h = modal({ projeto: { ...PROJ, video: { fps: 30, duracao: 100 } }, versao: "v3", duracaoVersao: 20,
      capacidades: { tempo_por_segundo: 6, aviso_cliente: "Seu computador tem placa de vídeo." } });
    expect(h).toContain("cerca de 2 min");
    expect(h).toContain("Seu computador tem placa de vídeo.");
    expect(modal({ projeto: PROJ })).toContain("Este computador vai usar o processador");
  });

  it("título Exportando: v3 antes e durante", () => {
    expect(tituloExportando("v3", PROJ)).toBe("Exportando: v3");
    expect(tituloExportando(null, { ...PROJ, modo_mao: { base: "v2" } })).toBe("Exportando: edição à mão");
    expect(tituloExportando(null, PROJ)).toBe("Exportando: Meu vídeo");
    expect(modal({ projeto: PROJ, versao: "v3" })).toContain("Exportando: v3");
    const durante = renderToStaticMarkup(<ModalProgresso tarefa={{ estado: "rodando", etapas: [], progresso: 0.3 }}
      projeto={PROJ} versao="v3" aoFechar={() => {}} />);
    expect(durante).toContain("Exportando: v3");
  });
});

describe("conferência do arquivo exportado", () => {
  const modal = (resultado) => renderToStaticMarkup(
    <ModalProgresso tarefa={{ estado: "ok", resultado, etapas: [] }}
      projeto={PROJ} aoFechar={() => {}} aoAbrirPasta={() => {}} aoNova={() => {}} />);

  it("diferença achada aparece escrita, como alerta, com o que fazer", () => {
    const h = modal({ ...RESULTADO, conferencia: ["o áudio termina 0,40 s antes do vídeo"] });
    expect(h).toContain("data-conferencia");
    expect(h).toContain('role="alert"');
    expect(h).toContain("uma diferença");
    expect(h).toContain("o áudio termina 0,40 s antes do vídeo");
    expect(h).toContain("Assista o vídeo antes de enviar");
  });

  it("várias diferenças são contadas", () => {
    const h = modal({ ...RESULTADO, conferencia: ["a", "b"] });
    expect(h).toContain("2 diferenças");
  });

  it("arquivo que bate não mostra aviso nenhum", () => {
    expect(modal({ ...RESULTADO, conferencia: [] })).not.toContain("data-conferencia");
    expect(modal(RESULTADO)).not.toContain("data-conferencia");
  });
});

describe("salvar como", () => {
  it("o vídeo pronto tem Salvar como... no rodapé, ao lado de Abrir pasta", () => {
    const h = renderToStaticMarkup(
      <ModalProgresso tarefa={{ estado: "ok", resultado: { ...RESULTADO, versao: "v3" }, etapas: [] }}
        projeto={PROJ} aoFechar={() => {}} aoAbrirPasta={() => {}} aoNova={() => {}} />);
    const rodape = h.slice(h.indexOf("data-rodape-exportar"));
    expect(rodape).toContain("Salvar como...");
    expect(rodape.indexOf("Abrir pasta")).toBeLessThan(rodape.indexOf("Salvar como..."));
    // um botão de verdade (a janela do VOX não tem o download do navegador)
    expect(rodape).toMatch(/<button[^>]*data-salvar-como/);
  });

  it("usa a janela de salvar quando existe e grava o MP4", async () => {
    expect(nomeArquivoExportado({ versao: "v3" }, { nome: 'a/b:c' })).toBe("abc-v3.mp4");
    const escrita = { write: vi.fn(), close: vi.fn() };
    const janela = { showSaveFilePicker: vi.fn().mockResolvedValue({ createWritable: async () => escrita }) };
    const blob = new Blob(["x"]);
    const f = vi.spyOn(globalThis, "fetch").mockResolvedValue({ ok: true, blob: async () => blob });
    expect(await salvarComo("/u.mp4", "n.mp4", janela)).toBe("salvo");
    expect(janela.showSaveFilePicker.mock.calls[0][0].suggestedName).toBe("n.mp4");
    expect(f).toHaveBeenCalledWith("/u.mp4");
    expect(escrita.write).toHaveBeenCalledWith(blob);
    expect(escrita.close).toHaveBeenCalled();
    f.mockRestore();
  });
});

describe("projeto antigo da edição à mão", () => {
  it("mostra o aviso e o botão que abre o projeto original", () => {
    const info = { projeto: "p9", versao: "v4", texto: "Esta edição continua no projeto Meu vídeo (v4)." };
    const h = renderToStaticMarkup(<AvisoProjetoAntigo info={info} aoAbrir={() => {}} />);
    expect(h).toContain("data-aviso-projeto-antigo");
    expect(h).toContain(info.texto);
    expect(h).toContain("Abrir no projeto original");
    expect(renderToStaticMarkup(<AvisoProjetoAntigo info={null} />)).toBe("");
  });
});

describe("Exportação (C): opções do modal na versão e encoder fora do topo", () => {
  it("exportarVersao envia fps/qualidade/hardware escolhidos no modal", async () => {
    const { api } = await import("../api.js");
    const chamadas = [];
    const f = vi.spyOn(globalThis, "fetch").mockImplementation(async (url, opc) => {
      chamadas.push([url, JSON.parse(opc.body)]);
      return { ok: true, headers: { get: () => "application/json" }, json: async () => ({ id: "t1" }) };
    });
    await api.exportarVersao("p1", "v3", { fps: 24, qualidade: "maxima", hardware: "auto" });
    await api.exportarVersao("p1", "v3");
    expect(chamadas[0][0]).toBe("/api/projetos/p1/agente/exportar-versao");
    expect(chamadas[0][1]).toEqual({ versao: "v3", fps: 24, qualidade: "maxima", hardware: "auto" });
    expect(chamadas[1][1]).toEqual({ versao: "v3", fps: null, qualidade: null, hardware: "auto" });
    f.mockRestore();
  });

  it("a barra do topo não mostra o nome do encoder", async () => {
    const { Cabecalho } = await import("../App.jsx");
    const h = renderToStaticMarkup(
      <Cabecalho saude={{ ok: true, encoder: "libx264 (CPU)" }} projeto={PROJ} sujo={false} salvando={false}
        navegavel={{ atras: false, frente: false }} andarHistorico={() => {}} configIA={null}
        aoSalvar={() => {}} aoExportar={() => {}} aoConfigurar={() => {}} aoRenomear={() => {}}
        atualizacao={null} gaveta={null} aoGaveta={() => {}} />);
    expect(h).toContain("data-barra-topo");
    expect(h).not.toContain("libx264");
  });

  it("Configurações tem a seção recolhida Detalhes técnicos", async () => {
    const { DetalhesTecnicos } = await import("./PainelConfig.jsx");
    const h = renderToStaticMarkup(<DetalhesTecnicos api={{ capacidades: () => new Promise(() => {}) }} />);
    expect(h).toContain("<details");
    expect(h).toContain("Detalhes técnicos");
    expect(h).toContain("data-detalhes-tecnicos");
  });
});
describe("contador da exportação", () => {
  it("mostra o tempo correndo, o que já saiu do vídeo e quanto falta", async () => {
    const { textoContador } = await import("./ModalExportar.jsx");
    const t = { render_inicio: 1000, render_total_s: 30, render_feito_s: 8.2, eta_s: 230 };
    expect(textoContador(t, 1135)).toBe("⏱ 02:15 · 8,2 s de 30,0 s do vídeo · faltam ~4 min");
    expect(textoContador({ ...t, eta_s: null, render_feito_s: 0 }, 1010))
      .toBe("⏱ 00:10 · 0,0 s de 30,0 s do vídeo · calculando quanto falta…");
    expect(textoContador({ ...t, eta_s: 40 }, 1001)).toContain("falta menos de 1 min");
    expect(textoContador(null, 0)).toBeNull();
  });
});

describe("exportar uma parte", () => {
  const COM_SERIE = { ...PROJ, video: { duracao: 35.36, fps: 30 }, cortes: [], serie: { pontos: [14.3] } };
  const modal = (extra = {}) => renderToStaticMarkup(
    <ModalExportar projeto={COM_SERIE} capacidades={{}} aoFechar={() => {}} aoExportar={() => {}} {...extra} />);

  it("com 2 partes o modal oferece vídeo inteiro e cada parte com a duração", () => {
    const h = modal();
    expect(h).toContain("data-exportar-partes");
    expect(h).toContain("Vídeo inteiro");
    expect(h).toContain("PARTE 1 · 0:14");
    expect(h).toContain("PARTE 2 · 0:21");
    expect(h).toContain("FINALIZAR E GERAR VÍDEO");           // o padrão continua sendo o vídeo inteiro
  });

  it("sem série, ou exportando uma versão da IA, a escolha não aparece", () => {
    expect(modal({ projeto: { ...COM_SERIE, serie: {} } })).not.toContain("data-exportar-partes");
    expect(modal({ versao: "v2", duracaoVersao: 20 })).not.toContain("data-exportar-partes");
  });

  it("o resultado de uma parte: rótulo, endereço do arquivo e nome para salvar", () => {
    const r = { ...RESULTADO, parte: 2 };
    expect(rotuloExportado(r, PROJ)).toBe("Exportado: Meu vídeo, parte 2");
    expect(urlExportado(r, PROJ, 5)).toBe("/api/projetos/p1/midia/render?parte=2&t=5");
    expect(nomeArquivoExportado(r, PROJ)).toBe("Meu vídeo-parte-2.mp4");
    expect(nomeArquivoExportado(RESULTADO, PROJ)).toBe("Meu vídeo-final.mp4");
  });
});

describe("exportar todas as partes", () => {
  const COM_SERIE = { ...PROJ, video: { duracao: 35.36, fps: 30 }, cortes: [], serie: { pontos: [14.3, 28.6667] } };
  const LOTE = [
    { ...RESULTADO, arquivo: "Meu-video-parte-1.mp4", parte: 1, duracao: 14.3 },
    { ...RESULTADO, arquivo: "Meu-video-parte-2.mp4", parte: 2, duracao: 14.4 },
    { ...RESULTADO, arquivo: "Meu-video-parte-3.mp4", parte: 3, duracao: 6.7 },
  ];
  const progresso = (tarefa) => renderToStaticMarkup(
    <ModalProgresso tarefa={tarefa} projeto={COM_SERIE} aoFechar={() => {}} aoAbrirPasta={() => {}} aoNova={() => {}} />);

  it("o modal oferece 'Todas as partes (3 arquivos)' ao lado do vídeo inteiro e de cada parte", () => {
    const h = renderToStaticMarkup(<ModalExportar projeto={COM_SERIE} capacidades={{}} aoFechar={() => {}} aoExportar={() => {}} />);
    expect(h).toContain("Todas as partes (3 arquivos)");
    expect(h).toContain("Vídeo inteiro");
    expect(h).toContain("PARTE 3 · 0:06");
  });

  it("o rótulo do resultado conta as partes", () => {
    expect(rotuloExportado({ lote: LOTE }, PROJ)).toBe("Exportado: Meu vídeo, 3 partes");
  });

  it("pronto: uma linha por arquivo, cada uma com Salvar como, e sem o vídeo único", () => {
    const h = progresso({ estado: "ok", progresso: 1, etapas: [], resultado: { lote: LOTE } });
    expect(h).toContain("data-lote-pronto");
    for (const n of [1, 2, 3]) expect(h).toContain(`data-parte-pronta="${n}"`);
    expect(h).toContain("Meu-video-parte-2.mp4");
    expect((h.match(/Salvar como\.\.\./g) || []).length).toBe(3);        // um por arquivo; o do rodapé não aparece
    expect(h).not.toContain("data-video-exportado");
  });

  it("rodando: o título mostra a parte atual", () => {
    const h = progresso({ estado: "rodando", progresso: 0.4, etapas: [], lote: { atual: 2, total: 3, feitos: [LOTE[0]] } });
    expect(h).toContain("Parte 2 de 3");
  });

  it("erro no meio: diz quais partes já saíram", () => {
    const h = progresso({ estado: "erro", erro: "Parte 2: ffmpeg caiu", etapas: [], lote: { atual: 2, total: 3, feitos: [LOTE[0]] } });
    expect(h).toContain("Parte 2: ffmpeg caiu");
    expect(h).toContain("data-lote-feitas");
    expect(h).toContain("parte 1");
  });

  it("vídeo único (sem lote) segue como antes: vídeo e Salvar como do rodapé", () => {
    const h = progresso({ estado: "ok", progresso: 1, etapas: [], resultado: RESULTADO });
    expect(h).toContain("data-video-exportado");
    expect(h).toContain("data-salvar-como");
    expect(h).not.toContain("data-lote-pronto");
  });
});

describe("cancelar a exportação", () => {
  const prog = (tarefa, extra = {}) => renderToStaticMarkup(
    <ModalProgresso tarefa={tarefa} projeto={PROJ} aoFechar={() => {}} aoAbrirPasta={() => {}} aoNova={() => {}} aoCancelar={() => {}} {...extra} />);

  it("rodando: botão Cancelar; no lote, 'Cancelar o lote'", () => {
    expect(prog({ estado: "rodando", progresso: 0.3, etapas: [] })).toContain("data-rodape-cancelar");
    expect(prog({ estado: "rodando", progresso: 0.3, etapas: [] })).toMatch(/>Cancelar</);
    expect(prog({ estado: "rodando", progresso: 0.3, etapas: [], lote: { atual: 1, total: 2, feitos: [] } })).toContain("Cancelar o lote");
  });

  it("sem aoCancelar (versão da IA, por exemplo) o botão não aparece", () => {
    expect(prog({ estado: "rodando", progresso: 0.3, etapas: [] }, { aoCancelar: undefined })).not.toContain("data-rodape-cancelar");
  });

  it("pronto, erro e cancelada não têm botão de cancelar", () => {
    expect(prog({ estado: "ok", progresso: 1, etapas: [], resultado: RESULTADO })).not.toContain("data-rodape-cancelar");
    expect(prog({ estado: "erro", erro: "x", etapas: [] })).not.toContain("data-rodape-cancelar");
    expect(prog({ estado: "cancelada", etapas: [] })).not.toContain("data-rodape-cancelar");
  });

  it("cancelada: título próprio, o que ficou pronto e Fechar; sem barra de progresso", () => {
    const h = prog({ estado: "cancelada", etapas: [], mensagem: "Cancelado na parte 2 de 3",
      lote: { atual: 2, total: 3, feitos: [{ parte: 1, arquivo: "v-parte-1.mp4" }] } });
    expect(h).toContain("EXPORTAÇÃO CANCELADA");
    expect(h).toContain("data-cancelada");
    expect(h).toContain("Cancelado na parte 2 de 3");
    expect(h).toContain("v-parte-1.mp4");
    expect(h).toContain("Abrir pasta");
    expect(h).toContain("Fechar");
    expect(h).not.toContain("PREPARANDO SEU VÍDEO");
  });

  it("cancelada sem nada pronto: sem 'Abrir pasta' e sem lista", () => {
    const h = prog({ estado: "cancelada", etapas: [] });
    expect(h).not.toContain("Abrir pasta");
    expect(h).not.toContain("data-lote-feitas");
    expect(h).toContain("A exportação foi cancelada.");
  });
});
