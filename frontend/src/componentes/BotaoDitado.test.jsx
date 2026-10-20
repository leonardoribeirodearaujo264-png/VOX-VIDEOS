import { describe, expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import BotaoDitado, { mensagemMicrofone, relogio } from "./BotaoDitado.jsx";

describe("pedido por áudio", () => {
  it("o botão nasce parado, com a dica de como usar", () => {
    const html = renderToStaticMarkup(<BotaoDitado />);
    expect(html).toContain('data-ditado="parado"');
    expect(html).toContain("Falar o pedido");
  });

  it("microfone negado ou ausente vira instrução, não erro técnico", () => {
    expect(mensagemMicrofone({ name: "NotAllowedError" })).toContain("Privacidade > Microfone");
    expect(mensagemMicrofone({ name: "NotFoundError" })).toContain("Nenhum microfone");
    expect(mensagemMicrofone({ name: "NotReadableError" })).toContain("outro programa");
  });

  it("relógio da gravação", () => {
    expect(relogio(5.4)).toBe("0:05");
    expect(relogio(75)).toBe("1:15");
  });
});
