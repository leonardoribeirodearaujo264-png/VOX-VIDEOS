import { expect, test } from "@playwright/test";
import { PID, montarApiFalsa, projetoFalso, sse } from "./apoio.js";

/**
 * A tela "Editar com IA" com o agente independente (12/10/2026): a gaveta
 * tem uma conversa só (o Rápido saiu), mostra cada passo ao vivo, os quadros
 * que o agente gerou e cada versão entregue. Com uma versão, o centro TOCA o
 * final.mp4 dela e a timeline mostra os cortes e as camadas do edicao.json.
 * "Ajustar à mão" abre um projeto novo com a versão como base. A API do
 * agente é falsificada: aqui o que se testa é a tela, não o SDK.
 */

const V1 = { versao: "v1", criado_em: "2026-10-12T15:00:00", duracao: 33.2, notas: "", pedido: "edita",
  camadas: 1, manter: [[0, 1.46], [2.18, 35.3]], tem_legenda: true };

const EDICAO_V1 = {
  versao: "v1", pedido: "edita no automático", duracao_fonte: 35.36, duracao_saida: 33.2,
  manter: [[0, 1.46], [2.18, 35.3]], legenda: { estilo: "08-juridico-premium", ajustes: {} },
  camadas: [{ tipo: "motion", arquivo: "assets/card.webm", t0: 5.8, t1: 10.8, rotulo: "card da notícia",
              saida_t0: 5.08, saida_t1: 10.08 }],
  notas: "card no instante em que ela fala da saidinha",
};

const EVENTOS = [
  { tipo: "rodada", id: "r1", modo: "trabalho" },
  { tipo: "pensando", rotulo: "lendo o pedido" },
  { tipo: "texto", delta: "Plano: cortar as pausas, legenda jurídica e um card com a notícia." },
  { tipo: "etapa", rotulo: "Lê a transcrição", ferramenta: "PowerShell" },
  { tipo: "passo", texto: "renderizando a versao v1" },
  { tipo: "quadro", texto: "folha de 4 quadros de final.mp4", arquivo: "previas/folha_v1.jpg" },
  { tipo: "versao", texto: "versao v1 pronta (33.2 s)", versao: "v1", arquivo: "versoes/v1/final.mp4",
    versoes: [V1] },
  { tipo: "fim", rodada: "r1", versoes_novas: ["v1"], versoes: [V1],
    uso: { custo_usd: 0.84, custo_brl: 4.7, tokens_entrada: 50000, tokens_saida: 3000, turnos: 22,
           segundos: 412, modelo: "claude-opus-5-5" } },
];

async function apiDoAgente(page, { estado, eventos = EVENTOS, versoes = [], novoProjeto = null } = {}) {
  await page.route("**/api/agente/estado", (r) => r.fulfill({
    status: 200, contentType: "application/json",
    body: JSON.stringify(estado || { pronto: true, modelo: "claude-opus-5-5", teto_usd: 3, skills: [] }),
  }));
  await page.route(`**/api/projetos/${PID}/agente/estimativa**`, (r) => r.fulfill({
    status: 200, contentType: "application/json",
    body: JSON.stringify({ minimo_usd: 0.4, maximo_usd: 2, minimo_brl: 2, maximo_brl: 11, aviso: "estimativa" }),
  }));
  await page.route(`**/api/projetos/${PID}/agente/versoes`, (r) => r.fulfill({
    status: 200, contentType: "application/json", body: JSON.stringify({ versoes }),
  }));
  await page.route(`**/api/projetos/${PID}/agente/versao/v1`, (r) => r.fulfill({
    status: 200, contentType: "application/json", body: JSON.stringify(EDICAO_V1),
  }));
  await page.route(`**/api/projetos/${PID}/agente/arquivo/**`, (r) => r.fulfill({ status: 404, body: "" }));
  await page.route(`**/api/projetos/${PID}/agente/ajustar-a-mao`, (r) => r.fulfill({
    status: 200, contentType: "application/json", body: JSON.stringify(novoProjeto),
  }));
  // fluxo atual (Rodada 2): o modo à mão abre a versão NO MESMO projeto
  await page.route(`**/api/projetos/${PID}/agente/modo-mao`, (r) => r.fulfill({
    status: 200, contentType: "application/json",
    body: JSON.stringify({ ...projetoFalso(), modo_mao: { base: "v1" },
                           legenda: { estilo: "08-juridico-premium", ajustes: {}, ativa: true } }),
  }));
  await page.route(`**/api/projetos/${PID}/agente`, (r) => {
    if (r.request().method() === "POST") {
      return r.fulfill({ status: 200, headers: { "content-type": "text/event-stream" }, body: sse(eventos) });
    }
    return r.fulfill({ status: 200, contentType: "application/json",
      body: JSON.stringify({ mensagens: [], versoes, ativa: false }) });
  });
}

