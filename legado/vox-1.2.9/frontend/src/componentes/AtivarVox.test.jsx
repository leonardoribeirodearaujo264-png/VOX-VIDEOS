import { afterEach, describe, expect, it, vi } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import AtivarVox, {
  TEXTO_BLOQUEADO, TEXTO_PENDENTE, confirmarCodigo, passoDe, pedirCodigo,
  precisaAtivar, soDigitos, verificarDeNovo,
} from "./AtivarVox.jsx";
import { api as apiReal } from "../api.js";

/** Tela "Ativar o VOX". Sem navegador nos testes: o fluxo passa pelas
 *  funções puras com a api de verdade (fetch falso, como em
 *  ModalExportar.test) e cada passo é conferido em render estático. */

const AT = (extra = {}) => ({
  licenciado: false, via: null, email: null, status: "sem", admin: false,
  valida_ate: null, mensagem: null, configurado: true, ...extra,
});

/** fetch falso: cada rota responde o que estiver no mapa; erro = {status, detail}. */
function fetchFalso(rotas) {
  const chamadas = [];
  const f = vi.spyOn(globalThis, "fetch").mockImplementation(async (url, opc = {}) => {
    chamadas.push({ url, metodo: opc.method || "GET", corpo: opc.body ? JSON.parse(opc.body) : null });
    const r = rotas[url];
    const resp = typeof r === "function" ? r(chamadas.at(-1)) : r;
    if (resp?.erro) {
      return { ok: false, status: resp.erro, statusText: "erro", json: async () => ({ detail: resp.detail }) };
    }
    return { ok: true, headers: { get: () => "application/json" }, json: async () => resp };
  });
  return { f, chamadas };
}

afterEach(() => vi.restoreAllMocks());

describe("portão do App", () => {
  it("só barra com o servidor de ativação configurado e sem licença", () => {
    expect(precisaAtivar(AT())).toBe(true);
    expect(precisaAtivar(AT({ licenciado: true, via: "chave" }))).toBe(false);
    expect(precisaAtivar(AT({ configurado: false }))).toBe(false);
    expect(precisaAtivar({ configurado: false, licenciado: false })).toBe(false);
    expect(precisaAtivar(null)).toBe(false);
  });

  it("passo de cada estado do backend", () => {
    expect(passoDe(AT())).toBe("email");
    expect(passoDe(AT({ status: "codigo_enviado", email: "a@b.com" }))).toBe("codigo");
    expect(passoDe(AT({ status: "pendente" }))).toBe("pendente");
    expect(passoDe(AT({ status: "bloqueado" }))).toBe("bloqueado");
    expect(passoDe(AT({ status: "ativo", licenciado: true, via: "email" }))).toBe("ativo");
    // licença por chave antiga também libera
    expect(passoDe(AT({ licenciado: true, via: "chave" }))).toBe("ativo");
  });

  it("o campo do código aceita só 6 números", () => {
    expect(soDigitos("12a 3-45678")).toBe("123456");
    expect(soDigitos("")).toBe("");
  });
});

