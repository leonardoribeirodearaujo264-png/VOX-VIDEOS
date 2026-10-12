// Print do bloco da manchete de uma pagina, com o Chromium headless que o
// Remotion ja instala (chrome-headless-shell), falando CDP pelo WebSocket
// nativo do Node (>= 22). Sem dependencia nenhuma.
//
//   node print_pagina.mjs <chrome.exe> <url> <saida.png> [largura]
//
// Imprime no stdout UMA linha JSON: {titulo, largura, altura, clip} ou
// {erro}. Codigo de saida 0 so quando o PNG foi gravado.
//
// Quem chama (backend/agente/print_pagina.py) ja conferiu a URL (so
// http/https, nunca rede interna) e impoe o tempo limite do processo.

import { spawn } from "node:child_process";
import { writeFileSync } from "node:fs";

const [chrome, url, saida, larguraArg] = process.argv.slice(2);
const LARGURA = Math.max(800, Math.min(1600, Number(larguraArg) || 1200));
const ALTURA = 2200;
const TEMPO_CARGA_MS = 20000;

function falhar(msg) {
  process.stdout.write(JSON.stringify({ erro: String(msg) }) + "\n");
  process.exit(2);
}

if (!chrome || !url || !saida) falhar("uso: print_pagina.mjs <chrome> <url> <saida.png>");

const proc = spawn(chrome, [
  "--headless=new", "--remote-debugging-port=0", "--no-first-run", "--no-default-browser-check",
  "--disable-gpu", "--hide-scrollbars", "--mute-audio", "--disable-extensions",
  "--disable-background-networking", "--lang=pt-BR",
  `--window-size=${LARGURA},${ALTURA}`, "about:blank",
], { stdio: ["ignore", "ignore", "pipe"], windowsHide: true });

let wsBase = null;
let stderr = "";
proc.stderr.setEncoding("utf-8");
proc.stderr.on("data", (d) => {
  stderr += d;
  const m = stderr.match(/DevTools listening on (ws:\/\/[^\s]+)/);
  if (m && !wsBase) { wsBase = m[1]; comecar().catch((e) => { encerrar(); falhar(e.message || e); }); }
});
proc.on("exit", () => { if (!wsBase) falhar("o chrome fechou antes de abrir o DevTools: " + stderr.slice(-300)); });
const relogio = setTimeout(() => { encerrar(); falhar("tempo esgotado abrindo a pagina"); }, TEMPO_CARGA_MS + 15000);

function encerrar() { clearTimeout(relogio); try { proc.kill(); } catch { /* ja morreu */ } }

