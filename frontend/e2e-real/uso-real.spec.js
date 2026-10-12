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
  const campo = page.getByPlaceholder("o que você quer que o agente faça no vídeo?");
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
  await page.getByText("Vídeo saidinha").first().click();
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
  await page.goto("/");
  await page.getByText("Vídeo saidinha").first().click();
  await page.waitForFunction(() => { const v = document.querySelector("video"); return v && v.readyState >= 2; },
    null, { timeout: 120_000 });
  await page.getByTitle("Editar com IA: um agente edita o vídeo a partir do seu pedido").click();
  await expect(page.getByPlaceholder("o que você quer que o agente faça no vídeo?")).toBeVisible();
  await print(page, "editar-com-ia-aberto");

  const t1 = await perguntar(page, "Oi, o que dá pra melhorar nesse vídeo?", "conversa-1-melhorar");
  const antes = await projetoAtual(page);
  expect.soft(t1.erros.length, "erros na conversa 1").toBe(0);

  const t2 = await perguntar(page, "Pesquisa notícias sobre a saidinha de outubro de 2026 e me mostra", "conversa-2-pesquisa");
  expect.soft(t2.erros.length, "erros na conversa 2").toBe(0);
  const cards = await page.locator("[data-resultados] li").count();
  anotar(`cards de resultados: ${cards}`);
  expect.soft(cards, "cards de pesquisa na tela").toBeGreaterThan(0);
  const depois = await projetoAtual(page);
  expect.soft(JSON.stringify(antes.motion) === JSON.stringify(depois.motion), "conversa 1 e 2 nao editam").toBeTruthy();

  const t3 = await perguntar(page, "Usa a segunda e coloca quando eu falar disso", "conversa-3-usa-a-segunda");
  expect.soft(t3.erros.length, "erros na conversa 3").toBe(0);
  await esperarTarefas(page);
  await page.waitForTimeout(2000);
  const p3 = await projetoAtual(page);
  anotar(`motion depois da noticia: ${(p3.motion || []).map((m) => `${m.tipo}@${m.t0}-${m.t1}`).join(", ")}`);
  expect.soft((p3.motion || []).length, "card da noticia na timeline").toBeGreaterThan(0);
  await print(page, "conversa-3-timeline");

  const t4 = await perguntar(page, "Tira um print da manchete e põe com moldura", "conversa-4-print");
  expect.soft(t4.erros.length, "erros na conversa 4").toBe(0);
  await esperarTarefas(page);
  const p4 = await projetoAtual(page);
  const prints = fs.readdirSync(path.join(RAIZ, "_tmp", "base_qualidade", "Projetos", pid, "midia")).filter((f) => f.startsWith("print_"));
  anotar(`prints em midia/: ${prints.join(", ")}; motion: ${(p4.motion || []).map((m) => `${m.tipo}/${m.props?.variante || ""}`).join(", ")}`);
  expect.soft(prints.length, "print da manchete gravado").toBeGreaterThan(0);

  const t5a = await perguntar(page, "Aumenta o card", "conversa-5a-aumenta");
  const t5b = await perguntar(page, "agora diminui um pouco", "conversa-5b-diminui");
  const t5c = await perguntar(page, "joga para o lado direito", "conversa-5c-direita");
  expect.soft(t5a.erros.length + t5b.erros.length + t5c.erros.length, "erros nos ajustes").toBe(0);
  const quadros = await page.locator("[data-quadro]").count();
  anotar(`quadros (miniaturas) no chat: ${quadros}`);
  expect.soft(quadros, "miniatura depois de cada mudanca visual").toBeGreaterThan(0);

  const t6 = await perguntar(page, "Procura uma imagem de um fórum e coloca atrás de mim", "conversa-6-forum");
  expect.soft(t6.erros.length, "erros na conversa 6").toBe(0);
  const p6 = await projetoAtual(page);
  anotar(`fundo depois do forum: ${JSON.stringify(p6.fundo)}`);
  expect.soft(p6.fundo?.modo, "forum como cenario").toBe("cenario");
  const manifesto = JSON.parse(fs.readFileSync(path.join(RAIZ, "_tmp", "base_qualidade", "Projetos", pid, "midia", "assets.json"), "utf-8"));
  anotar(`manifesto: ${manifesto.map((e) => `${e.arquivo}(${e.tipo || "baixada"}:${e.fonte || e.dominio || ""}/${e.licenca || ""})`).join("; ")}`);
  await page.waitForTimeout(3000);
  await print(page, "conversa-6-preview");
});

test("4. fechar e reabrir o projeto: a conversa continua", async ({ page }) => {
  await page.goto("/");
  await page.getByText("Vídeo saidinha").first().click();
  await page.waitForFunction(() => { const v = document.querySelector("video"); return v && v.readyState >= 2; },
    null, { timeout: 120_000 });
  await page.getByTitle("Editar com IA: um agente edita o vídeo a partir do seu pedido").click();
  await expect(page.getByText("Pesquisa notícias sobre a saidinha")).toBeVisible();
  await print(page, "reaberto-historico");
  const t7 = await perguntar(page, "Por que você colocou a notícia nesse tempo?", "conversa-7-por-que");
  expect.soft(t7.erros.length, "erros na conversa 7").toBe(0);
  expect.soft(/\d/.test(t7.resposta), "a explicacao cita um tempo").toBeTruthy();
});

test("5. modelos, Configuracao e Editar com IA entra e sai", async ({ page }) => {
  await page.goto("/");
  await page.getByText("Vídeo saidinha").first().click();
  await page.waitForFunction(() => { const v = document.querySelector("video"); return v && v.readyState >= 2; },
    null, { timeout: 120_000 });
  await page.getByRole("button", { name: "Modelos" }).click();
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
  await page.getByRole("button", { name: /Configurar a chave de IA|IA configurada/ }).click();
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

  const botaoIA = page.getByTitle("Editar com IA: um agente edita o vídeo a partir do seu pedido");
  await botaoIA.click();
  await expect(page.getByPlaceholder("o que você quer que o agente faça no vídeo?")).toBeVisible();
  await expect(page.locator("video").first()).toBeVisible();
  await print(page, "editar-com-ia-entrou");
  await botaoIA.click();
  await expect(page.getByPlaceholder("o que você quer que o agente faça no vídeo?")).toHaveCount(0);
  await print(page, "editar-com-ia-saiu");
});

test("6. exportar e conferir o MP4", async ({ page }) => {
  await page.goto("/");
  await page.getByText("Vídeo saidinha").first().click();
  await page.waitForFunction(() => { const v = document.querySelector("video"); return v && v.readyState >= 2; },
    null, { timeout: 120_000 });
  await page.getByRole("button", { name: "EXPORTAR" }).first().click();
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
