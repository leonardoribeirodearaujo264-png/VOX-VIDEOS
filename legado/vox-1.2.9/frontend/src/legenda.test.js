// O reforço de destaque, contra os MESMOS números do Python.
//
//     npm test
//
// POR QUE ESTE ARQUIVO EXISTE: o destaque de uma palavra tem duas origens --
// a marca manual que o chat grava na transcrição (`destaque: true`) e a
// palavra-chave automática. Quem desenha são DOIS motores: o libass, pelo
// motor/caption_styles.py, no arquivo exportado; e o CSS, pelo legenda.js, no
// preview. Se os pesos divergirem, a pessoa vê uma ênfase na tela e outra no
// MP4 -- e neste produto o preview é a promessa do resultado.
//
// Os valores são lidos do PRÓPRIO Python, não copiados a mão: copiar é como
// os dois param de concordar sem ninguém notar.

import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, resolve } from "node:path";
import { describe, expect, it } from "vitest";
import { reforcoDestaque } from "./legenda.js";

const aqui = dirname(fileURLToPath(import.meta.url));
const PY = readFileSync(
  resolve(aqui, "../../motor/caption_styles.py"), "utf-8");

/** Os dois `return <n>` de reforco_destaque(), na ordem: manual, automática. */
function pesosDoPython() {
  const corpo = PY.split("def reforco_destaque(")[1].split("\ndef ")[0];
  return [...corpo.matchAll(/return (\d+)/g)].map((m) => Number(m[1]));
}

describe("reforcoDestaque", () => {
  it("usa os mesmos pesos que o caption_styles.py", () => {
    const [manual, automatica] = pesosDoPython();
    expect(manual).toBe(12);
    expect(automatica).toBe(4);
    expect(reforcoDestaque({ destaque_chave: false }, { manual: true }))
      .toBe(manual);
    expect(reforcoDestaque({ destaque_chave: true }, { chave: true }))
      .toBe(automatica);
  });

  it("a marca manual vale mesmo com o destaque automático desligado", () => {
    // sem isto a ferramenta do chat gravaria a marca e a tela não mudaria:
    // o botão falso que este projeto não aceita
    expect(reforcoDestaque({ destaque_chave: false }, { manual: true }))
      .toBeGreaterThan(0);
  });

  it("a marca manual pesa mais que a palavra-chave automática", () => {
    // a automática acontece em várias palavras do vídeo, então é discreta;
    // a manual foi alguém escolhendo uma palavra, e tem de dar para ver qual
    expect(reforcoDestaque({ destaque_chave: false }, { manual: true }))
      .toBeGreaterThan(
        reforcoDestaque({ destaque_chave: true }, { chave: true }));
  });

  it("palavra comum não ganha reforço nenhum", () => {
    expect(reforcoDestaque({ destaque_chave: true }, {})).toBe(0);
    expect(reforcoDestaque({ destaque_chave: false }, { chave: true })).toBe(0);
  });
});

describe("emenda entre blocos (12/10/2026)", () => {
  it("na emenda vale o bloco novo, nunca os dois", async () => {
    const { blocoEm } = await import("./legenda.js");
    const blocos = [{ inicio: 17.32, fim: 18.52, id: "a" }, { inicio: 18.52, fim: 18.92, id: "b" }];
    expect(blocoEm(blocos, 18.47).id).toBe("b");
    expect(blocoEm(blocos, 18.40).id).toBe("a");
    expect(blocoEm(blocos, 18.6).id).toBe("b");
  });
});
