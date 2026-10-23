import { describe, expect, it } from "vitest";
import {
  candidatosDaLimpeza, descreverJob, formatarBytes, formatarDuracao, nomeDaVersao,
  ordenarProjetos, quando, resumirFila, selosDoProjeto,
} from "./estudio.js";

describe("formatar", () => {
  it("duração em m:ss e vazio quando não é número", () => {
    expect(formatarDuracao(35.4)).toBe("0:35");
    expect(formatarDuracao(125)).toBe("2:05");
    expect(formatarDuracao(undefined)).toBe("");
  });

  it("bytes em KB, MB e GB com vírgula", () => {
    expect(formatarBytes(512)).toBe("1 KB");
    expect(formatarBytes(5 * 1024 * 1024)).toBe("5,0 MB");
    expect(formatarBytes(588 * 1024 * 1024)).toBe("588 MB");
    expect(formatarBytes(1.5 * 1024 ** 3)).toBe("1,50 GB");
    expect(formatarBytes(-1)).toBe("");
  });

  it("a unidade sobe antes de arredondar (nunca 1024 KB nem 1024 MB)", () => {
    expect(formatarBytes(1023.9 * 1024)).toBe("1,0 MB");
    expect(formatarBytes(1023.9 * 1024 ** 2)).toBe("1,00 GB");
    expect(formatarBytes(1000 * 1024 ** 2)).toBe("1000 MB");
  });

  it("quando: hoje, ontem e data curta", () => {
    const agora = new Date("2026-10-20T15:00:00");
    expect(quando("2026-10-20T14:05:00", agora)).toMatch(/^hoje 14:05$/);
    expect(quando("2026-10-19T09:00:00", agora)).toBe("ontem");
    expect(quando("2026-10-10T09:00:00", agora)).toMatch(/10/);
    expect(quando("", agora)).toBe("");
    expect(quando("lixo", agora)).toBe("");
  });
});

describe("projetos", () => {
  it("mais recente primeiro; sem data vai para o fim; não muda a lista original", () => {
    const lista = [
      { id: "a", atualizado_em: "2026-10-10T10:00:00" },
      { id: "b", criado_em: "2026-10-19T10:00:00" },
      { id: "c" },
      { id: "d", atualizado_em: "2026-10-20T10:00:00" },
    ];
    expect(ordenarProjetos(lista).map((p) => p.id)).toEqual(["d", "b", "a", "c"]);
    expect(lista.map((p) => p.id)).toEqual(["a", "b", "c", "d"]);
    expect(ordenarProjetos(undefined)).toEqual([]);
  });

  it("selos só dizem o que o backend afirma", () => {
    expect(selosDoProjeto({ etapas: { transcricao: true, proxy: true, render: true } }))
      .toEqual(["transcrito", "cópia de edição pronta", "exportado"]);
    expect(selosDoProjeto({ etapas: {} })).toEqual([]);
    expect(selosDoProjeto(null)).toEqual([]);
  });

  it("nome da versão a partir do id", () => {
    expect(nomeDaVersao("impacto")).toBe("Impacto");
    expect(nomeDaVersao("tres_vozes")).toBe("Tres vozes");
    expect(nomeDaVersao("")).toBe("");
  });
});

describe("fila", () => {
  const estado = {
    jobs: [
      { id: 1, tipo: "exportação", projeto: "p1", estado: "rodando", espera_s: 0.4 },
      { id: 2, tipo: "prévia", projeto: "p2", estado: "fila", motivo: "cede para a exportação", espera_s: 12.6 },
      { id: 3, tipo: "cópia de edição", projeto: "p3", estado: "fim", espera_s: 1 },
    ],
    presencas: [{ tipo: "agente", projeto: "p1", n: 1 }],
  };

  it("separa quem roda de quem espera e ignora o que terminou", () => {
    const r = resumirFila(estado);
    expect(r.rodando.map((j) => j.id)).toEqual([1]);
    expect(r.esperando.map((j) => j.id)).toEqual([2]);
    expect(r.ocupada).toBe(true);
  });

  it("fila vazia, nula ou só com jobs terminados não está ocupada", () => {
    expect(resumirFila(null).ocupada).toBe(false);
    expect(resumirFila({ jobs: [{ id: 9, estado: "fim" }], presencas: [] }).ocupada).toBe(false);
  });

  it("descreve o job com o nome do projeto e a espera", () => {
    const nome = (p) => ({ p1: "Aula do Leo" }[p]);
    expect(descreverJob(estado.jobs[0], nome)).toBe("exportação de Aula do Leo");
    expect(descreverJob(estado.jobs[1], nome)).toBe("prévia de p2 · espera há 13 s");
  });
});

describe("limpeza", () => {
  it("só conta o que sairia", () => {
    const plano = { itens: [
      { acao: "remover", tamanho: 100 }, { acao: "manter", tamanho: 900 }, { acao: "remover", tamanho: 50 },
    ] };
    const c = candidatosDaLimpeza(plano);
    expect(c.itens).toHaveLength(2);
    expect(c.bytes).toBe(150);
    expect(candidatosDaLimpeza(null)).toEqual({ itens: [], bytes: 0 });
  });
});
