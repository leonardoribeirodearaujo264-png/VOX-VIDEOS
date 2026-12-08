import { describe, expect, it, vi } from "vitest";
import { comLote, exportarPartes, foiCancelada, rotuloDoLote } from "./loteDePartes.js";

describe("comLote / rotuloDoLote", () => {
  it("a barra é a do lote inteiro: partes prontas + o que a atual andou", () => {
    const t = comLote({ estado: "rodando", progresso: 0.5 }, { atual: 2, total: 4, feitos: [{ parte: 1 }] });
    expect(t.progresso).toBeCloseTo((1 + 0.5) / 4);
    expect(t.lote).toEqual({ atual: 2, total: 4, feitos: [{ parte: 1 }] });
  });

  it("progresso ausente ou fora da faixa não quebra a conta", () => {
    expect(comLote({}, { atual: 1, total: 2, feitos: [] }).progresso).toBe(0);
    expect(comLote({ progresso: 7 }, { atual: 1, total: 2, feitos: [] }).progresso).toBe(0.5);
    expect(comLote({ progresso: -1 }, { atual: 1, total: 2, feitos: [] }).progresso).toBe(0);
  });

  it("copia a lista de feitos (a tela não vê a lista mudar por baixo)", () => {
    const feitos = [];
    const t = comLote({}, { atual: 1, total: 2, feitos });
    feitos.push({ parte: 1 });
    expect(t.lote.feitos).toEqual([]);
  });

  it("rótulo", () => {
    expect(rotuloDoLote({ atual: 2, total: 3 })).toBe("Parte 2 de 3");
    expect(rotuloDoLote(null)).toBe("");
  });
});

