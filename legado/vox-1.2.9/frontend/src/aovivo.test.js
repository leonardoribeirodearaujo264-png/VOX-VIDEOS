import { describe, expect, it } from "vitest";
import {
  assinaturas, fatiarSSE, fundirPatch, linhaDeStatus, novidades, rotuloLocal,
} from "./aovivo.js";

/**
 * O que a pessoa VÊ quando a IA edita.
 *
 * Os três pedaços testados aqui são os que podem quebrar calados: um quadro
 * de SSE partido pelo TCP não dá erro, só desaparece — e com ele a ação que a
 * timeline deveria mostrar; um patch mal fundido guarda no passo de desfazer
 * um estado que nunca esteve na tela; e uma assinatura mal montada acende a
 * timeline inteira (ou nada).
 */

describe("fatiarSSE", () => {
  it("lê os quadros completos e devolve o que ficou pela metade", () => {
    const buf = 'data: {"tipo":"etapa","rotulo":"a"}\n\n'
      + 'data: {"tipo":"acao"}\n\n'
      + 'data: {"tipo":"fi';
    const { eventos, resto } = fatiarSSE(buf);
    expect(eventos.map((e) => e.tipo)).toEqual(["etapa", "acao"]);
    expect(resto).toBe('data: {"tipo":"fi');
  });

  it("junta o quadro que chegou em dois pedaços", () => {
    // é o caso real: o leitor entrega o que o TCP trouxe, não quadros
    const a = fatiarSSE('data: {"tipo":"ac');
    expect(a.eventos).toEqual([]);
    const b = fatiarSSE(a.resto + 'ao","ferramenta":"x"}\n\n');
    expect(b.eventos).toEqual([{ tipo: "acao", ferramenta: "x" }]);
    expect(b.resto).toBe("");
  });

  it("ignora quadro com JSON inválido em vez de derrubar a rodada", () => {
    const { eventos } = fatiarSSE('data: {quebrado\n\ndata: {"tipo":"fim"}\n\n');
    expect(eventos).toEqual([{ tipo: "fim" }]);
  });
});

describe("fundirPatch", () => {
  it("acumula os patches da rodada", () => {
    let a = fundirPatch({}, { cortes: [1] });
    a = fundirPatch(a, { legenda: { estilo: "14-hormozi-pro" } });
    expect(a).toEqual({ cortes: [1], legenda: { estilo: "14-hormozi-pro" } });
  });

  it("funde dentro do mesmo campo em vez de substituir", () => {
    const a = fundirPatch(
      { legenda: { estilo: "x", ativa: true } }, { legenda: { estilo: "y" } });
    expect(a).toEqual({ legenda: { estilo: "y", ativa: true } });
  });

  it("dicionário VAZIO limpa, como no backend e no App", () => {
    // sem isto, trocar de estilo arrastaria os ajustes do estilo anterior
    const a = fundirPatch(
      { legenda: { estilo: "x", ajustes: { cor: "FF0000" } } },
      { legenda: { ajustes: {} } });
    expect(a.legenda.ajustes).toEqual({});
    expect(a.legenda.estilo).toBe("x");
  });

  it("array substitui, nunca funde", () => {
    // os cortes novos da IA SUBSTITUEM os de antes; fundir índice por índice
    // deixaria trechos velhos na timeline
    const a = fundirPatch({ cortes: [1, 2, 3] }, { cortes: [9] });
    expect(a.cortes).toEqual([9]);
  });

  it("não mexe no acumulado que recebeu", () => {
    const antes = { cortes: [1] };
    fundirPatch(antes, { cortes: [2] });
    expect(antes).toEqual({ cortes: [1] });
  });
});

describe("linhaDeStatus", () => {
  it("mostra a contagem só quando ela existe de verdade", () => {
    expect(linhaDeStatus({ rotulo: "analisando o áudio" }))
      .toBe("analisando o áudio…");
    expect(linhaDeStatus({ rotulo: "cortando silêncios", i: 3, n: 12 }))
      .toBe("cortando silêncios 3/12…");
    // "1/1" seria só ruído
    expect(linhaDeStatus({ rotulo: "pondo a marca", i: 1, n: 1 }))
      .toBe("pondo a marca…");
  });

  it("sem rótulo não inventa frase", () => {
    expect(linhaDeStatus(null)).toBe("");
    expect(linhaDeStatus({})).toBe("");
  });
});

describe("rotuloLocal", () => {
  it("diz em português o que as ferramentas do navegador fazem", () => {
    expect(rotuloLocal("manter_trechos", { trechos: [[0, 1], [2, 3]] }))
      .toBe("aplicando 2 cortes na timeline");
    expect(rotuloLocal("manter_trechos", { trechos: [[0, 1]] }))
      .toBe("aplicando 1 corte na timeline");
    expect(rotuloLocal("dividir_em", { tempo: 12.34 }))
      .toBe("dividindo a timeline em 12.3s");
    expect(rotuloLocal("excluir_trecho", { id: "c0" }))
      .toBe("removendo um trecho");
  });

  it("nome desconhecido nunca sai com underscore na tela", () => {
    expect(rotuloLocal("coisa_nova_qualquer")).toBe("coisa nova qualquer");
  });
});

