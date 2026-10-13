import { expect, test } from "@playwright/test";
import { ESTILO_LEGENDA, PID, montarApiFalsa, projetoFalso } from "./apoio.js";

/**
 * Galeria de modelos: os cards aparecem com a miniatura animada (a legenda
 * do card anda sozinha), aplicar manda o POST certo e a tela adota o projeto
 * devolvido, salvar como meu modelo manda o nome, apagar so aparece nos meus.
 */
const MODELOS = [
  { id: "noticia-urgente", nome: "Notícia Urgente", descricao: "Manchetes reais, faixa URGENTE.", origem: "vox",
    legenda: ESTILO_LEGENDA.id, tema: { cor: "FFFFFF", cor_destaque: "FF2B2B", fonte: "Montserrat ExtraBold" },
    marca: { estilo: "barra", cor: "FFFFFF", cor_fundo: "B3121F" }, motion_padrao: { titulo: { fonte: "Anton" } },
    miniatura: { fundo: "#141216", palavras: ["SAIDINHA", "LIBERA", "PRESOS"], titulo: "URGENTE" },
    cadencia: { elementos_a_cada_s: 3, max_simultaneos: 2 } },
  { id: "escritorio", nome: "Escritório", descricao: "meu padrão", origem: "meu", legenda: ESTILO_LEGENDA.id,
    tema: { cor: "FFFFFF", cor_destaque: "D4AF37" }, marca: { estilo: "texto" }, motion_padrao: {}, miniatura: {}, cadencia: {} },
];

test("galeria de modelos: miniatura animada, aplicar, salvar e apagar", async ({ page }) => {
  const projeto = projetoFalso({ revisao: 2 });
  const pedidos = [];
  await montarApiFalsa(page, { projeto, estilos: [ESTILO_LEGENDA] });
  await page.route("**/api/modelos", async (r) => {
    if (r.request().method() === "POST") {
      pedidos.push({ salvar: r.request().postDataJSON() });
      return r.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ ok: true, id: "novo", nome: "Novo" }) });
    }
    return r.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ modelos: MODELOS }) });
  });
  await page.route("**/api/modelos/escritorio", async (r) => {
    pedidos.push({ apagar: "escritorio" });
    return r.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ ok: true }) });
  });
  await page.route(`**/api/projetos/${PID}/modelos/aplicar`, async (r) => {
    pedidos.push({ aplicar: r.request().postDataJSON() });
    const p = { ...projeto, modelo: "noticia-urgente", revisao: 7,
      legenda: { estilo: ESTILO_LEGENDA.id, ajustes: { cor_destaque: "FF2B2B" }, ativa: true },
      marca: { ...projeto.marca, ativa: true, arroba: "@x", estilo: "barra" } };
    return r.fulfill({ status: 200, contentType: "application/json",
      body: JSON.stringify({ ok: true, resumo: "modelo Notícia Urgente aplicado", patch: {}, projeto: p }) });
  });
  await page.goto("/");
  await page.getByText("teste", { exact: true }).first().click();
  await expect(page.locator("video")).toBeVisible();
  await page.getByRole("button", { name: /^Modelos$/ }).click();
  const galeria = page.locator('[data-galeria="modelos"]');
  await expect(galeria).toBeVisible();
  const card = galeria.locator('[data-modelo="noticia-urgente"]');
  await expect(card).toBeVisible();
  await expect(card).toContainText("Notícia Urgente");
  // miniatura animada: a palavra ativa da legenda muda sozinha com o tempo
  const ativaEm = async () => card.evaluate((el) => {
    const spans = [...el.querySelectorAll("span")].filter((s) => /SAIDINHA|LIBERA|PRESOS/.test(s.textContent));
    return spans.findIndex((s) => getComputedStyle(s).display === "inline-block");
  });
  const a = await ativaEm();
  await page.waitForTimeout(800);
  const b = await ativaEm();
  expect(a).toBeGreaterThanOrEqual(0);
  expect(b).not.toBe(a);
  // so o meu tem "apagar"
  await expect(galeria.locator('[data-modelo="escritorio"]').getByText("apagar")).toBeVisible();
  await expect(card.getByText("apagar")).toHaveCount(0);
  // aplicar (Rodada 4): o clique pede ao editor pelo chat ("usa o modelo X")
  // e gera versao nova; o app nao aplica mais o modelo com as proprias ferramentas
  await page.route("**/api/agente/estado", (r) => r.fulfill({ status: 200, contentType: "application/json",
    body: JSON.stringify({ pronto: true, modelo: "claude-opus-5-5", teto_usd: 3, skills: [] }) }));
  await page.route(`**/api/projetos/${PID}/agente**`, async (r) => {
    if (r.request().method() === "POST" && r.request().url().endsWith("/agente")) {
      pedidos.push({ agente: r.request().postDataJSON() });
      return r.fulfill({ status: 200, contentType: "text/event-stream",
        body: 'data: {"tipo": "fim", "uso": null, "versoes": []}\n\n' });
    }
    return r.fulfill({ status: 200, contentType: "application/json",
      body: JSON.stringify({ mensagens: [], ativa: false, versoes: [] }) });
  });
  await card.locator("button").first().click();
  await expect.poll(() => pedidos.find((x) => x.agente)?.agente?.texto).toBe("usa o modelo Notícia Urgente");
  expect(pedidos.some((x) => x.aplicar)).toBe(false);
  // salvar como meu modelo
  await galeria.locator('[data-campo="nome-modelo"]').fill("Escritório 2");
  await galeria.getByText("Salvar como meu modelo").click();
  await expect(page.getByText(/modelo "Escritório 2" salvo/)).toBeVisible();
  expect(pedidos.find((x) => x.salvar)?.salvar).toEqual({ pid: PID, nome: "Escritório 2", descricao: "" });
  // apagar o meu
  await galeria.locator('[data-modelo="escritorio"]').getByText("apagar").click();
  await expect(page.getByText(/modelo "Escritório" apagado/)).toBeVisible();
  expect(pedidos.some((x) => x.apagar === "escritorio")).toBe(true);
});
