import { describe, expect, it } from "vitest";
import { formatarDuracao, formatarSegundos, resumirProjeto } from "./resumoProjeto.js";

const proj = (extra = {}) => ({
  id: "p1", video: { duracao: 35.36 }, cortes: [], etapas: {}, legenda: { estilo: "15-beasty" },
  elementos: [], motion: [], elementos3d: [], cenas: [], marca: {}, ...extra,
});
const palavras = (n) => Array.from({ length: n }, (_, i) => ({ type: "word", text: "p" + i, start: i, end: i + 0.5 }));
const T = (id, inicio, fim, extra = {}) => ({ id, inicio, fim, ativo: true, ...extra });

describe("formatarDuracao", () => {
  it("m:ss e vazio para valor invalido", () => {
    expect(formatarDuracao(35.36)).toBe("0:35");
    expect(formatarDuracao(605)).toBe("10:05");
    expect(formatarDuracao(59.99)).toBe("0:59");
    expect(formatarDuracao(undefined)).toBe("");
    expect(formatarDuracao(-1)).toBe("");
  });
});

describe("resumirProjeto: duracao", () => {
  it("sem cortes: a duracao final e a da fonte, nada removido", () => {
    const r = resumirProjeto({ projeto: proj(), palavras: [] });
    expect(r.duracaoFinal).toBeCloseTo(35.36, 1);
    expect(r.removido).toBe(0);
    expect(r.trechos).toBe(0);
  });

  it("com cortes: duracao final = soma dos trechos mantidos, e quanto saiu", () => {
    const r = resumirProjeto({ projeto: proj({ cortes: [T("a", 0, 10), T("b", 14, 25), T("c", 28, 35.36)] }), palavras: [] });
    expect(r.duracaoFinal).toBeCloseTo(10 + 11 + 7.36, 1);
    expect(r.removido).toBeCloseTo(7, 1);
    expect(r.trechos).toBe(3);
  });

  it("trecho inativo nao conta como mantido", () => {
    const r = resumirProjeto({ projeto: proj({ cortes: [T("a", 0, 10), T("b", 14, 25, { ativo: false })] }), palavras: [] });
    expect(r.trechos).toBe(1);
    expect(r.duracaoFinal).toBeCloseTo(10, 1);
  });

  it("projeto ainda sem video nao quebra", () => {
    const r = resumirProjeto({ projeto: { id: "x" }, palavras: [] });
    expect(r.duracaoFonte).toBe(0);
    expect(r.duracaoFinal).toBe(0);
  });
});

describe("resumirProjeto: legenda, camadas, exportacao", () => {
  it("conta so palavras de verdade (nao os espacos) e diz o estilo", () => {
    const itens = [...palavras(3), { type: "spacing", text: " ", start: 3, end: 3.2 }];
    const r = resumirProjeto({ projeto: proj(), palavras: itens });
    expect(r.legenda).toEqual({ ativa: true, estilo: "15-beasty", palavras: 3, semFala: false });
  });

  it("legenda desligada fica marcada", () => {
    const r = resumirProjeto({ projeto: proj({ legenda: { estilo: "x", ativa: false } }), palavras: palavras(2) });
    expect(r.legenda.ativa).toBe(false);
  });

  it("camadas: so o que existe", () => {
    const r = resumirProjeto({
      projeto: proj({ elementos: [{}, {}], motion: [{}], elementos3d: [], cenas: [{}], marca: { ativa: true, arroba: "@x" } }),
      palavras: [],
    });
    expect(r.camadas).toEqual({ elementos: 2, motion: 1, tresD: 0, cenas: 1, marca: true });
  });

  it("exportacao: feita e quando", () => {
    const r = resumirProjeto({
      projeto: proj({ etapas: { render: true }, ultimo_render: { em: "2026-10-21T14:05:00" } }), palavras: [],
    });
    expect(r.exportacao).toEqual({ feito: true, em: "2026-10-21T14:05:00" });
    expect(resumirProjeto({ projeto: proj(), palavras: [] }).exportacao).toEqual({ feito: false, em: null });
  });
});

