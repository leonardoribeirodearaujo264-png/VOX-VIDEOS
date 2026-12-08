import { describe, expect, it } from "vitest";
import { TAM_MOTION, tamDoMotion } from "./componentes/Preview.jsx";

describe("tamanho do motion na caixa de transformação", () => {
  it("os painéis novos têm o tamanho do catálogo do backend (motion_lib.tam)", () => {
    expect(TAM_MOTION.grafico).toEqual([0.9, 0.3]);
    expect(TAM_MOTION.comparacao).toEqual([0.92, 0.3]);
    expect(TAM_MOTION.linha_tempo).toEqual([0.92, 0.3]);
  });

  it("usa o tamanho que o Remotion desenhou (largura_frac x altura_frac) quando as props o trazem", () => {
    expect(tamDoMotion({ tipo: "grafico", props: { largura_frac: 0.8, altura_frac: 0.25 } })).toEqual([0.8, 0.25]);
  });

  it("com só a largura_frac nas props (card lateral, checklist) usa a largura dela e a altura da tabela", () => {
    expect(tamDoMotion({ tipo: "card_noticia", props: { largura_frac: 0.46 } })).toEqual([0.46, 0.26]);
    expect(tamDoMotion({ tipo: "checklist", props: { altura_frac: 0.4 } })).toEqual([0.8, 0.4]);
  });

  it("sem props de tamanho cai na tabela do tipo; tipo desconhecido, no padrão", () => {
    expect(tamDoMotion({ tipo: "checklist", props: {} })).toEqual([0.8, 0.32]);
    expect(tamDoMotion({ tipo: "grafico" })).toEqual([0.9, 0.3]);
    expect(tamDoMotion({ tipo: "inexistente" })).toEqual([0.6, 0.15]);
    expect(tamDoMotion(undefined)).toEqual([0.6, 0.15]);
    expect(tamDoMotion({ tipo: "titulo", props: { largura_frac: "x", altura_frac: 0 } })).toEqual([0.9, 0.18]);
  });
});
