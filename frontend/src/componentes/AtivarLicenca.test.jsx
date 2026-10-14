import { describe, expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import AtivarLicenca, { EstadoValidacao } from "./AtivarLicenca.jsx";

/** Seção de licença da Configuração. Render estático: o que pode quebrar
 *  calado é o botão de compra sumir, o preço errado ou a pessoa sem chave
 *  não achar o "reenviar". */
const api = {};
const SITE = "https://site.exemplo/comprar";

describe("AtivarLicenca", () => {
  it("sem licença: campo da chave, botão de compra com preço e link de reenvio", () => {
    const html = renderToStaticMarkup(
      <AtivarLicenca api={api} lic={{ ativa: false, preco: "R$ 470,00", url_comprar: SITE }} />);
    expect(html).toContain("Sem licença — a exportação está bloqueada.");
    expect(html).toContain('placeholder="VOX-..."');
    expect(html).toContain("Comprar Vox — R$ 470,00");
    expect(html).toContain("Já comprei e perdi a chave");
    expect(html).not.toContain('placeholder="e-mail usado na compra"');
    // "Ativar" nasce desabilitado: sem chave colada não há o que conferir
    expect(html).toMatch(/<button disabled=""[^>]*>Ativar<\/button>/);
  });

  it("o preço tem padrão mesmo se o backend antigo não mandar", () => {
    const html = renderToStaticMarkup(<AtivarLicenca api={api} lic={{ ativa: false, url_comprar: SITE }} />);
    expect(html).toContain("Comprar Vox — R$ 470,00");
  });

  it("formulário de reenvio pede o e-mail da compra", () => {
    const html = renderToStaticMarkup(
      <AtivarLicenca api={api} lic={{ ativa: false, url_comprar: SITE }} reenvioAberto />);
    expect(html).toContain('type="email"');
    expect(html).toContain('placeholder="e-mail usado na compra"');
    expect(html).toMatch(/<button disabled=""[^>]*>Reenviar chave<\/button>/);
    expect(html).not.toContain("Já comprei e perdi a chave");
  });

  it("licença revogada no site: mostra o motivo no lugar do aviso genérico", () => {
    const html = renderToStaticMarkup(
      <AtivarLicenca api={api} lic={{
        ativa: false, motivo: "sem chave", url_comprar: SITE,
        validacao: { status: "revogada", mensagem: "Essa chave foi revogada." },
      }} />);
    expect(html).toContain("Essa chave foi revogada.");
    expect(html).not.toContain("Sem licença — a exportação está bloqueada.");
    expect(html).toContain("Comprar Vox");
  });

  it("ativa: mostra o cliente e esconde compra e reenvio", () => {
    const html = renderToStaticMarkup(
      <AtivarLicenca api={api} lic={{
        ativa: true, cliente: "Maria", vence_em: null,
        validacao: { status: "ok", em: "2026-10-13T10:00:00" },
      }} />);
    expect(html).toContain("Licenciado para <strong>Maria</strong>");
    expect(html).toContain("sem prazo");
    expect(html).toContain("Confirmada no site do VOX em 13/10/2026.");
    expect(html).not.toContain("Comprar Vox");
    expect(html).not.toContain("perdi a chave");
  });

  it("sem site configurado (pagamento em pausa): sem comprar e sem reenviar", () => {
    const html = renderToStaticMarkup(<AtivarLicenca api={api} lic={{ ativa: false, url_comprar: "" }} />);
    expect(html).toContain('placeholder="VOX-..."');
    expect(html).not.toContain("Comprar Vox");
    expect(html).not.toContain("perdi a chave");
  });

  it("ativada sem internet: avisa que a confirmação fica pendente", () => {
    const html = renderToStaticMarkup(<EstadoValidacao validacao={{ status: "pendente" }} />);
    expect(html).toContain("Ativada sem internet");
    expect(renderToStaticMarkup(<EstadoValidacao validacao={null} />)).toBe("");
  });
});
