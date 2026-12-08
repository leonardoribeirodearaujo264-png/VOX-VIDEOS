import { describe, expect, it, vi } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import TelaInicio from "./TelaInicio.jsx";
import FeedFila from "./inicio/FeedFila.jsx";

/** Render estático (sem navegador nos testes, como AtivarVox.test): confere
 *  o que a pessoa lê em cada estado da tela de início. */

const PROJ = (extra = {}) => ({
  id: "20261020-1400-ab12", nome: "Aula do Leo", criado_em: "2026-10-19T10:00:00",
  atualizado_em: "2026-10-20T14:00:00", video: { duracao: 35.4, largura: 1080, altura: 1920 },
  etapas: { transcricao: true, proxy: true }, ...extra,
});
const props = (extra = {}) => ({
  lista: [PROJ()], carregando: false, erro: null, aoAbrir: vi.fn(), aoImportar: vi.fn(),
  aoApagar: vi.fn(), importando: false, urlCapa: () => null, aoTentarDeNovo: vi.fn(), ...extra,
});

describe("TelaInicio (Estúdio)", () => {
  it("mostra o último vídeo, os projetos e o convite de novo projeto", () => {
    const html = renderToStaticMarkup(<TelaInicio {...props()} />);
    expect(html).toContain('data-tela="inicio"');
    expect(html).toContain("Continue de onde parou");
    expect(html).toContain("Aula do Leo");
    expect(html).toContain("Continuar editando");
    expect(html).toContain("data-novo-projeto");
    expect(html).toContain("data-projeto=\"20261020-1400-ab12\"");
    expect(html).toContain("transcrito");
  });

  it("sem projetos: estado vazio explica o que fazer e não há último vídeo", () => {
    const html = renderToStaticMarkup(<TelaInicio {...props({ lista: [] })} />);
    expect(html).toContain("Nenhum projeto ainda");
    expect(html).not.toContain("Continue de onde parou");
  });

  it("erro ao listar aparece escrito", () => {
    const html = renderToStaticMarkup(<TelaInicio {...props({ lista: [], erro: "servidor caiu" })} />);
    expect(html).toContain("Não consegui listar os projetos");
    expect(html).toContain("servidor caiu");
    expect(html).not.toContain("Nenhum projeto ainda");
  });

  it("carregando não diz que está vazio", () => {
    const html = renderToStaticMarkup(<TelaInicio {...props({ lista: [], carregando: true })} />);
    expect(html).toContain("Lendo os projetos");
    expect(html).not.toContain("Nenhum projeto ainda");
  });
});

describe("FeedFila", () => {
  const nome = (p) => p;
  it("fila vazia diz que nada está rodando", () => {
    const html = renderToStaticMarkup(<FeedFila fila={{ jobs: [], presencas: [] }} nomeProjeto={nome} />);
    expect(html).toContain("Nada rodando");
  });

  it("mostra o que roda, o que espera e o porquê", () => {
    const fila = {
      jobs: [
        { id: 1, tipo: "exportação", projeto: "p1", estado: "rodando", espera_s: 0 },
        { id: 2, tipo: "prévia", projeto: "p2", estado: "fila", motivo: "cede para a exportação", espera_s: 8 },
      ],
      presencas: [{ tipo: "agente", projeto: "p1", n: 1 }],
    };
    const html = renderToStaticMarkup(<FeedFila fila={fila} nomeProjeto={nome} />);
    expect(html).toContain("Rodando");
    expect(html).toContain("exportação de p1");
    expect(html).toContain("Na fila");
    expect(html).toContain("cede para a exportação");
    expect(html).toContain("O agente está editando");
  });

  it("erro de leitura e rota ausente aparecem escritos", () => {
    expect(renderToStaticMarkup(<FeedFila fila={null} erro="timeout" nomeProjeto={nome} />))
      .toContain("Não consegui ler a fila: timeout");
    expect(renderToStaticMarkup(<FeedFila fila={null} indisponivel nomeProjeto={nome} />))
      .toContain("ainda não tem a fila central");
  });
});
