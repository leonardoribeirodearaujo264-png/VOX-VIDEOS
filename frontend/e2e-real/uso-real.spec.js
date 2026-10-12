// Uso real, do jeito que a cliente usa: importar, tocar, conversar com o
// agente (API de verdade), modelos, Configuracao, Editar com IA, exportar.
// Um print por passo em _relatorios/uso-real-<data>/. Ver
// playwright.real.config.js para subir o app antes.
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { expect, test } from "@playwright/test";

const AQUI = path.dirname(fileURLToPath(import.meta.url));
const RAIZ = path.resolve(AQUI, "../..");
const DATA = new Date().toISOString().slice(0, 10);
const SAIDA = process.env.VOX_RELATORIO || path.join(RAIZ, "_relatorios", `uso-real-${DATA}`);
const VIDEO = process.env.VOX_VIDEO
  || path.join(RAIZ, "_tmp", "base_qualidade", "Projetos", "20261010-193731-9d87", "source", "Vídeo saidinha.mov");
const API = "http://localhost:8000";
const AGENTE_MAX_MS = 12 * 60_000;

fs.mkdirSync(SAIDA, { recursive: true });
let n = 0;
const nomePrint = (rotulo) => path.join(SAIDA, `${String(++n).padStart(2, "0")}-${rotulo}.png`);
const print = async (page, rotulo) => { await page.screenshot({ path: nomePrint(rotulo), fullPage: false }); };
const log = [];
const anotar = (linha) => { log.push(`${new Date().toISOString().slice(11, 19)} ${linha}`); console.log(linha); };

test.describe.configure({ mode: "serial" });
let pid = null;

async function garantirPid(page) {
  // rodando so os testes finais (-g "5."), o projeto e o mais recente da base
  if (pid) return pid;
  const lista = await (await page.request.get(`${API}/api/projetos`)).json();
  pid = process.env.VOX_PID || lista.sort((a, b) => (a.criado_em < b.criado_em ? 1 : -1))[0].id;
  anotar(`projeto em uso: ${pid}`);
  return pid;
}

/** Abre o projeto deste teste pelo id: a tela inicial ordena pelo mais
 *  recentemente alterado, e "o primeiro Video saidinha" abria outro projeto. */
async function abrirProjeto(page) {
  await garantirPid(page);
  await page.locator(`[data-projeto="${pid}"] button`).first().click();
}

async function projetoAtual(page) {
  await garantirPid(page);
  const r = await page.request.get(`${API}/api/projetos/${pid}`);
  expect(r.ok()).toBeTruthy();
  return r.json();
}

async function esperarTarefas(page, maxMs = 15 * 60_000) {
  // nenhuma tarefa rodando no projeto e fila do Remotion vazia
  await garantirPid(page);
  const fim = Date.now() + maxMs;
  while (Date.now() < fim) {
    const t = await (await page.request.get(`${API}/api/projetos/${pid}/tarefas`)).json().catch(() => ({}));
    const lista = Array.isArray(t) ? t : (t.tarefas || []);
    const rodando = lista.some((x) => x.estado === "rodando");
    const cfg = await (await page.request.get(`${API}/api/config`)).json();
    const fila = cfg?.remotion?.fila || {};
    if (!rodando && !(fila.na_fila > 0) && !(fila.renderizando || []).length) return;
    await page.waitForTimeout(2000);
  }
  throw new Error("tarefas/fila nao terminaram a tempo");
}

async function esperarAgente(page) {
  // a rodada comeca (botao Parar) e termina (ele some)
  const parar = page.getByRole("button", { name: /^Parar/ });
  await parar.waitFor({ state: "visible", timeout: 60_000 });
  await parar.waitFor({ state: "detached", timeout: AGENTE_MAX_MS });
  await page.waitForTimeout(1500);
}