async function comecar() {
  const porta = new URL(wsBase).port;
  const alvos = await (await fetch(`http://127.0.0.1:${porta}/json`)).json();
  const pagina = alvos.find((t) => t.type === "page");
  if (!pagina) throw new Error("sem aba para abrir a pagina");
  const ws = new WebSocket(pagina.webSocketDebuggerUrl);
  await new Promise((res, rej) => { ws.onopen = res; ws.onerror = () => rej(new Error("websocket do DevTools")); });

  let id = 0;
  const pendentes = new Map();
  const eventos = [];
  ws.onmessage = (ev) => {
    const m = JSON.parse(ev.data);
    if (m.id && pendentes.has(m.id)) {
      const { res, rej } = pendentes.get(m.id);
      pendentes.delete(m.id);
      m.error ? rej(new Error(m.error.message)) : res(m.result);
    } else if (m.method) {
      eventos.push(m.method);
      for (const f of ouvintes) f(m);
    }
  };
  const ouvintes = [];
  const cmd = (method, params = {}) => new Promise((res, rej) => {
    const i = ++id;
    pendentes.set(i, { res, rej });
    ws.send(JSON.stringify({ id: i, method, params }));
  });

  await cmd("Page.enable");
  await cmd("Emulation.setDeviceMetricsOverride", { width: LARGURA, height: ALTURA, deviceScaleFactor: 1, mobile: false });
  const carregou = new Promise((res) => {
    ouvintes.push((m) => { if (m.method === "Page.loadEventFired") res(); });
    setTimeout(res, TEMPO_CARGA_MS);            // pagina que nunca "carrega": segue com o que tem
  });
  await cmd("Page.navigate", { url });
  await carregou;
  await new Promise((r) => setTimeout(r, 1500)); // fontes e imagens do topo

  // esconde o que nao e a materia: aviso de cookies, paywall, modal, iframes de anuncio
  await cmd("Runtime.evaluate", { expression: `(() => {
    const css = document.createElement("style");
    css.textContent = '[class*="cookie" i],[id*="cookie" i],[class*="consent" i],[id*="consent" i],' +
      '[class*="paywall" i],[id*="paywall" i],[class*="modal" i],[class*="overlay" i],[class*="popup" i],' +
      '[class*="newsletter" i],iframe,[class*="ad-" i],[class*="ads" i],[id*="ad-" i],[class*="banner" i],[id*="banner" i]' +
      '{display:none!important;visibility:hidden!important}';
    document.documentElement.appendChild(css);
    document.body.style.overflow = "visible";
    // barra de menu fixa/grudada (imirante.com, 12/10/2026): cobria o titulo
    // na hora do print. Tudo o que fica preso na tela sai do quadro.
    for (const e of document.querySelectorAll("body *")) {
      const p = getComputedStyle(e).position;
      if (p === "fixed" || p === "sticky") e.style.setProperty("display", "none", "important");
    }
  })()` });

  // o bloco do titulo: h1 (+ subtitulo logo abaixo), com folga
  const r = await cmd("Runtime.evaluate", { returnByValue: true, expression: `(() => {
    const vis = (e) => { const r = e.getBoundingClientRect(); return r.width > 40 && r.height > 10; };
    const sels = ['article h1', 'main h1', '[itemprop="headline"]', 'h1.title', 'h1'];
    let h = null;
    for (const s of sels) { for (const e of document.querySelectorAll(s)) { if (vis(e) && e.innerText.trim().length > 12) { h = e; break; } } if (h) break; }
    if (!h) return null;
    h.scrollIntoView({ block: "start" });
    const r = h.getBoundingClientRect();
    let top = r.top + scrollY, bottom = r.bottom + scrollY, left = r.left, right = r.right;
    let n = h.nextElementSibling;
    for (let i = 0; n && i < 2; i++, n = n.nextElementSibling) {
      const nr = n.getBoundingClientRect();
      const txt = (n.innerText || "").trim();
      if (!txt || nr.height > 170 || nr.height < 8) break;
      if (!/^(H2|H3|P|DIV|SPAN)$/.test(n.tagName)) break;
      bottom = Math.max(bottom, nr.bottom + scrollY); left = Math.min(left, nr.left); right = Math.max(right, nr.right);
    }
    const pad = 40;
    const x = Math.max(0, left - pad), y = Math.max(0, top - pad);
    return { x, y, width: Math.min(innerWidth - x, right - left + 2 * pad), height: Math.min(900, bottom - top + 2 * pad),
             titulo: h.innerText.trim().slice(0, 200) };
  })()` });
  const clip = r && r.result && r.result.value;
  if (!clip) throw new Error("nao achei o titulo (h1) nesta pagina");

  const shot = await cmd("Page.captureScreenshot", {
    format: "png", captureBeyondViewport: true,
    clip: { x: clip.x, y: clip.y, width: clip.width, height: clip.height, scale: 1 },
  });
  writeFileSync(saida, Buffer.from(shot.data, "base64"));
  ws.close();
  encerrar();
  process.stdout.write(JSON.stringify({ titulo: clip.titulo, largura: Math.round(clip.width),
    altura: Math.round(clip.height), clip }) + "\n");
  process.exit(0);
}
