import { describe, expect, it, vi } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import BibliotecaMotion, { NoVideo, PEDIDO_IA, faixaTempo, itensNoVideo } from "./BibliotecaMotion.jsx";

const PROJETO = {
  motion: [
    { id: "m2", tipo: "contador", t0: 12, t1: 15.5, estado: "ok", props: { de: 0, ate: 30 } },
    { id: "m1", tipo: "card_noticia", t0: 5.8, t1: 10.8, estado: "ok", props: { titulo: "STF decide sobre o caso" } },
    { id: "m3", tipo: "titulo", t0: 2, t1: 4, rotulo: "abertura", estado: "ok", props: { texto: "Olá" } },
  ],
  elementos: [
    { id: "e1", arquivo: "manchete_g1.png", t0: 20, t1: 24 },
    { id: "e2", icone: "balança", t0: 1, t1: 3 },
  ],
};

const EDICAO = {
  camadas: [
    { tipo: "motion", rotulo: "card da notícia", saida_t0: 5, saida_t1: 10 },
    { tipo: "motion", rotulo: "contador de presos", saida_t0: 11.25, saida_t1: 14 },
    { tipo: "imagem", rotulo: "sem tempo" },
  ],
};

/** Acha, na árvore devolvida por um componente sem hooks, os elementos com o atributo. */
function achar(el, attr, val, acc = []) {
  if (!el || typeof el !== "object") return acc;
  if (Array.isArray(el)) { el.forEach((x) => achar(x, attr, val, acc)); return acc; }
  if (el.props?.[attr] !== undefined && (val === undefined || el.props[attr] === val)) acc.push(el);
  achar(el.props?.children, attr, val, acc);
  return acc;
}

describe("painéis Cards e Motion: o que está no vídeo", () => {
  it("formata a faixa de tempo com vírgula", () => {
    expect(faixaTempo(5.8, 10.8)).toBe("5,8–10,8 s");
  });

  it("lista do projeto: cards só card_noticia e manchetes; motion o resto, em ordem de tempo", () => {
    const cards = itensNoVideo("cards", { projeto: PROJETO });
    expect(cards.map((i) => [i.rotulo, i.chave])).toEqual([
      ["STF decide sobre o caso", "motion:m1"], ["manchete", "elemento:e1"]]);
    const motion = itensNoVideo("motion", { projeto: PROJETO });
    expect(motion.map((i) => i.chave)).toEqual(["elemento:e2", "motion:m3", "motion:m2"]);
    expect(motion[1].rotulo).toBe("abertura");

    const html = renderToStaticMarkup(<NoVideo grupo="cards" projeto={PROJETO} />);
    expect(html).toContain("STF decide sobre o caso");
    expect(html).toContain("5,8–10,8 s");
    expect(html).toContain("Pedir à IA");
    expect(html).not.toContain("data-dica-versao");
  });

  it("lista da versão da IA: das camadas, só leitura e com a dica do modo à mão", () => {
    expect(itensNoVideo("cards", { edicao: EDICAO }).map((i) => i.rotulo)).toEqual(["card da notícia"]);
    expect(itensNoVideo("motion", { edicao: EDICAO }).map((i) => i.rotulo)).toEqual(["contador de presos"]);
    const html = renderToStaticMarkup(<NoVideo grupo="motion" edicao={EDICAO} projeto={PROJETO} />);
    expect(html).toContain("contador de presos");
    expect(html).toContain("11,3–14,0 s");
    expect(html).toContain("abra no modo à mão");
    expect(html).not.toContain("abertura"); // não mistura com o projeto
  });

  it("clicar na linha leva o cursor ao início e seleciona como a trilha EL", () => {
    const aoIr = vi.fn();
    const arvore = NoVideo({ grupo: "cards", projeto: PROJETO, aoIr });
    achar(arvore, "data-item-video", "m1")[0].props.onClick();
    expect(aoIr).toHaveBeenCalledWith(5.8, "motion:m1");
  });

  it("na versão da IA o clique só busca o tempo do player da versão", () => {
    const aoIr = vi.fn(); const aoIrVersao = vi.fn();
    const arvore = NoVideo({ grupo: "cards", edicao: EDICAO, aoIr, aoIrVersao });
    achar(arvore, "data-item-video")[0].props.onClick();
    expect(aoIrVersao).toHaveBeenCalledWith(5);
    expect(aoIr).not.toHaveBeenCalled();
  });

  it("Pedir à IA abre a gaveta com o pedido começado", () => {
    for (const grupo of ["cards", "motion"]) {
      const aoPedirIA = vi.fn();
      achar(NoVideo({ grupo, projeto: PROJETO, aoPedirIA }), "data-acao", "pedir-ia")[0].props.onClick();
      expect(aoPedirIA).toHaveBeenCalledWith(PEDIDO_IA[grupo]);
    }
    expect(PEDIDO_IA).toEqual({ cards: "Cria um card sobre ", motion: "Cria um motion de " });
  });

  it("saíram os modelos com texto de exemplo que a pessoa não conseguia trocar", () => {
    const catalogo = ["contador", "checklist", "destaque", "juridico", "transicao", "card_noticia"]
      .map((tipo) => ({ tipo, descricao: tipo }));
    const comum = { tempoAtual: 0, duracao: 30, catalogo, carregando: false, projeto: PROJETO, aoAdicionar: () => {} };
    const cards = renderToStaticMarkup(<BibliotecaMotion grupo="cards" {...comum} />);
    expect(cards).not.toContain("data-item=\"card:");
    expect(cards).not.toContain("Manchete da notícia");
    const motion = renderToStaticMarkup(<BibliotecaMotion grupo="motion" {...comum} />);
    expect(motion).not.toContain("data-item=\"contador\"");
    expect(motion).not.toContain("data-item=\"checklist\"");
    expect(motion).toContain("data-item=\"destaque\"");
  });
});