describe("resumirProjeto: pendencias (so o que e verdade)", () => {
  it("transcript.json NAO existe e nao ha palavras: falta transcrever, com a acao", () => {
    const r = resumirProjeto({ projeto: proj({ etapas: { transcricao: false } }), palavras: [] });
    expect(r.pendencias.map((p) => p.id)).toEqual(["transcricao"]);
    expect(r.pendencias[0].acao).toBe("transcrever");
  });

  it("com palavras: sem pendencias", () => {
    expect(resumirProjeto({ projeto: proj({ etapas: { transcricao: true } }), palavras: palavras(5) }).pendencias).toEqual([]);
  });

  it("CARREGANDO: o projeto ja tem video e transcript.json existe, mas as palavras ainda nao chegaram: nao acusa", () => {
    const r = resumirProjeto({ projeto: proj({ etapas: { transcricao: true } }), palavras: [] });
    expect(r.pendencias).toEqual([]);                         // ANTES: acusava "Falta transcrever"
  });

  it("etapa desconhecida (projeto antigo): nao acusa", () => {
    expect(resumirProjeto({ projeto: proj({ etapas: {} }), palavras: [] }).pendencias).toEqual([]);
  });

  it("video sem fala: transcrito com 0 palavras NAO e pendencia, e a legenda diz isso", () => {
    const r = resumirProjeto({ projeto: proj({ etapas: { transcricao: true } }), palavras: [] });
    expect(r.pendencias).toEqual([]);
    expect(r.legenda.semFala).toBe(true);
    expect(resumirProjeto({ projeto: proj({ etapas: { transcricao: false } }), palavras: [] }).legenda.semFala).toBe(false);
  });

  it("transcricao interrompida: pendencia propria, com a acao", () => {
    const r = resumirProjeto({ projeto: proj({ etapas: { transcricao: true }, transcricao_pendente: { blocos: 4, prontos: 1 } }), palavras: [] });
    expect(r.pendencias.map((p) => p.id)).toEqual(["transcricao-interrompida"]);
    expect(r.pendencias[0].acao).toBe("transcrever");
  });

  it("projeto sem video ainda nao acusa pendencia", () => {
    expect(resumirProjeto({ projeto: { id: "x", etapas: { transcricao: false } }, palavras: [] }).pendencias).toEqual([]);
  });
});

describe("resumirProjeto: trechos mantidos e marca", () => {
  it("cortes sobrepostos contam como um trecho so (os mesmos do render)", () => {
    const r = resumirProjeto({ projeto: proj({ cortes: [T("a", 0, 10), T("b", 8, 20), T("c", 25, 35)] }), palavras: [] });
    expect(r.trechos).toBe(2);
  });

  it("marca so conta quando o render a desenharia: arroba nao vazia ou logo", () => {
    const m = (marca) => resumirProjeto({ projeto: proj({ marca }), palavras: [] }).camadas.marca;
    expect(m({ ativa: true, arroba: "@advogada" })).toBe(true);
    expect(m({ ativa: true, arroba: "   " })).toBe(false);              // ligada mas vazia: o render nao desenha
    expect(m({ ativa: true, arroba: "", estilo: "logo", logo: "l.png" })).toBe(true);
    expect(m({ ativa: true, arroba: "", estilo: "pilula", logo: "l.png" })).toBe(false);
    expect(m({ ativa: false, arroba: "@x" })).toBe(false);
  });
});

describe("formatarSegundos", () => {
  it("uma casa decimal abaixo de 10 s e inteiro acima", () => {
    expect(formatarSegundos(0.4)).toBe("0,4");
    expect(formatarSegundos(7)).toBe("7,0");
    expect(formatarSegundos(12.6)).toBe("13");
    expect(formatarSegundos(NaN)).toBe("");
  });
});

describe("resumirProjeto: serie", () => {
  it("sem serie (ou com um ponto so numa lista vazia): null", () => {
    expect(resumirProjeto({ projeto: proj() }).serie).toBeNull();
    expect(resumirProjeto({ projeto: proj({ serie: { pontos: [] } }) }).serie).toBeNull();
  });

  it("com pontos: uma entrada por parte, com a duracao na SAIDA (descontando os cortes)", () => {
    const r = resumirProjeto({ projeto: proj({ serie: { pontos: [14.3] }, cortes: [[0, 10], [12, 35.36]] }) });
    expect(r.serie.partes.map((p) => p.n)).toEqual([1, 2]);
    expect(r.serie.partes[0].saida).toBeCloseTo(10 + 2.3, 3);   // 12-14,3 mantido; 10-12 cortado
    expect(r.serie.partes[1].saida).toBeCloseTo(35.36 - 14.3, 3);
  });

  it("ponto fora do video e ignorado: volta a ser sem serie", () => {
    expect(resumirProjeto({ projeto: proj({ serie: { pontos: [99] } }) }).serie).toBeNull();
  });
});
