import { describe, expect, it } from "vitest";
import { fatiar, linhas } from "./markdown.js";

describe("markdown mínimo do agente", () => {
  it("negrito e links viram pedaços tipados, sem HTML", () => {
    const p = fatiar("Encontrei **8 notícias**: [ND+](https://ndmais.com.br/a) e https://g1.globo.com/x.");
    expect(p).toEqual([
      { t: "texto", v: "Encontrei " }, { t: "negrito", v: "8 notícias" }, { t: "texto", v: ": " },
      { t: "link", v: "ND+", url: "https://ndmais.com.br/a" }, { t: "texto", v: " e " },
      { t: "link", v: "https://g1.globo.com/x", url: "https://g1.globo.com/x" }, { t: "texto", v: "." },
    ]);
  });
  it("link que não é http(s) fica como texto", () => {
    expect(fatiar("[x](javascript:alert(1))")).toEqual([{ t: "texto", v: "[x](javascript:alert(1))" }]);
  });
  it("texto puro e vazio", () => {
    expect(fatiar("oi")).toEqual([{ t: "texto", v: "oi" }]);
    expect(fatiar("")).toEqual([]);
    expect(fatiar(null)).toEqual([]);
  });
  it("linhas de lista", () => {
    expect(linhas("a\n- b\n2. c")).toEqual([{ item: false, v: "a" }, { item: true, v: "b" }, { item: true, v: "c" }]);
  });
});
