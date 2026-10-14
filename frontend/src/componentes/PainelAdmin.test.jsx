import { afterEach, describe, expect, it, vi } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import PainelAdmin, { acoesDaLinha, dataBR, executarAcao } from "./PainelAdmin.jsx";
import { AtivadoPorEmail } from "./PainelConfig.jsx";
import { api as apiReal } from "../api.js";

/** Seção "Administrador" da Configuração. O que pode quebrar calado: ela
 *  aparecer para quem não é admin, um botão errado por status, ou a ação
 *  ir para a rota errada. */

const USUARIOS = [
  { email: "ana@ex.com", status: "pendente", criado_em: "2026-10-13T12:00:00", liberado_em: null,
    versao_app: "1.2.3", ultimo_acesso: null, observacao: "" },
  { email: "bia@ex.com", status: "ativo", criado_em: "2026-10-10T12:00:00", liberado_em: "2026-10-10T13:00:00",
    versao_app: "1.2.3", ultimo_acesso: "2026-10-14T12:00:00", observacao: "cliente antiga" },
  { email: "caio@ex.com", status: "bloqueado", criado_em: "2026-10-01T12:00:00", liberado_em: null,
    versao_app: null, ultimo_acesso: null, observacao: "" },
];

afterEach(() => vi.restoreAllMocks());

describe("PainelAdmin", () => {
  it("não renderiza nada sem admin", () => {
    const inicial = { usuarios: USUARIOS, aprovacao: "manual" };
    expect(renderToStaticMarkup(<PainelAdmin api={apiReal} ativacao={null} inicial={inicial} />)).toBe("");
    expect(renderToStaticMarkup(
      <PainelAdmin api={apiReal} ativacao={{ admin: false }} inicial={inicial} />)).toBe("");
    // "true" em texto não vale: só o booleano
    expect(renderToStaticMarkup(
      <PainelAdmin api={apiReal} ativacao={{ admin: "true" }} inicial={inicial} />)).toBe("");
  });

  it("lista e-mail, status, datas em pt-BR, versão e os botões certos", () => {
    const html = renderToStaticMarkup(
      <PainelAdmin api={apiReal} ativacao={{ admin: true }}
        inicial={{ usuarios: USUARIOS, aprovacao: "manual" }} />);
    expect(html).toContain("Administrador");
    expect(html).toContain("ana@ex.com");
    expect(html).toContain("bia@ex.com");
    expect(html).toContain("caio@ex.com");
    expect(html).toContain("aguardando");
    expect(html).toContain("13/10/2026");
    expect(html).toContain("versão 1.2.3");
    expect(html).toContain("cliente antiga");
    expect(html).toContain("Liberar novo usuário");
    expect(html).toContain("Aprovar");
    expect(html).toContain("Desbloquear");
    expect(html).toContain("Reenviar e-mail");
    expect(html).toMatch(/aria-pressed="true"[^>]*>manual</);
    expect(html).toContain('aria-label="Filtrar por status"');
  });

  it("botões por status", () => {
    expect(acoesDaLinha("pendente")).toEqual(["aprovar", "bloquear", "reenviar"]);
    expect(acoesDaLinha("ativo")).toEqual(["bloquear", "reenviar"]);
    expect(acoesDaLinha("bloqueado")).toEqual(["desbloquear", "reenviar"]);
  });

  it("datas: pt-BR e vazio vira travessão", () => {
    expect(dataBR("2026-10-13T12:00:00")).toContain("13/10/2026");
    expect(dataBR(null)).toBe("—");
    expect(dataBR("lixo")).toBe("—");
  });

  it("aprovar chama POST /api/ativacao/admin/acao com a ação e o e-mail", async () => {
    const chamadas = [];
    vi.spyOn(globalThis, "fetch").mockImplementation(async (url, opc) => {
      chamadas.push([url, opc.method, JSON.parse(opc.body)]);
      return { ok: true, headers: { get: () => "application/json" },
        json: async () => ({ ok: true, mensagem: "ana@ex.com aprovada." }) };
    });
    const r = await executarAcao(apiReal, "aprovar", "ana@ex.com");
    expect(chamadas).toEqual([["/api/ativacao/admin/acao", "POST", { acao: "aprovar", email: "ana@ex.com" }]]);
    expect(r).toEqual({ tipo: "ok", texto: "ana@ex.com aprovada." });
  });

  it("403 do servidor aparece como vem", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue({
      ok: false, status: 403, statusText: "Forbidden",
      json: async () => ({ detail: "Só o administrador pode fazer isso." }),
    });
    expect(await executarAcao(apiReal, "bloquear", "bia@ex.com"))
      .toEqual({ tipo: "erro", texto: "Só o administrador pode fazer isso." });
  });

  it("as outras rotas do administrador", async () => {
    const urls = [];
    vi.spyOn(globalThis, "fetch").mockImplementation(async (url, opc = {}) => {
      urls.push([url, opc.method || "GET", opc.body ? JSON.parse(opc.body) : null]);
      return { ok: true, headers: { get: () => "application/json" }, json: async () => ({ ok: true }) };
    });
    await apiReal.adminUsuarios("ana", "pendente");
    await apiReal.adminLiberar("novo@ex.com");
    await apiReal.adminAprovacao("automatica");
    expect(urls).toEqual([
      ["/api/ativacao/admin/usuarios?busca=ana&status=pendente", "GET", null],
      ["/api/ativacao/admin/liberar", "POST", { email: "novo@ex.com" }],
      ["/api/ativacao/admin/aprovacao", "POST", { modo: "automatica" }],
    ]);
  });
});

describe("Licença ativada por e-mail (Configuração)", () => {
  it("mostra o e-mail e o botão de trocar", () => {
    const html = renderToStaticMarkup(
      <AtivadoPorEmail api={apiReal} ativacao={{ via: "email", email: "ana@ex.com" }} />);
    expect(html).toContain("Ativado com <strong>ana@ex.com</strong>");
    expect(html).toContain("Usar outro e-mail");
  });

  it("trocar de e-mail pede confirmação", () => {
    const html = renderToStaticMarkup(
      <AtivadoPorEmail api={apiReal} ativacao={{ via: "email", email: "ana@ex.com" }} confirmando />);
    expect(html).toContain("Sim, trocar de e-mail");
    expect(html).toContain("Cancelar");
  });
});