async function abrirGaveta(page) {
  await page.goto("/");
  await page.getByText("teste", { exact: true }).first().click();
  await expect(page.locator("video")).toBeVisible();
  await page.getByRole("button", { name: "Editar com IA" }).click();
  await expect(page.getByText("powered by Claude")).toBeVisible();
}

test("o agente trabalha ao vivo e a versão entregue toca no preview", async ({ page }) => {
  await montarApiFalsa(page, { projeto: projetoFalso() });
  await apiDoAgente(page);
  await abrirGaveta(page);
  await expect(page.getByText("pronto", { exact: true })).toBeVisible();
  // uma conversa só: o chat Rápido saiu
  await expect(page.locator("[data-gaveta-ia]").getByRole("button", { name: "Rápido" })).toHaveCount(0);
  expect(await page.locator("body").innerText()).not.toContain("Claude Code");

  const recarregou = [];
  page.on("load", () => recarregou.push(1));
  await page.getByPlaceholder("o que você quer no vídeo?").fill("edita no automático");
  await page.keyboard.press("Enter");

  // cada passo, o quadro que o agente gerou e a versão aparecem na conversa
  await expect(page.getByText("Plano: cortar as pausas")).toBeVisible();
  await expect(page.getByText("renderizando a versao v1")).toBeVisible();
  await expect(page.locator("[data-quadro] img")).toHaveAttribute("src",
    `/api/projetos/${PID}/agente/arquivo/previas/folha_v1.jpg`);
  await expect(page.locator('[data-versao-chat="v1"]')).toBeVisible();

  // o centro passou a tocar o final.mp4 da versão
  await expect(page.locator('[data-versao="v1"]')).toHaveAttribute("aria-pressed", "true");
  await expect(page.locator('[data-player-versao="v1"] video')).toHaveAttribute("src",
    `/api/projetos/${PID}/agente/arquivo/versoes/v1/final.mp4`);
  // a timeline mostra os cortes e as camadas do edicao.json da versão
  const tl = page.locator("[data-timeline-versao]");
  await expect(tl.locator("[data-trecho]")).toHaveCount(2);
  await expect(tl.locator("[data-emenda]")).toHaveCount(1);
  await expect(tl.getByText("card da notícia")).toBeVisible();
  await expect(tl.getByText(/08-juridico-premium/)).toBeVisible();
  await expect(page.getByText(/última: US\$ 0\.84/)).toBeVisible();
  expect(recarregou).toEqual([]);

  // "Editor" volta para a edição à mão do projeto
  await page.locator("[data-editor-manual]").click();
  await expect(page.locator("[data-player-versao]")).toHaveCount(0);
  await expect(page.locator("[data-timeline-versao]")).toHaveCount(0);
});

test("Ajustar à mão abre a versão no modo à mão do mesmo projeto", async ({ page }) => {
  await montarApiFalsa(page, { projeto: projetoFalso() });
  await apiDoAgente(page, { versoes: [V1] });
  await page.goto("/");
  await page.getByText("teste", { exact: true }).first().click();
  // o projeto já tinha uma versão: a barra aparece sem precisar abrir a gaveta
  await page.locator('[data-versao="v1"]').click();
  await expect(page.locator('[data-player-versao="v1"]')).toBeVisible();
  const pedido = page.waitForRequest((r) => r.url().endsWith("/agente/modo-mao") && r.method() === "POST");
  await page.locator("[data-ajustar-a-mao]").click();
  expect((await pedido).postDataJSON()).toEqual({ versao: "v1" });
  // o editor mostra as camadas da versão (sem o player da versão) e avisa
  await expect(page.locator("[data-player-versao]")).toHaveCount(0);
  await expect(page.getByText(/modo à mão: partindo da v1/)).toBeVisible();
});

