import { describe, expect, it } from "vitest";
import {
  AVISO_PREVIA, MAX_PASSOS, aoPerderConexao, aplicarEvento, deveReconectar, estadoInicial, tituloDaFase,
} from "./apresentacao.js";

const rodar = (eventos, e0 = estadoInicial()) => eventos.reduce(aplicarEvento, e0);

describe("aplicarEvento", () => {
  it("começa conectando, sem nada", () => {
    expect(estadoInicial()).toMatchObject({ fase: "conectando", passos: [], versoes: 0 });
  });

  it("sem rodada (fim com sem_rodada) vira 'vazio', não 'terminou'", () => {
    expect(rodar([{ tipo: "fim", uso: null, versoes: [], sem_rodada: true }]).fase).toBe("vazio");
  });

  it("reconectado liga o ao vivo; etapa não vaza o rótulo do operador; passos acumulam", () => {
    const s = rodar([
      { tipo: "reconectado", pedido: "texto cru da operadora", desde: 3 },
      { tipo: "etapa", rotulo: "rodando: ffmpeg -i C:\\Users\\leona\\x.mov" },
      { tipo: "passo", texto: "Cortei 4 pausas" },
    ]);
    expect(s.fase).toBe("ao-vivo");
    expect(JSON.stringify(s)).not.toMatch(/ffmpeg|leona|operadora/);
    expect(s.passos).toEqual(["Cortei 4 pausas"]);
  });

  it("passo repetido em seguida não duplica; só os últimos MAX_PASSOS ficam", () => {
    const evs = Array.from({ length: MAX_PASSOS + 3 }, (_, i) => ({ tipo: "passo", texto: "passo " + i }));
    const s = rodar([{ tipo: "passo", texto: "igual" }, { tipo: "passo", texto: "igual" }, ...evs]);
    expect(s.passos).toHaveLength(MAX_PASSOS);
    expect(s.passos[MAX_PASSOS - 1]).toBe("passo " + (MAX_PASSOS + 2));
    expect(rodar([{ tipo: "passo", texto: "igual" }, { tipo: "passo", texto: "igual" }]).passos).toEqual(["igual"]);
  });

  it("versão entregue conta e aparece como passo com texto próprio", () => {
    const s = rodar([{ tipo: "versao", texto: "qualquer coisa interna", versao: "v1", arquivo: "x.mp4" }]);
    expect(s.versoes).toBe(1);
    expect(s.passos).toEqual(["Versão 1 pronta"]);
  });

  it("fim com versões: terminou; cancelado seguido de fim (como o servidor manda): continua cancelado", () => {
    expect(rodar([{ tipo: "versao", texto: "v1" }, { tipo: "fim", uso: { usd: 0.3 }, versoes: [] }]).fase).toBe("terminou");
    expect(rodar([{ tipo: "etapa" }, { tipo: "cancelado" }, { tipo: "fim", versoes: [] }]).fase).toBe("cancelado");
  });

  it("erro sem nenhuma versão entregue: falhou, sem expor o texto do erro", () => {
    const s = rodar([{ tipo: "etapa" }, { tipo: "erro", texto: "chave inválida sk-ant-123" }, { tipo: "fim", versoes: [] }]);
    expect(s.fase).toBe("falhou");
    expect(JSON.stringify(s)).not.toMatch(/sk-ant|chave/);
    expect(tituloDaFase(s)).toBe("A edição não terminou");
    // com versão já entregue o erro não derruba o resultado
    expect(rodar([{ tipo: "versao" }, { tipo: "erro", texto: "x" }, { tipo: "fim", versoes: [] }]).fase).toBe("terminou");
  });

  it("sondar depois do fim (sem_rodada) não apaga o resultado; reconectado começa outra edição", () => {
    const fim = rodar([{ tipo: "versao" }, { tipo: "fim", versoes: [] }]);
    expect(aplicarEvento(fim, { tipo: "fim", sem_rodada: true }).fase).toBe("terminou");
    expect(aplicarEvento(fim, { tipo: "reconectado", pedido: "outro" }).fase).toBe("ao-vivo");
    expect(aplicarEvento(fim, { tipo: "reconectado", pedido: "outro" }).passos).toEqual([]);
  });

  it("NÃO vaza o que é interno: quadro, texto corrido, erro técnico, uso e custo ficam de fora", () => {
    const s = rodar([
      { tipo: "reconectado", pedido: "p" },
      { tipo: "quadro", texto: "quadro de conferência", arquivo: "q.png", t: 3 },
      { tipo: "texto", delta: "pensando em voz alta" },
      { tipo: "erro", texto: "Traceback ... sk-ant-xxx" },
      { tipo: "aviso", texto: "teto de US$ 1 quase" },
      { tipo: "previa", texto: "prévia interna", arquivo: "p.mp4" },
    ]);
    expect(JSON.stringify(s)).not.toMatch(/quadro|Traceback|sk-ant|US\$|pensando em voz|interna/);
    expect(s.passos).toEqual([]);
  });

  it("evento inválido ou desconhecido não muda o estado", () => {
    const s = rodar([{ tipo: "etapa", rotulo: "a" }]);
    expect(aplicarEvento(s, null)).toBe(s);
    expect(aplicarEvento(s, { tipo: "coisa-nova" })).toBe(s);
  });

});

