import { describe, expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { Pergunta } from "./EditarComIA.jsx";

/** O painel da pergunta do agente (AskUserQuestion): as opções que ele deu,
 *  o cabeçalho, o campo livre e o botão de responder. Render estático: o
 *  clique (POST /responder) é uma linha de fetch; o que pode quebrar calado
 *  é a tradução do formato do SDK para a tela, e isso está aqui. */
describe("Pergunta do agente", () => {
  const p = { perguntas: [
    { question: "Qual cor da legenda?", header: "Cor",
      options: [{ label: "amarela", description: "a mais vista" }, { label: "branca", description: "" }] },
    { question: "Corto os silêncios também?", options: [{ label: "sim" }, { label: "não" }] },
  ] };

  it("mostra cada pergunta, o cabeçalho e as opções como botões", () => {
    const html = renderToStaticMarkup(<Pergunta p={p} aoResponder={() => {}} />);
    expect(html).toContain("Qual cor da legenda?");
    expect(html).toContain("Cor");
    expect(html).toContain(">amarela<");
    expect(html).toContain(">branca<");
    expect(html).toContain("Corto os silêncios também?");
    expect(html).toContain('title="a mais vista"');
    expect((html.match(/<button/g) || []).length).toBe(5);     // 4 opções + responder
  });

  it("o botão responder nasce desabilitado até tudo estar respondido", () => {
    const html = renderToStaticMarkup(<Pergunta p={p} aoResponder={() => {}} />);
    expect(html).toMatch(/<button disabled=""[^>]*>responder<\/button>/);
    expect(html).toContain('placeholder="ou escreva a resposta"');
  });

  it("sem opções, só o campo livre", () => {
    const html = renderToStaticMarkup(
      <Pergunta p={{ perguntas: [{ question: "Qual data?" }] }} aoResponder={() => {}} />);
    expect((html.match(/<button/g) || []).length).toBe(1);
    expect(html).toContain("Qual data?");
  });
});

describe("recado no meio da edição", () => {
  it("o recado que volta do servidor vira fala da pessoa (uma vez só)", async () => {
    const { mensagemDoEvento } = await import("./EditarComIA.jsx");
    expect(mensagemDoEvento({ tipo: "recado", texto: "legenda amarela" }))
      .toEqual({ papel: "eu", texto: "legenda amarela", noMeio: true });
  });

  it("api.agenteMensagem manda o texto para a rota do recado", async () => {
    const { api } = await import("../api.js");
    const chamadas = [];
    const original = globalThis.fetch;
    globalThis.fetch = async (url, opc) => {
      chamadas.push([url, opc]);
      return new Response(JSON.stringify({ ok: true }), { status: 200, headers: { "content-type": "application/json" } });
    };
    try {
      await api.agenteMensagem("p1", "troca a música");
    } finally {
      globalThis.fetch = original;
    }
    expect(chamadas[0][0]).toBe("/api/projetos/p1/agente/mensagem");
    expect(chamadas[0][1].method).toBe("POST");
    expect(JSON.parse(chamadas[0][1].body)).toEqual({ texto: "troca a música" });
  });
});