describe("exportarPartes", () => {
  const ok = (n) => ({ estado: "ok", progresso: 1, resultado: { arquivo: `v-parte-${n}.mp4`, duracao: 10 + n } });

  it("exporta uma parte por vez, em ordem, e junta os resultados", async () => {
    const chamadas = [];
    const exportar = vi.fn(async (o) => { chamadas.push(o.parte); return { id: `t${o.parte}` }; });
    const acompanhar = vi.fn(async (id) => ok(Number(id.slice(1))));
    const r = await exportarPartes({ exportar, acompanhar, numeros: [1, 2, 3], opcoes: { qualidade: "alta" } });
    expect(chamadas).toEqual([1, 2, 3]);
    expect(exportar).toHaveBeenCalledWith({ qualidade: "alta", parte: 2 });          // as opções seguem em cada parte
    expect(r.estado).toBe("ok");
    expect(r.resultado.lote.map((x) => [x.parte, x.arquivo])).toEqual([[1, "v-parte-1.mp4"], [2, "v-parte-2.mp4"], [3, "v-parte-3.mp4"]]);
    expect(r.progresso).toBe(1);
  });

  it("nunca começa a próxima antes de a anterior terminar", async () => {
    const ordem = [];
    const exportar = async (o) => { ordem.push(`inicia ${o.parte}`); return { id: `t${o.parte}` }; };
    const acompanhar = async (id) => { await Promise.resolve(); ordem.push(`termina ${id}`); return ok(Number(id.slice(1))); };
    await exportarPartes({ exportar, acompanhar, numeros: [1, 2] });
    expect(ordem).toEqual(["inicia 1", "termina t1", "inicia 2", "termina t2"]);
  });

  it("para na primeira que falha, diz qual foi e guarda as que já saíram", async () => {
    const exportar = vi.fn(async (o) => ({ id: `t${o.parte}` }));
    const acompanhar = async (id) => (id === "t2" ? { estado: "erro", erro: "ffmpeg caiu" } : ok(Number(id.slice(1))));
    const r = await exportarPartes({ exportar, acompanhar, numeros: [1, 2, 3] });
    expect(exportar).toHaveBeenCalledTimes(2);                                       // a 3 nem começou
    expect(r.estado).toBe("erro");
    expect(r.erro).toBe("Parte 2: ffmpeg caiu");
    expect(r.lote.feitos.map((x) => x.parte)).toEqual([1]);
  });

  it("tarefa cancelada continua cancelada, sem erro inventado", async () => {
    const r = await exportarPartes({
      exportar: async () => ({ id: "t1" }), acompanhar: async () => ({ estado: "cancelada" }), numeros: [1, 2],
    });
    expect(r.estado).toBe("cancelada");
    expect(r.erro).toBeUndefined();
    expect(r.mensagem).toBe("Cancelado na parte 1 de 2");
  });

  it("o servidor encerra a exportação cancelada como 'erro: Cancelado...': vira cancelada, não falha", async () => {
    const r = await exportarPartes({
      exportar: async () => ({ id: "t1" }), numeros: [1, 2],
      acompanhar: async () => ({ estado: "erro", erro: "Cancelado: exportação cancelada; o arquivo pela metade foi apagado" }),
    });
    expect(r.estado).toBe("cancelada");
    expect(r.lote.feitos).toEqual([]);
  });

  it("cancelar ENTRE duas partes: a seguinte nem começa e a primeira fica em 'feitos'", async () => {
    let parar = false;
    const exportar = vi.fn(async (o) => ({ id: `t${o.parte}` }));
    const acompanhar = async (id) => { if (id === "t1") parar = true; return ok(Number(id.slice(1))); };
    const r = await exportarPartes({ exportar, acompanhar, numeros: [1, 2, 3], cancelado: () => parar });
    expect(exportar).toHaveBeenCalledTimes(1);
    expect(r.estado).toBe("cancelada");
    expect(r.lote.feitos.map((x) => x.parte)).toEqual([1]);
    expect(r.mensagem).toBe("Cancelado na parte 2 de 3");
  });

  it("cancelar durante a parte, mesmo que a tarefa volte como falha comum: continua sendo cancelamento", async () => {
    let parar = false;
    const r = await exportarPartes({
      exportar: async () => ({ id: "t1" }), numeros: [1, 2], cancelado: () => parar,
      acompanhar: async () => { parar = true; return { estado: "erro", erro: "ffmpeg terminou" }; },
    });
    expect(r.estado).toBe("cancelada");
  });

  it("cancelar antes de começar não chama o servidor", async () => {
    const exportar = vi.fn();
    const r = await exportarPartes({ exportar, acompanhar: vi.fn(), numeros: [1], cancelado: () => true });
    expect(exportar).not.toHaveBeenCalled();
    expect(r.estado).toBe("cancelada");
  });

  it("pedir para cancelar depois da última parte pronta não estraga o resultado", async () => {
    let parar = false;
    const r = await exportarPartes({
      exportar: async (o) => ({ id: `t${o.parte}` }), numeros: [1],
      acompanhar: async (id) => { parar = true; return ok(Number(id.slice(1))); }, cancelado: () => parar,
    });
    expect(r.estado).toBe("ok");
  });

  it("a barra mostra a parte atual enquanto ela anda", async () => {
    const vistos = [];
    const exportar = async (o) => ({ id: `t${o.parte}` });
    const acompanhar = async (id, aoAtualizar) => {
      aoAtualizar({ estado: "rodando", progresso: 0.5 });
      return ok(Number(id.slice(1)));
    };
    await exportarPartes({ exportar, acompanhar, numeros: [1, 2], aoAtualizar: (t) => vistos.push([t.lote.atual, t.progresso]) });
    expect(vistos).toEqual([[1, 0.25], [2, 0.75]]);
  });

  it("erro de rede ao iniciar sobe para quem chamou", async () => {
    await expect(exportarPartes({ exportar: async () => { throw new Error("sem rede"); }, acompanhar: async () => ok(1), numeros: [1] }))
      .rejects.toThrow("sem rede");
  });
});

describe("foiCancelada", () => {
  it("reconhece o cancelamento do servidor e não confunde com falha comum", () => {
    expect(foiCancelada({ estado: "cancelada" })).toBe(true);
    expect(foiCancelada({ estado: "erro", erro: "Cancelado: exportação cancelada" })).toBe(true);
    expect(foiCancelada({ estado: "erro", erro: "RuntimeError: render falhou: foi Cancelado pelo ffmpeg?" })).toBe(false);
    expect(foiCancelada({ estado: "erro", erro: "ffmpeg caiu" })).toBe(false);
    expect(foiCancelada({ estado: "ok" })).toBe(false);
    expect(foiCancelada(null)).toBe(false);
  });
});
