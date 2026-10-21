import { describe, expect, it, vi } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import DialogoParte from "./DialogoParte.jsx";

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
const html = (extra) => renderToStaticMarkup(<DialogoParte {...props(extra)} />);

describe("DialogoParte (desenho)", () => {
  it("título com o número da parte, alvos e sugestões com frase e duração das duas partes", () => {
    const h = html();
    expect(h).toContain("Adicionar parte 2");
    expect(h).toContain('role="dialog"');
    for (const r of ["30 s", "60 s", "90 s", "Metade"]) expect(h).toContain(r);
    expect(h).toContain("data-sugestao");
    expect(h).toContain("…");
    expect(h).toMatch(/parte 1: 0:\d\d · parte 2: 0:\d\d/);
  });

  it("com uma série, vira parte 3 e lista as partes atuais com 'Juntar com a seguinte'", () => {
    const h = html({ projeto: proj({ serie: { pontos: [14.3] } }) });
    expect(h).toContain("Adicionar parte 3");
    expect(h).toContain('data-parte-atual="1"');
    expect(h).toContain("Juntar com a seguinte");
    expect((h.match(/Juntar com a seguinte/g) || []).length).toBe(1);   // a última não junta com ninguém
  });

  it("cursor no meio de palavra: mostra o motivo e desabilita o botão do cursor", () => {
    const h = html({ tempoAtual: 13.8 });
    expect(h).toMatch(/meio da palavra/);
    const bloco = h.slice(h.indexOf("data-no-cursor"));
    expect(bloco).toMatch(/<button[^>]*disabled/);
  });

  it("sem espaço para outra parte: aviso e nenhuma sugestão", () => {
    const h = html({ projeto: proj({ serie: { pontos: [25] } }) });
    expect(h).toContain("data-sem-espaco");
    expect(h).not.toContain("data-sugestao");
  });

  it("sem transcrição: explica e ainda oferece o cursor", () => {
    const h = html({ palavras: [] });
    expect(h).toContain("Sem transcrição");
    expect(h).toContain("data-no-cursor");
  });
});
