import { describe, expect, it, vi } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import FaixaSerie from "./FaixaSerie.jsx";

const parte = (n, ini, fim, saida) => ({ n, ini, fim, saida, trechos: [[ini, fim]] });
const DUAS = [parte(1, 0, 14.3, 14.3), parte(2, 14.3, 35.36, 21.06)];
const emX = (t) => t * 40;

describe("FaixaSerie", () => {
  it("sem série (uma parte ou nenhuma) não desenha nada", () => {
    expect(renderToStaticMarkup(<FaixaSerie partes={[]} emX={emX} aoIr={() => {}} />)).toBe("");
    expect(renderToStaticMarkup(<FaixaSerie partes={[parte(1, 0, 35, 35)]} emX={emX} aoIr={() => {}} />)).toBe("");
    expect(renderToStaticMarkup(<FaixaSerie partes={undefined} emX={emX} aoIr={() => {}} />)).toBe("");
  });

  it("duas partes: um chip por parte e UMA linha, no ponto, na mesma escala da timeline", () => {
    const h = renderToStaticMarkup(<FaixaSerie partes={DUAS} emX={emX} aoIr={() => {}} />);
    expect(h).toContain("PARTE 1");
    expect(h).toContain("PARTE 2");
    expect((h.match(/data-ponto-serie/g) || []).length).toBe(1);
    expect(h).toContain("left:572px");                      // 14,3 s * 40 px/s: a linha no ponto
    expect(h).toContain("left:3px");                        // chip da parte 1 no comeco (+3)
  });

  it("o título diz a duração na saída e onde começa na fonte", () => {
    const h = renderToStaticMarkup(<FaixaSerie partes={DUAS} emX={emX} aoIr={() => {}} />);
    expect(h).toContain("0:21 na saída");
    expect(h).toContain("começa em 14,30 s do vídeo original");
  });

  it("formato parte_de_total mostra PARTE 2/2", () => {
    const h = renderToStaticMarkup(<FaixaSerie partes={DUAS} formato="parte_de_total" emX={emX} aoIr={() => {}} />);
    expect(h).toContain("PARTE 1/2");
    expect(h).toContain("PARTE 2/2");
  });

  it("não ocupa altura nem rouba o clique da timeline (só os chips recebem o mouse)", () => {
    const h = renderToStaticMarkup(<FaixaSerie partes={DUAS} emX={emX} aoIr={() => {}} />);
    expect(h).toMatch(/<div[^>]*pointer-events-none[^>]*data-faixa-serie/);
    expect((h.match(/pointer-events-auto/g) || []).length).toBe(2);
  });
});

// ---- o clique de verdade: o chip chama aoIr com o começo da parte ----
function acharTodos(el, pred, acc = []) {
  if (!el || typeof el !== "object") return acc;
  if (Array.isArray(el)) { el.forEach((f) => acharTodos(f, pred, acc)); return acc; }
  if (pred(el)) acc.push(el);
  return acharTodos(el.props?.children, pred, acc);
}

describe("FaixaSerie: clicar no chip", () => {
  it("leva o cursor ao começo da parte", () => {
    const aoIr = vi.fn();
    const arvore = FaixaSerie({ partes: DUAS, emX, aoIr });
    const chips = acharTodos(arvore, (e) => e.type === "button");
    expect(chips).toHaveLength(2);
    chips[1].props.onClick();
    expect(aoIr).toHaveBeenCalledWith(14.3);
    chips[0].props.onClick();
    expect(aoIr).toHaveBeenLastCalledWith(0);
  });

  it("o mousedown do chip não chega na timeline (senão o cursor pularia para o lugar do clique)", () => {
    const arvore = FaixaSerie({ partes: DUAS, emX, aoIr: () => {} });
    const chip = acharTodos(arvore, (e) => e.type === "button")[0];
    const parar = vi.fn();
    chip.props.onMouseDown({ stopPropagation: parar });
    expect(parar).toHaveBeenCalled();
  });
});