async function perguntar(page, texto, rotulo) {
  const campo = page.getByPlaceholder("o que você quer no vídeo?");
  await campo.fill(texto);
  await campo.press("Enter");
  anotar(`pergunta: ${texto}`);
  await esperarAgente(page);
  const erros = await page.locator(".border-red-900\\/60").allInnerTexts();
  const ultimaIA = await page.locator("[data-mensagem-ia]").last().innerText().catch(() => "");
  anotar(`resposta: ${ultimaIA.slice(0, 300).replace(/\n/g, " ")}`);
  if (erros.length) anotar(`ERROS NO CHAT: ${erros.join(" | ").slice(0, 400)}`);
  await print(page, rotulo);
  return { erros, resposta: ultimaIA };
}

test.afterAll(async () => {
  fs.writeFileSync(path.join(SAIDA, "log.txt"), log.join("\n"), "utf-8");
});

test("1. importar o video e preparar (Fazer tudo)", async ({ page }) => {
  await page.goto("/");
  await print(page, "inicio");
  await page.locator('input[type="file"][accept="video/*"]').first().setInputFiles(VIDEO);
  const video = page.locator("video");
  await expect(video).toBeVisible({ timeout: 4 * 60_000 });
  await page.waitForFunction(() => { const v = document.querySelector("video"); return v && v.readyState >= 2; },
    null, { timeout: 4 * 60_000 });
  const lista = await (await page.request.get(`${API}/api/projetos`)).json();
  pid = lista.sort((a, b) => (a.criado_em < b.criado_em ? 1 : -1))[0].id;
  anotar(`projeto importado: ${pid}`);
  await print(page, "importado");

  await page.getByRole("button", { name: "Mídia" }).click();          // biblioteca Mídia (redesenho)
  await page.getByRole("button", { name: "Fazer tudo" }).click();
  await page.waitForTimeout(3000);
  await esperarTarefas(page, 20 * 60_000);
  const p = await projetoAtual(page);
  expect(p.etapas.transcricao).toBeTruthy();
  anotar(`fazer tudo: ${p.cortes.length} cortes, legenda ${p.legenda.estilo}, ${(p.motion || []).length} motion`);
  await page.waitForTimeout(1500);
  await print(page, "fazer-tudo");
});

test("2. tocar o preview inteiro sem travar nem tela preta", async ({ page }) => {
  await page.goto("/");
  await abrirProjeto(page);
  await page.waitForFunction(() => { const v = document.querySelector("video"); return v && v.readyState >= 2; },
    null, { timeout: 120_000 });
  const p = await projetoAtual(page);
  const nCortes = (p.cortes || []).filter((c) => c.ativo !== false).length;
  await page.evaluate(() => {
    const v = document.querySelector("video");
    window.__seeks = 0; window.__amostras = []; window.__ultimoT = -1; window.__travadas = 0;
    v.addEventListener("seeking", () => { window.__seeks++; });
    const c = document.createElement("canvas"); c.width = 64; c.height = 112;
    const ctx = c.getContext("2d", { willReadFrequently: true });
    window.__iv = setInterval(() => {
      const fonte = document.querySelector("canvas.absolute") || v;
      try {
        ctx.drawImage(fonte, 0, 0, 64, 112);
        const d = ctx.getImageData(0, 0, 64, 112).data; let s = 0;
        for (let i = 0; i < d.length; i += 4) s += d[i] + d[i + 1] + d[i + 2];
        const media = s / (d.length / 4) / 3;
        if (!v.paused && v.currentTime === window.__ultimoT) window.__travadas++;
        window.__ultimoT = v.currentTime;
        window.__amostras.push([Math.round(v.currentTime * 100) / 100, Math.round(media)]);
      } catch (e) { window.__amostras.push([v.currentTime, "erro:" + e.message]); }
    }, 500);
  });
  await page.getByTitle("Reproduzir (Espaço)").click();
  const inicio = Date.now();
  await page.waitForFunction(() => { const v = document.querySelector("video"); return v && v.paused && v.currentTime > 5; },
    null, { timeout: 120_000 });
  const segundos = (Date.now() - inicio) / 1000;
  const r = await page.evaluate(() => { clearInterval(window.__iv); return { seeks: window.__seeks, amostras: window.__amostras, travadas: window.__travadas }; });
  const escuras = r.amostras.filter(([, m]) => typeof m === "number" && m < 12);
  anotar(`preview tocou ${segundos.toFixed(1)}s de relogio; ${r.seeks} buscas para ${nCortes} cortes; ${escuras.length} amostras escuras de ${r.amostras.length}; ${r.travadas} amostras paradas`);
  fs.writeFileSync(path.join(SAIDA, "preview-amostras.json"), JSON.stringify(r, null, 1));
  await print(page, "preview-fim");
  expect.soft(r.seeks).toBeLessThanOrEqual(nCortes + 2);
  expect.soft(escuras.length).toBe(0);
  expect.soft(r.travadas).toBeLessThanOrEqual(2);
});

