import { describe, expect, it, vi } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import AvisoPreparando, { deveRecarregar, textoFalta } from "./AvisoPreparando.jsx";

/** Acha o botão pela marca data-acao na árvore devolvida pelo componente
 *  (ele não usa hooks, então dá para chamar a função direto). */
function botao(arvore, acao) {
  const pilha = [arvore];
  while (pilha.length) {
    const n = pilha.pop();
    if (!n || typeof n !== "object") continue;
    if (Array.isArray(n)) { pilha.push(...n); continue; }
    if (n.type === "button" && n.props?.["data-acao"] === acao) return n;
    pilha.push(n.props?.children);
  }
  return null;
}

describe("AvisoPreparando", () => {
  it("mostra o texto, a porcentagem real e esconde a estimativa enquanto não existe", () => {
    const html = renderToStaticMarkup(<AvisoPreparando progresso={0.42} etaS={null} />);
    expect(html).toContain("Preparando o vídeo para edição. Você já pode começar.");
    expect(html).toContain("42%");
    expect(html).not.toContain("faltam");
    expect(html).toContain("Cancelar");
  });

  it("mostra quanto falta quando a estimativa chega", () => {
    const html = renderToStaticMarkup(<AvisoPreparando progresso={0.1} etaS={250} />);
    expect(html).toContain("faltam ~5 min");
    expect(textoFalta(30)).toBe("falta menos de 1 min");
    expect(textoFalta(61)).toBe("faltam ~2 min");
    expect(textoFalta(undefined)).toBeNull();
    expect(textoFalta(-3)).toBeNull();
    expect(textoFalta("abc")).toBeNull();
  });

  it("Cancelar chama quem cancela", () => {
    const aoCancelar = vi.fn();
    const b = botao(AvisoPreparando({ progresso: 0.3, aoCancelar }), "cancelar");
    b.props.onClick();
    expect(aoCancelar).toHaveBeenCalledTimes(1);
  });

  it("no erro mostra só a frase simples e Tentar de novo recomeça", () => {
    const aoTentarDeNovo = vi.fn();
    const html = renderToStaticMarkup(<AvisoPreparando estado="erro" erro="proxy falhou: ffmpeg exit 1" />);
    expect(html).toContain("Não consegui preparar o vídeo.");
    expect(html).toContain("Tentar de novo");
    expect(html).not.toMatch(/proxy|ffmpeg|ja existe|já existe/i);
    botao(AvisoPreparando({ estado: "erro", aoTentarDeNovo }), "tentar").props.onClick();
    expect(aoTentarDeNovo).toHaveBeenCalledTimes(1);
  });
});

describe("deveRecarregar (vídeo que cresce)", () => {
  it("recarrega perto do fim carregado quando há mais pronto", () => {
    expect(deveRecarregar(9.2, 10, 20)).toBe(true);
    expect(deveRecarregar(10, 10, 20)).toBe(true);
  });
  it("não recarrega longe do fim", () => {
    expect(deveRecarregar(5, 10, 20)).toBe(false);
  });
  it("não recarrega se nada novo ficou pronto", () => {
    expect(deveRecarregar(9.8, 10, 10)).toBe(false);
    expect(deveRecarregar(9.8, 10, 10.1)).toBe(false);
  });
  it("ignora valores ausentes", () => {
    expect(deveRecarregar(9.8, 0, 20)).toBe(false);
    expect(deveRecarregar(9.8, 10, null)).toBe(false);
    expect(deveRecarregar(NaN, 10, 20)).toBe(false);
  });
});
