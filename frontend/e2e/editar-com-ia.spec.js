import { expect, test } from "@playwright/test";
import { PID, montarApiFalsa, projetoFalso, sse } from "./apoio.js";

/**
 * A tela "Editar com IA": aparece pelo menu, mostra cada passo do agente ao
 * vivo, aplica a ação na timeline SEM recarregar, pergunta quando o agente
 * pergunta e dá o custo no fim. A API do agente é falsificada: aqui o que se
 * testa é a tela, não o SDK.
 */

const EVENTOS_AGENTE = [
  { tipo: "rodada", id: "r1", modo: "agente" },
  { tipo: "pensando", rotulo: "lendo o pedido" },
  { tipo: "texto", delta: "Vou cortar os silêncios e colocar o calendário." },
  { tipo: "etapa", rotulo: "pesquisando: saidinha temporária", ferramenta: "WebSearch" },
  { tipo: "acao", ferramenta: "inserir_elemento_3d", rotulo: "elemento 3D na tela",
    resumo: "calendario-dourado de 2.0s a 5.0s com o texto '15/03'",
    patch: { elementos3d: [{ id: "e3d1", elemento: "calendario-dourado", t0: 2.0, t1: 5.0,
                             texto: "15/03", x: 0.5, y: 0.32, escala: 0.42 }] },
    areas: ["elementos"], projeto: null },
  { tipo: "fim", acoes: 1, rodada: "r1",
    uso: { custo_usd: 0.031, custo_brl: 0.17, tokens_entrada: 5000, tokens_saida: 300,
           turnos: 3, acoes: 1, segundos: 12.3, modelo: "claude-opus-5-5" } },
];

async function apiDoAgente(page, { estado, eventos = EVENTOS_AGENTE } = {}) {
  await page.route("**/api/agente/estado", (r) => r.fulfill({
    status: 200, contentType: "application/json",
    body: JSON.stringify(estado || { pronto: true, modelo: "claude-opus-5-5", teto_usd: 2, skills: [] }),
  }));
  await page.route(`**/api/projetos/${PID}/agente/estimativa**`, (r) => r.fulfill({
    status: 200, contentType: "application/json",
    body: JSON.stringify({ minimo_usd: 0.05, maximo_usd: 0.2, minimo_brl: 0.28, maximo_brl: 1.1,
                           aviso: "estimativa" }),
  }));
  await page.route(`**/api/projetos/${PID}/agente`, (r) => {
    if (r.request().method() === "POST") {
      return r.fulfill({ status: 200, headers: { "content-type": "text/event-stream" }, body: sse(eventos) });
    }
    return r.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ mensagens: [] }) });
  });
}

test("o menu abre a tela, o agente age e a timeline mostra sem recarregar", async ({ page }) => {
  await montarApiFalsa(page, { projeto: projetoFalso() });
  await apiDoAgente(page);
  await page.goto("/");
  await page.getByText("teste", { exact: true }).first().click();
  await expect(page.locator("video")).toBeVisible();

  const botao = page.getByRole("button", { name: "Editar com IA" });
  await botao.click();
  await expect(page.getByText("powered by Claude")).toBeVisible();
  await expect(page.getByText("pronto", { exact: true })).toBeVisible();
  // sem "Claude Code" em lugar nenhum da tela
  expect(await page.locator("body").innerText()).not.toContain("Claude Code");

  const recarregou = [];
  page.on("load", () => recarregou.push(1));

  await page.getByPlaceholder("o que você quer que o agente faça no vídeo?").fill("coloca o calendário");
  await page.keyboard.press("Enter");

  // cada passo do agente aparece na conversa
  await expect(page.getByText("pesquisando: saidinha temporária")).toBeVisible();
  await expect(page.getByText("elemento 3D na tela")).toBeVisible();
  await expect(page.getByText("Vou cortar os silêncios")).toBeVisible();
  // ... e a timeline ganhou o elemento 3D
  await expect(page.getByTitle("calendario-dourado 15/03")).toBeVisible();
  // custo no fim
  await expect(page.getByText(/última: US\$ 0\.031/)).toBeVisible();
  expect(recarregou).toEqual([]);
  // a rodada virou UM passo de desfazer
  await expect(page.getByTitle("Desfazer (Ctrl+Z)")).toBeEnabled();
});

test("sem chave: a tela diz o motivo e nao trava", async ({ page }) => {
  await montarApiFalsa(page, { projeto: projetoFalso() });
  await apiDoAgente(page, { estado: { pronto: false, codigo: "sem_chave",
    motivo: "Falta a chave de API. Abra a Configuracao (engrenagem) e cole a sua chave." } });
  await page.goto("/");
  await page.getByText("teste", { exact: true }).first().click();
  await page.getByRole("button", { name: "Editar com IA" }).click();
  await expect(page.getByText("sem chave", { exact: true })).toBeVisible();
  await expect(page.getByText(/Falta a chave de API/)).toBeVisible();
  await page.getByPlaceholder("o que você quer que o agente faça no vídeo?").fill("edita");
  await page.keyboard.press("Enter");
  // nao fica "rodando": o erro aparece na conversa e o campo volta
  await expect(page.getByText("Configuração > chave de API")).toBeVisible();
  await expect(page.getByRole("button", { name: "Parar" })).toHaveCount(0);
});

test("se o stream cai sem fim, a tela diz isso em vez de ficar muda", async ({ page }) => {
  // `route.fulfill` nao mantem um SSE aberto: o corpo chega inteiro e fecha.
  // E exatamente o caso de conexao caida -- a pergunta chegou e a ligacao
  // morreu antes do `fim`. (O painel da pergunta em si e testado por render
  // em EditarComIA.test.jsx; a resposta chegando ao SDK, em
  // testes/test_agente_sessao.py.)
  await montarApiFalsa(page, { projeto: projetoFalso() });
  await apiDoAgente(page, { eventos: [
    { tipo: "rodada", id: "r2" },
    { tipo: "pergunta", rodada: "r2", perguntas: [{ question: "Qual cor da legenda?", header: "Cor",
      options: [{ label: "amarela", description: "" }, { label: "branca", description: "" }] }] },
  ] });
  await page.goto("/");
  await page.getByText("teste", { exact: true }).first().click();
  await page.getByRole("button", { name: "Editar com IA" }).click();
  await page.getByPlaceholder("o que você quer que o agente faça no vídeo?").fill("muda a legenda");
  await page.keyboard.press("Enter");
  await expect(page.getByText(/A conexão com o editor caiu/)).toBeVisible();
  await expect(page.getByRole("button", { name: "Parar" })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "responder" })).toHaveCount(0);
});

test("a aba do chat simples agora se chama Rápido e continua la", async ({ page }) => {
  await montarApiFalsa(page, { projeto: projetoFalso() });
  await apiDoAgente(page);
  await page.goto("/");
  await page.getByText("teste", { exact: true }).first().click();
  await page.getByRole("button", { name: "Rápido" }).click();
  await expect(page.getByPlaceholder("o que você quer mudar no vídeo?")).toBeVisible();
});