describe("conexão", () => {
  it("cair no meio da edição vira 'caiu' e pede reconexão; depois do fim a sondagem continua sem mudar a tela", () => {
    const meio = rodar([{ tipo: "reconectado", pedido: "p" }]);
    expect(aoPerderConexao(meio).fase).toBe("caiu");
    expect(deveReconectar("caiu")).toBe(true);
    const fim = rodar([{ tipo: "reconectado", pedido: "p" }, { tipo: "fim", versoes: [] }]);
    expect(aoPerderConexao(fim).fase).toBe("terminou");
    expect(deveReconectar("terminou")).toBe(true);
    expect(deveReconectar("cancelado")).toBe(true);
  });

  it("'vazio' continua tentando (a edição pode começar a qualquer momento)", () => {
    expect(deveReconectar("vazio")).toBe(true);
    expect(aoPerderConexao({ ...estadoInicial(), fase: "vazio" }).fase).toBe("vazio");
    expect(deveReconectar("ao-vivo")).toBe(false);
    expect(deveReconectar("conectando")).toBe(false);
  });
});

describe("tituloDaFase / aviso", () => {
  it("frases para o cliente", () => {
    expect(tituloDaFase({ fase: "ao-vivo", rotulo: "rodando: algo interno" })).toBe("Editando o seu vídeo");
    expect(tituloDaFase({ fase: "terminou", versoes: 1 })).toMatch(/proposta/);
    expect(tituloDaFase({ fase: "vazio" })).toMatch(/Aguardando/);
    expect(tituloDaFase({ fase: "caiu" })).toMatch(/Reconectando/);
  });

  it("o aviso de prévia está escrito como combinado", () => {
    expect(AVISO_PREVIA).toBe("Prévia: ainda não é a versão final");
  });
});

describe("passos com caminho de arquivo", () => {
  it("um passo que cita caminho do Windows é descartado mesmo sem prefixo de ferramenta", () => {
    const s = rodar([{ tipo: "passo", texto: "Salvei em C:\\Users\\leona\\projeto" }, { tipo: "passo", texto: "Cortei pausas" }]);
    expect(s.passos).toEqual(["Cortei pausas"]);
  });
});

describe("progresso do render", () => {
  it("não empilha passo nem muda o estado (só o rótulo ao vivo da tela usa)", () => {
    const antes = aplicarEvento(estadoInicial(), { tipo: "passo", texto: "renderizando a versão v1" });
    const depois = aplicarEvento(antes, { tipo: "progresso", texto: "renderizando: 37%", pct: 37 });
    expect(depois).toBe(antes);
  });
});