test("3. conversa com o agente (API real)", async ({ page }) => {
  // agente independente (12/10/2026): conversa e pesquisa NAO criam versao;
  // a edicao de verdade e coberta em e2e-real/agente-independente.spec.js
  await page.goto("/");
  await abrirProjeto(page);
  await page.waitForFunction(() => { const v = document.querySelector("video"); return v && v.readyState >= 2; },
    null, { timeout: 120_000 });
  await page.getByRole("button", { name: "IA", exact: true }).click();
  await expect(page.getByPlaceholder("o que você quer no vídeo?")).toBeVisible();
  await print(page, "editar-com-ia-aberto");
  const versoes = async () => ((await (await page.request.get(`${API}/api/projetos/${pid}/agente/versoes`)).json()).versoes || []).length;
  const antes = await versoes();

  const t1 = await perguntar(page, "Oi, o que dá pra melhorar nesse vídeo?", "conversa-1-melhorar");
  expect.soft(t1.erros.length, "erros na conversa 1").toBe(0);
  expect.soft(t1.resposta.length, "o agente respondeu").toBeGreaterThan(40);

  const t2 = await perguntar(page, "Pesquisa notícias sobre a saidinha de outubro de 2026 e me mostra", "conversa-2-pesquisa");
  expect.soft(t2.erros.length, "erros na conversa 2").toBe(0);
  const cards = await page.locator("[data-resultados] li").count();
  anotar(`cards de resultados: ${cards}`);
  expect.soft(cards, "cards de pesquisa na tela").toBeGreaterThan(0);
  expect.soft(await versoes(), "conversa e pesquisa nao criam versao").toBe(antes);
});

test("4. fechar e reabrir o projeto: a conversa continua", async ({ page }) => {
  await page.goto("/");
  await abrirProjeto(page);
  await page.waitForFunction(() => { const v = document.querySelector("video"); return v && v.readyState >= 2; },
    null, { timeout: 120_000 });
  await page.getByRole("button", { name: "IA", exact: true }).click();
  await expect(page.getByText("Pesquisa notícias sobre a saidinha").first()).toBeVisible();
  await expect(page.locator("[data-resultados]").first()).toBeVisible();
  await print(page, "reaberto-historico");
  const t7 = await perguntar(page, "Qual daquelas notícias combina mais com a minha fala, e por quê?", "conversa-7-qual");
  expect.soft(t7.erros.length, "erros na conversa 7").toBe(0);
});

