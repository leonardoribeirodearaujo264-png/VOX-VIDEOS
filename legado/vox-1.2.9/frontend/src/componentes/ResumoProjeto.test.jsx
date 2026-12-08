import { describe, expect, it, vi } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import ResumoProjeto from "./ResumoProjeto.jsx";
import { resumirProjeto } from "../resumoProjeto.js";

const proj = (extra = {}) => ({
  id: "p1", video: { duracao: 35.36 }, cortes: [], etapas: { transcricao: true }, legenda: { estilo: "15-beasty" },
  elementos: [], motion: [], elementos3d: [], cenas: [], marca: {}, ...extra,
});
const pal = (n) => Array.from({ length: n }, (_, i) => ({ type: "word", text: "p" + i, start: i, end: i + 0.5 }));
const html = (projeto, palavras, extra = {}) =>
  renderToStaticMarkup(<ResumoProjeto resumo={resumirProjeto({ projeto, palavras })} aoTranscrever={vi.fn()} {...extra} />);

describe("ResumoProjeto", () => {
  it("projeto transcrito e sem cortes: duracao, legenda e 'sem cortes'", () => {
    const h = html(proj(), pal(42));
    expect(h).toContain("Resumo do projeto");
    expect(h).toContain("0:35");
    expect(h).toContain("sem cortes");
    expect(h).toContain("15-beasty");
    expect(h).toContain("42 palavras");
    expect(h).toContain("ainda não exportado");
    expect(h).not.toContain("data-pendencia");
  });

  it("com cortes: mostra de quanto para quanto e quantos trechos", () => {
    const h = html(proj({ cortes: [{ id: "a", inicio: 0, fim: 10, ativo: true }, { id: "b", inicio: 14, fim: 35.36, ativo: true }] }), pal(5));
    expect(h).toContain("de 0:35");
    expect(h).toContain("4,0 s removidos · 2 trechos mantidos");
  });

  it("sem transcricao: pendencia escrita e botao que chama a acao", () => {
    const h = html(proj({ etapas: { transcricao: false } }), []);
    expect(h).toContain('data-pendencia="transcricao"');
    expect(h).toContain("Falta transcrever");
    expect(h).toContain("Transcrever agora");
    expect(h).toContain("sem transcrição");
  });

  it("transcrevendo: o botao fica desabilitado e diz o que esta acontecendo", () => {
    const h = html(proj({ etapas: { transcricao: false } }), [], { transcrevendo: true });
    expect(h).toContain("Transcrevendo…");
    expect(h).toMatch(/<button[^>]*disabled/);
  });

  it("camadas e exportacao aparecem quando existem", () => {
    const h = html(proj({ elementos: [{}, {}], motion: [{}], marca: { ativa: true, arroba: "@x" }, etapas: { transcricao: true, render: true }, ultimo_render: { em: "2026-10-21T14:05:00" } }), pal(3));
    expect(h).toContain("2 elementos");
    expect(h).toContain("1 motion");
    expect(h).toContain("marca d&#x27;água");
    expect(h).toContain("último arquivo exportado em");        // nao "exportado": nao sabe se mudou depois
    expect(h).not.toContain("text-emerald");                    // e sem cor de sucesso
  });

  it("sem resumo, nao renderiza nada", () => {
    expect(renderToStaticMarkup(<ResumoProjeto resumo={null} />)).toBe("");
  });

  it("palavra no singular", () => {
    expect(html(proj(), pal(1))).toContain("1 palavra<");
  });

  it("video sem fala nao pede para transcrever de novo", () => {
    const h = html(proj({ etapas: { transcricao: true } }), []);
    expect(h).toContain("transcrito, sem fala detectada");
    expect(h).not.toContain("data-pendencia");
  });

  it("outra tarefa rodando: o botao fica desabilitado e explica por que", () => {
    const h = html(proj({ etapas: { transcricao: false } }), [], { bloqueado: true });
    expect(h).toMatch(/<button[^>]*disabled/);
    expect(h).toContain("Espere a tarefa em andamento terminar");
  });
});

// ---- o clique de verdade: o botao tem de chamar a acao que o App passou ----
function achar(el, pred) {
  if (!el || typeof el !== "object") return null;
  if (Array.isArray(el)) { for (const f of el) { const r = achar(f, pred); if (r) return r; } return null; }
  if (pred(el)) return el;
  return achar(el.props?.children, pred);
}

describe("ResumoProjeto: o botao chama a acao", () => {
  it("Transcrever agora liga no aoTranscrever recebido (e nao fica sem onClick)", () => {
    const aoTranscrever = vi.fn();
    const arvore = ResumoProjeto({
      resumo: resumirProjeto({ projeto: proj({ etapas: { transcricao: false } }), palavras: [] }), aoTranscrever,
    });
    const botao = achar(arvore, (e) => e.type === "button");
    expect(botao).not.toBeNull();
    expect(botao.props.onClick).toBe(aoTranscrever);
    botao.props.onClick();
    expect(aoTranscrever).toHaveBeenCalledTimes(1);
    expect(botao.props.disabled).toBeFalsy();
  });

  it("transcrevendo ou bloqueado: o botao vem desabilitado", () => {
    const resumo = resumirProjeto({ projeto: proj({ etapas: { transcricao: false } }), palavras: [] });
    const b = (extra) => achar(ResumoProjeto({ resumo, aoTranscrever: vi.fn(), ...extra }), (e) => e.type === "button");
    expect(b({ transcrevendo: true }).props.disabled).toBe(true);
    expect(b({ bloqueado: true }).props.disabled).toBe(true);
  });
});

describe("ResumoProjeto: serie", () => {
  it("com 2 partes mostra 'P1 0:14 · P2 0:21'; sem serie nao mostra a linha", () => {
    const h = html(proj({ serie: { pontos: [14.3] } }), pal(10));
    expect(h).toContain('data-resumo="serie"');
    expect(h).toContain("P1 0:14 · P2 0:21");
    expect(html(proj(), pal(10))).not.toContain('data-resumo="serie"');
  });
});
