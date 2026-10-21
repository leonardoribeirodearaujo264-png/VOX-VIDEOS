import { describe, expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import Apresentacao from "./Apresentacao.jsx";
import { resumirProjeto } from "../resumoProjeto.js";

const proj = (extra = {}) => ({
  id: "p1", video: { duracao: 35.36 }, cortes: [], etapas: { transcricao: true }, legenda: { estilo: "15-beasty" },
  elementos: [], motion: [], elementos3d: [], cenas: [], marca: {}, ...extra,
});
const html = (extra) => {
  const projeto = proj(extra);
  return renderToStaticMarkup(
    <Apresentacao projeto={projeto} resumo={resumirProjeto({ projeto, palavras: [{ type: "word", text: "a", start: 0, end: 1 }] })} aoFechar={() => {}} />,
  );
};

describe("Apresentacao (primeira pintura, antes de qualquer evento)", () => {
  it("é um diálogo com o aviso de prévia e o título da fase", () => {
    const h = html();
    expect(h).toContain('role="dialog"');
    expect(h).toContain('aria-modal="true"');
    expect(h).toContain("Prévia: ainda não é a versão final");
    expect(h).toContain("Conectando…");
  });

  it("mostra duração final e legenda do projeto; sem série, sem cartão de partes", () => {
    const h = html();
    expect(h).toContain("0:35");
    expect(h).toContain("Ligada");
    expect(h).not.toContain(">Partes<");
  });

  it("com série: cartão com 'P1 0:14 · P2 0:21'", () => {
    const h = html({ serie: { pontos: [14.3] } });
    expect(h).toContain(">Partes<");
    expect(h).toContain("P1 0:14 · P2 0:21");
  });

  it("só leitura: o único botão é 'Voltar ao editor' (nada que altere o projeto)", () => {
    const botoes = html().match(/<button[\s\S]*?<\/button>/g) || [];
    expect(botoes).toHaveLength(1);
    expect(botoes[0]).toContain("Voltar ao editor");
  });

  it("não mostra quadros de conferência nem custo", () => {
    expect(html()).not.toMatch(/quadro|US\$|teto/i);
  });
});