test("5. modelos, Configuracao e Editar com IA entra e sai", async ({ page }) => {
  await page.goto("/");
  await abrirProjeto(page);
  await page.waitForFunction(() => { const v = document.querySelector("video"); return v && v.readyState >= 2; },
    null, { timeout: 120_000 });
  await page.getByRole("button", { name: "Modelos" }).click();       // trilho da esquerda
  await page.waitForTimeout(800);
  await print(page, "modelos-galeria");
  const cartoes = page.locator("button:has(> div), button").filter({ hasText: /./ });
  const nomes = ["Jurídico premium", "Notícia urgente", "Minimalista"];
  for (const nome of nomes) {
    const botao = page.getByRole("button", { name: new RegExp(nome, "i") }).first();
    if (!(await botao.count())) { anotar(`modelo nao encontrado: ${nome}`); continue; }
    await botao.click();
    await page.waitForTimeout(2000);
    await esperarTarefas(page);
    const p = await projetoAtual(page);
    const m = (p.motion || [])[0];
    if (m) {
      await page.evaluate((t) => { document.querySelector("video").currentTime = t; }, (m.t0 + m.t1) / 2);
      await page.waitForTimeout(1500);
    }
    anotar(`modelo ${nome}: motion ${(p.motion || []).map((x) => x.tipo).join(",")}; divisoes ${(p.divisoes || []).length}; legenda ${p.legenda?.estilo}`);
    await print(page, `modelo-${nome.toLowerCase().replace(/[^a-z]+/g, "-")}`);
  }
  void cartoes;

  const t0 = Date.now();
  await page.keyboard.press("Escape");                               // fecha a biblioteca Modelos
  await page.getByRole("button", { name: /Configuração/ }).click();
  await expect(page.getByText(/Motion graphics/).first()).toBeVisible();
  const ms = Date.now() - t0;
  anotar(`Configuracao abriu em ${ms} ms`);
  expect.soft(ms).toBeLessThan(1000);
  await print(page, "configuracao");
  await page.keyboard.press("Escape");
  await page.waitForTimeout(500);
  const aindaAberta = await page.getByText(/Motion graphics/).first().isVisible().catch(() => false);
  anotar(`Esc fecha a Configuracao: ${!aindaAberta}`);
  expect.soft(aindaAberta, "Esc fecha a Configuracao").toBeFalsy();
  if (aindaAberta) await page.locator(".fixed.inset-0 button").first().click().catch(() => {});

  const botaoIA = page.getByRole("button", { name: "IA", exact: true });
  await botaoIA.click();
  await expect(page.getByPlaceholder("o que você quer no vídeo?")).toBeVisible();
  await expect(page.locator("video").first()).toBeVisible();          // a gaveta nunca esconde o video
  await print(page, "editar-com-ia-entrou");
  await botaoIA.click();
  await expect(page.getByPlaceholder("o que você quer no vídeo?")).toHaveCount(0);
  await print(page, "editar-com-ia-saiu");
});

