import { describe, expect, it } from "vitest";
import * as A from "./audio_trechos.js";

const cortes = [
  { id: "m0", inicio: 1, fim: 3, ativo: true },
  { id: "m1", inicio: 5, fim: 6, ativo: true },
];

describe("audio_trechos", () => {
  it("desvincular nasce igual aos cortes da V1 (em = posição na saída)", () => {
    const l = A.desvincular(cortes, 10);
    expect(l.map((t) => [t.t0, t.t1, t.em])).toEqual([[1, 3, 0], [5, 6, 2]]);
    expect(l.every((t) => t.volume === 1 && t.fade_in === 0 && t.fade_out === 0)).toBe(true);
    // sem cortes = o vídeo inteiro
    expect(A.desvincular([], 4)).toHaveLength(1);
  });

  it("tocarEm segue o trecho e devolve null no buraco", () => {
    const l = A.desvincular(cortes, 10);
    expect(A.tocarEm(l, 0.5)).toMatchObject({ fonteT: 1.5, volume: 1 });
    expect(A.tocarEm(l, 2.5)).toMatchObject({ fonteT: 5.5 });
    expect(A.tocarEm(l, 3.5)).toBeNull();
    expect(A.tocarEm(A.apagar(l, l[0].id), 0.5)).toBeNull();
  });

  it("cortarEm divide em dois que se encostam", () => {
    const l = A.cortarEm(A.desvincular(cortes, 10), 1);
    expect(l).toHaveLength(3);
    expect([l[0].t0, l[0].t1, l[0].em]).toEqual([1, 2, 0]);
    expect([l[1].t0, l[1].t1, l[1].em]).toEqual([2, 3, 1]);
    expect(A.cortarEm(l, 2.5 + 0.49)).toBeNull();     // perto da ponta: não corta
  });

  it("mover não sobrepõe: prende no vizinho", () => {
    let l = A.desvincular(cortes, 10);           // [0..2] e [2..3]
    l = A.apagar(A.cortarEm(l, 1), "a0a");       // buraco em [0..1]
    // tentar puxar o trecho [1..2] para 0,5 funciona (há buraco)
    l = A.mover(l, "a0b", 0.5);
    expect(l.find((t) => t.id === "a0b").em).toBe(0.5);
    // empurrar para frente para em cima do a1 (em 2): preso em 1
    l = A.mover(l, "a0b", 5);
    expect(l.find((t) => t.id === "a0b").em).toBe(1);
    // limite da saída
    l = A.mover(l, "a1", 99, 3.5);
    expect(l.find((t) => t.id === "a1").em).toBe(2.5);
    expect(A.mover(l, "a1", -4).find((t) => t.id === "a1").em).toBe(2);
  });

  it("volume e fades entram no ganho do preview", () => {
    let l = A.desvincular(cortes, 10);
    l = A.volume(l, "a0", 5);                    // preso em 2
    expect(l[0].volume).toBe(2);
    l = A.fades(l, "a0", 0.5, 0.5);
    expect(A.tocarEm(l, 0.25).volume).toBeCloseTo(1, 5);   // meio do fade-in
    expect(A.tocarEm(l, 1).volume).toBeCloseTo(2, 5);
    expect(A.tocarEm(l, 1.75).volume).toBeCloseTo(1, 5);   // meio do fade-out
    // fade maior que o trecho é preso
    expect(A.fades(l, "a1", 9, 9)[1]).toMatchObject({ fade_in: 1, fade_out: 0 });
  });
});