describe("fluxo e-mail -> código", () => {
  it("pede o código, confirma e libera (ativo)", async () => {
    const { chamadas } = fetchFalso({
      "/api/ativacao/codigo": { ok: true, mensagem: "Enviamos um código de 6 dígitos para a@b.com. Ele vale por 1 hora." },
      "/api/ativacao/confirmar": AT({ licenciado: true, via: "email", email: "a@b.com", status: "ativo", mensagem: "VOX ativado." }),
    });
    const r1 = await pedirCodigo(apiReal, "a@b.com");
    expect(r1.passo).toBe("codigo");
    expect(r1.recado).toEqual({ tipo: "ok", texto: "Enviamos um código de 6 dígitos para a@b.com. Ele vale por 1 hora." });
    expect(chamadas[0]).toEqual({ url: "/api/ativacao/codigo", metodo: "POST", corpo: { email: "a@b.com" } });

    const r2 = await confirmarCodigo(apiReal, "a@b.com", "123456");
    expect(chamadas[1]).toEqual({ url: "/api/ativacao/confirmar", metodo: "POST", corpo: { email: "a@b.com", codigo: "123456" } });
    expect(r2.passo).toBe("ativo");
    expect(r2.ativacao.licenciado).toBe(true);
    expect(precisaAtivar(r2.ativacao)).toBe(false);

    const html = renderToStaticMarkup(<AtivarVox api={apiReal} ativacao={r2.ativacao} />);
    expect(html).toContain("VOX ativado.");
    expect(html).toContain("Abrir o VOX");
    expect(html).not.toContain("Tenho uma chave de licença");
  });

  it("aprovação manual: confirma e fica pendente", async () => {
    fetchFalso({
      "/api/ativacao/confirmar": AT({ email: "a@b.com", status: "pendente", mensagem: TEXTO_PENDENTE }),
    });
    const r = await confirmarCodigo(apiReal, "a@b.com", "123456");
    expect(r.passo).toBe("pendente");
    const html = renderToStaticMarkup(<AtivarVox api={apiReal} ativacao={r.ativacao} />);
    expect(html).toContain(TEXTO_PENDENTE);
    expect(html).toContain("Verificar de novo");
    expect(html).toContain("Pedido feito com a@b.com.");
    // a mensagem igual ao texto fixo não aparece duas vezes
    expect(html.split(TEXTO_PENDENTE).length).toBe(2);
  });

  it("bloqueado: não deixa usar o app e oferece só verificar de novo", async () => {
    const { chamadas } = fetchFalso({ "/api/ativacao/verificar": AT({ email: "a@b.com", status: "bloqueado" }) });
    const r = await verificarDeNovo(apiReal);
    expect(chamadas[0]).toMatchObject({ url: "/api/ativacao/verificar", metodo: "POST" });
    expect(r.passo).toBe("bloqueado");
    expect(precisaAtivar(r.ativacao)).toBe(true);
    const html = renderToStaticMarkup(<AtivarVox api={apiReal} ativacao={r.ativacao} />);
    expect(html).toContain(TEXTO_BLOQUEADO);
    expect(html).toContain("Verificar de novo");
    expect(html).not.toContain("Usar outro e-mail");
    expect(html).not.toContain("Receber código");
  });

  it("código errado / expirado / sem internet: mostra a mensagem do backend como vem", async () => {
    fetchFalso({ "/api/ativacao/confirmar": { erro: 400, detail: "Código errado. Confira os 6 dígitos." } });
    const r = await confirmarCodigo(apiReal, "a@b.com", "000000");
    expect(r.passo).toBeUndefined();          // continua no passo do código
    expect(r.recado).toEqual({ tipo: "erro", texto: "Código errado. Confira os 6 dígitos." });

    vi.restoreAllMocks();
    fetchFalso({ "/api/ativacao/confirmar": { erro: 400, detail: "Esse código expirou. Peça um novo." } });
    expect((await confirmarCodigo(apiReal, "a@b.com", "111111")).recado.texto).toBe("Esse código expirou. Peça um novo.");

    vi.restoreAllMocks();
    fetchFalso({ "/api/ativacao/codigo": { erro: 429, detail: "Muitos pedidos. Espere alguns minutos." } });
    const r2 = await pedirCodigo(apiReal, "a@b.com");
    expect(r2.passo).toBeUndefined();
    expect(r2.recado).toEqual({ tipo: "erro", texto: "Muitos pedidos. Espere alguns minutos." });

    const html = renderToStaticMarkup(<AtivarVox api={apiReal} ativacao={AT({ status: "codigo_enviado", email: "a@b.com" })}
      estadoInicial={{ recado: r.recado }} />);
    expect(html).toContain("Código errado. Confira os 6 dígitos.");
    expect(html).toContain('role="alert"');
  });
});

describe("telas de cada passo", () => {
  it("e-mail: campo, botão e link da chave; sem botão de comprar", () => {
    const html = renderToStaticMarkup(<AtivarVox api={apiReal} ativacao={AT()} />);
    expect(html).toContain("Ativar o VOX");
    expect(html).toContain("Seu e-mail");
    expect(html).toContain('type="email"');
    expect(html).toMatch(/<button disabled=""[^>]*>Receber código<\/button>/);
    expect(html).toContain("Tenho uma chave de licença");
    expect(html).not.toMatch(/Comprar/i);
  });

  it("código: 6 dígitos numéricos com autocomplete de código", () => {
    const html = renderToStaticMarkup(
      <AtivarVox api={apiReal} ativacao={AT({ status: "codigo_enviado", email: "a@b.com" })} />);
    expect(html).toContain("a@b.com");
    expect(html).toContain('inputMode="numeric"');
    expect(html).toContain('autoComplete="one-time-code"');
    expect(html).toContain('maxLength="6"');
    expect(html).toMatch(/<button disabled=""[^>]*>Ativar<\/button>/);
    expect(html).toContain("Reenviar código");
    expect(html).toContain("Usar outro e-mail");
  });

  it("com o código completo o Ativar habilita", () => {
    const html = renderToStaticMarkup(
      <AtivarVox api={apiReal} ativacao={AT({ status: "codigo_enviado", email: "a@b.com" })}
        estadoInicial={{ codigo: "123456" }} />);
    expect(html).not.toMatch(/<button disabled=""[^>]*>Ativar<\/button>/);
  });

  it("'Tenho uma chave' mostra o campo VOX- sem compra", () => {
    const html = renderToStaticMarkup(
      <AtivarVox api={apiReal} ativacao={AT()} estadoInicial={{ chave: true }} />);
    expect(html).toContain('placeholder="VOX-..."');
    expect(html).not.toContain("Comprar Vox");
    expect(html).not.toContain("Sem ela o editor abre");
    expect(html).not.toContain("Sem licença — a exportação está bloqueada.");
    expect(html).toContain("Voltar para a ativação por e-mail");
  });
});