test("5b. redesenho: bibliotecas, propriedades, timeline, inicio", async ({ page }) => {
  await page.goto("/");
  await print(page, "inicio-cards");
  const cards = await page.locator("article").count();
  anotar(`inicio: ${cards} cards de projeto`);
  expect.soft(cards).toBeGreaterThan(0);
  await abrirProjeto(page);
  await page.waitForFunction(() => { const v = document.querySelector("video"); return v && v.readyState >= 2; },
    null, { timeout: 120_000 });

  // barra de cima: um Exportar so, nome editavel, estado de salvamento
  expect.soft(await page.getByRole("button", { name: /^Exportar$/ }).count(), "um unico Exportar").toBe(1);
  await expect(page.locator("[data-salvamento]")).toBeVisible();
  await page.locator("[data-nome-projeto]").click();
  await page.getByLabel("nome do projeto").fill("Vídeo saidinha");
  await page.keyboard.press("Enter");
  await page.waitForTimeout(800);

  // timeline: miniaturas no clipe, onda no audio, botoes das trilhas, "+" entre segmentos
  await page.waitForFunction(() => {
    const c = document.querySelector("[data-clipe]");
    return c && getComputedStyle(c).backgroundImage.includes("tira.jpg");
  }, null, { timeout: 60_000 }).catch(() => {});
  const tl = await page.evaluate(() => ({
    tira: !!document.querySelector("[data-clipe]") && getComputedStyle(document.querySelector("[data-clipe]")).backgroundImage.includes("tira.jpg"),
    onda: document.querySelectorAll("[data-timeline] svg polygon").length,
    botoesTrilha: document.querySelectorAll("[data-trilha]").length,
    mais: document.querySelectorAll("[data-mais]").length,
  }));
  anotar(`timeline: tira=${tl.tira} ondas=${tl.onda} botoes=${tl.botoesTrilha} mais=${tl.mais}`);
  expect.soft(tl.tira, "miniaturas do video no clipe").toBeTruthy();
  expect.soft(tl.onda, "onda do audio").toBeGreaterThan(0);
  expect.soft(tl.botoesTrilha, "travar/ocultar/mudo").toBe(5);
  await page.locator('[data-trilha="A1:muda"]').click();
  expect.soft(await page.evaluate(() => document.querySelector("video").muted), "mudo no preview").toBe(true);
  await page.locator('[data-trilha="A1:muda"]').click();
  await print(page, "redesenho-timeline");

  // biblioteca: abre, arrasta um item para o preview, Esc fecha
  await page.getByRole("button", { name: "Texto" }).click();
  await expect(page.locator('[data-biblioteca-painel="texto"]')).toBeVisible();
  await print(page, "redesenho-biblioteca-texto");
  const item = page.locator('[data-item="titulo"]');
  const palco = page.locator("video").first();
  await item.dragTo(palco);
  await page.waitForTimeout(2500);
  const p = await projetoAtual(page);
  const titulos = (p.motion || []).filter((m) => m.tipo === "titulo");
  anotar(`arrastar titulo para o preview: ${titulos.length} titulo(s) no projeto`);
  expect.soft(titulos.length, "arrastar da biblioteca para o video").toBeGreaterThan(0);
  await expect(page.locator('[data-painel="propriedades"]')).toBeVisible();
  await print(page, "redesenho-propriedades");
  // propriedades: largura, grade de posicao, tempo, entrada/saida, travar, duplicar, apagar
  const props = await page.locator('[data-painel="propriedades"]').innerText();
  for (const r of ["Largura", "Posição", "Início", "Fim", "Entrada", "Saída", "Travar", "Duplicar", "Apagar"]) {
    expect.soft(props.includes(r), `propriedade ${r}`).toBeTruthy();
  }
  await page.keyboard.press("Escape");                                 // desmarca
  await expect(page.locator('[data-painel="propriedades-vazio"]')).toBeVisible();
  await page.keyboard.press("Escape");                                 // fecha a biblioteca
  await expect(page.locator('[data-biblioteca-painel]')).toHaveCount(0);

  // "+" entre segmentos abre a biblioteca no instante da emenda
  const mais = page.locator("[data-mais]").first();
  if (await mais.count()) {
    await mais.click();
    await expect(page.locator('[data-biblioteca-painel="motion"]')).toBeVisible();
    await page.keyboard.press("Escape");
  }
  // voltar ao inicio pelo trilho
  await page.getByRole("button", { name: "Projetos" }).click();
  await expect(page.locator('[data-tela="inicio"]')).toBeVisible();
  await print(page, "redesenho-voltou-ao-inicio");
});

test("6. exportar e conferir o MP4", async ({ page }) => {
  await page.goto("/");
  await abrirProjeto(page);
  await page.waitForFunction(() => { const v = document.querySelector("video"); return v && v.readyState >= 2; },
    null, { timeout: 120_000 });
  await page.getByRole("button", { name: /^Exportar$/ }).click();
  await page.getByRole("button", { name: "FINALIZAR E GERAR VÍDEO" }).click();
  await print(page, "exportando");
  await esperarTarefas(page, 30 * 60_000);
  await page.waitForTimeout(2000);
  await print(page, "exportado");
  const mp4 = await page.request.get(`${API}/api/projetos/${pid}/arquivo/renders/final.mp4`);
  expect(mp4.ok()).toBeTruthy();
  const destino = path.join(SAIDA, "final.mp4");
  fs.writeFileSync(destino, Buffer.from(await mp4.body()));
  const p = await projetoAtual(page);
  anotar(`MP4: ${destino} (${(fs.statSync(destino).size / 1048576).toFixed(1)} MB), ultimo_render ${JSON.stringify(p.ultimo_render || {})}`);
  fs.writeFileSync(path.join(SAIDA, "projeto-final.json"), JSON.stringify(p, null, 1));
});