describe("projeto do backend com o local por cima", () => {
  // Uma ferramenta do navegador (manter_trechos) é aplicada no painel e salva
  // pelo caminho de patch, que espera 700ms. A retomada do laço sai antes
  // disso, e o backend monta o contexto lendo o project.json do disco — ainda
  // sem os cortes. Aplicar cru o `projeto` que volta no `fim` apagaria da tela
  // justamente os cortes que a IA acabou de fazer.
  it("os cortes do navegador sobrevivem a um projeto atrasado", () => {
    const doBackend = { id: "p1", cortes: [], legenda: { estilo: "x" } };
    const local = { cortes: [{ id: "ia0" }, { id: "ia1" }] };
    const x = fundirPatch(doBackend, local);
    expect(x.cortes).toHaveLength(2);
    expect(x.legenda.estilo).toBe("x");
  });

  it("o resultado continua sendo um projeto inteiro (tem id)", () => {
    // o App usa `x.id` como rede de proteção para SUBSTITUIR em vez de fundir
    expect(fundirPatch({ id: "p1", cortes: [] }, { cortes: [1] }).id).toBe("p1");
  });

  it("sem nada local, o projeto do backend passa intacto", () => {
    const doBackend = { id: "p1", cortes: [{ id: "c0" }] };
    expect(fundirPatch(doBackend, {})).toEqual(doBackend);
  });
});

// ------------------------------------------------------- destaque da tela --
const PROJETO = {
  elementos: [],
  cenas: [],
  legenda: { estilo: "14-hormozi-pro", ativa: true },
};

describe("destaque da timeline", () => {
  it("os cortes que a IA criou entram todos como novidade", () => {
    const antes = assinaturas(PROJETO, [{ id: "c0", inicio: 0, fim: 30 }], []);
    const depois = assinaturas(PROJETO, [
      { id: "ia0", inicio: 0, fim: 5 },
      { id: "ia1", inicio: 9, fim: 20 },
      { id: "ia2", inicio: 22, fim: 30 },
    ], []);
    expect(novidades(antes, depois).sort())
      .toEqual(["corte:ia0", "corte:ia1", "corte:ia2"]);
  });

  it("nada mudou, nada acende", () => {
    const faixas = [{ id: "c0", inicio: 0, fim: 30 }];
    const a = assinaturas(PROJETO, faixas, []);
    const b = assinaturas(PROJETO, faixas, []);
    expect(novidades(a, b)).toEqual([]);
  });

  it("mover a borda de um trecho acende só esse trecho", () => {
    const a = assinaturas(PROJETO, [
      { id: "c0", inicio: 0, fim: 10 }, { id: "c1", inicio: 10, fim: 30 }], []);
    const b = assinaturas(PROJETO, [
      { id: "c0", inicio: 0, fim: 12 }, { id: "c1", inicio: 10, fim: 30 }], []);
    expect(novidades(a, b)).toEqual(["corte:c0"]);
  });

  it("elemento que entra acende; o que já estava, não", () => {
    const p1 = { ...PROJETO, elementos: [{ id: "e1", icone: "seta", t0: 1, t1: 3 }] };
    const p2 = {
      ...PROJETO,
      elementos: [{ id: "e1", icone: "seta", t0: 1, t1: 3 },
        { id: "e2", icone: "fogo", t0: 4, t1: 6 }],
    };
    expect(novidades(assinaturas(p1, [], []), assinaturas(p2, [], [])))
      .toEqual(["el:e2"]);
  });

  it("trocar o estilo acende a trilha de legenda, não os quarenta blocos", () => {
    const a = assinaturas(PROJETO, [], [{}, {}, {}]);
    const b = assinaturas(
      { ...PROJETO, legenda: { estilo: "17-editorial", ativa: true } },
      [], [{}, {}, {}]);
    expect(novidades(a, b)).toEqual(["legenda"]);
  });

  it("desligar a legenda também conta como mudança", () => {
    const a = assinaturas(PROJETO, [], []);
    const b = assinaturas(
      { ...PROJETO, legenda: { estilo: "14-hormozi-pro", ativa: false } }, [], []);
    expect(novidades(a, b)).toEqual(["legenda"]);
  });

  it("item que sumiu não acende nada: não há o que destacar", () => {
    const a = assinaturas(PROJETO, [
      { id: "c0", inicio: 0, fim: 10 }, { id: "c1", inicio: 10, fim: 30 }], []);
    const b = assinaturas(PROJETO, [{ id: "c0", inicio: 0, fim: 10 }], []);
    expect(novidades(a, b)).toEqual([]);
  });

  it("primeira carga não acende nada: abrir o projeto não é edição", () => {
    expect(novidades(null, assinaturas(PROJETO, [
      { id: "c0", inicio: 0, fim: 30 }], []))).toEqual([]);
  });
});