test("sem chave: a tela diz o motivo e não trava", async ({ page }) => {
  await montarApiFalsa(page, { projeto: projetoFalso() });
  await apiDoAgente(page, { estado: { pronto: false, codigo: "sem_chave",
    motivo: "Falta a chave de API. Abra a Configuracao (engrenagem) e cole a sua chave." } });
  await abrirGaveta(page);
  await expect(page.getByText("sem chave", { exact: true })).toBeVisible();
  await page.getByPlaceholder("o que você quer no vídeo?").fill("edita");
  await page.keyboard.press("Enter");
  await expect(page.getByText("Configuração > chave de API")).toBeVisible();
  await expect(page.getByRole("button", { name: "Parar" })).toHaveCount(0);
});

test("se o stream cai sem fim, a tela diz isso em vez de ficar muda", async ({ page }) => {
  await montarApiFalsa(page, { projeto: projetoFalso() });
  await apiDoAgente(page, { eventos: [
    { tipo: "rodada", id: "r2" },
    { tipo: "pergunta", rodada: "r2", perguntas: [{ question: "Qual notícia?", header: "Notícia",
      options: [{ label: "G1", description: "" }, { label: "CNN", description: "" }] }] },
  ] });
  await abrirGaveta(page);
  await page.getByPlaceholder("o que você quer no vídeo?").fill("põe uma notícia");
  await page.keyboard.press("Enter");
  await expect(page.getByText(/A conexão com o editor caiu/)).toBeVisible();
  await expect(page.getByRole("button", { name: "Parar" })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "responder" })).toHaveCount(0);
});

test("gaveta reaberta no meio de uma rodada se reconecta e acompanha até o fim", async ({ page }) => {
  await montarApiFalsa(page, { projeto: projetoFalso() });
  await apiDoAgente(page);
  // a rodada esta em andamento no backend: o historico diz `ativa`
  await page.route(`**/api/projetos/${PID}/agente`, (r) => r.fulfill({
    status: 200, contentType: "application/json",
    body: JSON.stringify({ mensagens: [{ papel: "eu", texto: "edita no automático" }], versoes: [], ativa: true }),
  }));
  let reconectou = 0;
  await page.route(`**/api/projetos/${PID}/agente/ao-vivo`, (r) => {
    reconectou += 1;
    return r.fulfill({ status: 200, headers: { "content-type": "text/event-stream" }, body: sse([
      { tipo: "reconectado", pedido: "edita no automático", desde: 120 },
      ...EVENTOS.slice(1),
    ]) });
  });
  await abrirGaveta(page);
  await expect(page.locator("[data-gaveta-ia]").getByText("edita no automático", { exact: true })).toBeVisible();
  await expect(page.getByText("renderizando a versao v1")).toBeVisible();
  await expect(page.locator('[data-player-versao="v1"]')).toBeVisible();
  expect(reconectou).toBe(1);
});

test("projeto do Ajustar à mão mostra a conversa do projeto de origem", async ({ page }) => {
  await montarApiFalsa(page, { projeto: projetoFalso() });
  await apiDoAgente(page, { versoes: [V1] });
  await page.route(`**/api/projetos/${PID}/agente`, (r) => r.fulfill({
    status: 200, contentType: "application/json",
    body: JSON.stringify({ mensagens: [{ papel: "eu", texto: "edita no automático" },
      { papel: "ia", texto: "Pronto, a versão 1 está no preview." }],
    versoes: [V1], ativa: false, projeto_agente: "origem-1", nome_projeto_agente: "Vídeo saidinha" }),
  }));
  await abrirGaveta(page);
  await expect(page.locator("[data-conversa-de]")).toContainText("Vídeo saidinha");
  await expect(page.getByText("Pronto, a versão 1 está no preview.")).toBeVisible();
  await expect(page.getByRole("button", { name: "nova conversa" })).toBeVisible();
});
