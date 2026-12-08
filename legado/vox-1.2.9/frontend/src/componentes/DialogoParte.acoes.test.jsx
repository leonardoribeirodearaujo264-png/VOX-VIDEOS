import { describe, expect, it, vi } from "vitest";

// sem DOM na bateria: os hooks viram valores fixos para chamar o componente direto
// e disparar o onClick de verdade da árvore que ele devolve
vi.mock("react", async (orig) => {
  const r = await orig();
  return {
    ...r,
    useState: (v) => [typeof v === "function" ? v() : v, () => {}],
    useEffect: () => {},
    useRef: () => ({ current: null }),
    useMemo: (f) => f(),
  };
});

const { default: DialogoParte } = await import("./DialogoParte.jsx");

const W = (text, start, end) => ({ type: "word", text, start, end });
const PALAVRAS = [
  W("Oi", 0.5, 0.8), W("hoje", 2.0, 2.5), W("vou", 3.0, 3.3), W("mostrar", 3.4, 4.2), W("tudo", 5.0, 5.6),
  W("isso", 12.0, 12.6), W("semi-aberto.", 13.4, 14.06),
  W("Voce,", 14.56, 15.0), W("precisa", 18.0, 18.8), W("beneficio.", 22.4, 22.68),
  W("Quem", 22.96, 23.3), W("judiciario.", 27.9, 28.66), W("Entao,", 28.66, 29.2), W("branco.", 34.2, 34.94),
];
const proj = (extra = {}) => ({ video: { duracao: 35.36, fps: 30 }, cortes: [], ...extra });
const props = (extra = {}) => ({
  projeto: proj(), palavras: PALAVRAS, tempoAtual: 14.31, aoAplicar: vi.fn(), aoFechar: vi.fn(), ...extra,
});

function achar(el, pred, acc = []) {
  if (!el || typeof el !== "object") return acc;
  if (Array.isArray(el)) { el.forEach((f) => achar(f, pred, acc)); return acc; }
  if (pred(el)) acc.push(el);
  return achar(el.props?.children, pred, acc);
}

describe("DialogoParte (ações)", () => {
  it("'Dividir aqui' numa sugestão grava a série com o ponto e fecha", () => {
    const p = props();
    const arvore = DialogoParte(p);
    const botoes = achar(arvore, (e) => e.type === "button" && e.props.children === "Dividir aqui");
    expect(botoes.length).toBeGreaterThan(0);
    botoes[0].props.onClick();
    expect(p.aoAplicar).toHaveBeenCalledTimes(1);
    const serie = p.aoAplicar.mock.calls[0][0];
    expect(serie.pontos).toHaveLength(1);
    expect(serie.selo).toEqual({ formato: "parte", continua: true });
    expect(p.aoFechar).toHaveBeenCalled();
  });

  it("'Juntar' tira o ponto; o último ponto some e a série volta a {}", () => {
    const p = props({ projeto: proj({ serie: { pontos: [14.3], selo: { formato: "parte", continua: true } } }) });
    const arvore = DialogoParte(p);
    const juntar = achar(arvore, (e) => e.type === "button" && e.props.children === "Juntar com a seguinte");
    expect(juntar).toHaveLength(1);
    juntar[0].props.onClick();
    expect(p.aoAplicar).toHaveBeenCalledWith({});
  });
});
