#!/usr/bin/env node
// Opens the Vox Studio on this computer: http://localhost:8000 (PORT=xxxx to change).
// No license and no API key. Inside claude.ai the same editor also has the Claude chat,
// saved projects and connectors; on localhost the editing, preview and export work in the browser.
import { createServer } from "node:http";
import { readFile, stat } from "node:fs/promises";
import { spawn } from "node:child_process";
import path from "node:path";
import { fileURLToPath } from "node:url";

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../../apps/claude-studio");
const port = Number(process.env.PORT) || 8000;
const types = { ".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".json": "application/json", ".webp": "image/webp", ".png": "image/png", ".svg": "image/svg+xml", ".md": "text/plain; charset=utf-8" };

createServer(async (req, res) => {
  try {
    let p = decodeURIComponent(new URL(req.url, "http://x").pathname);
    if (p === "/") p = "/index.html";
    const file = path.join(root, path.normalize(p));
    if (!file.startsWith(root + path.sep)) { res.writeHead(403).end(); return; }
    if (!(await stat(file)).isFile()) throw new Error("not a file");
    res.writeHead(200, { "Content-Type": types[path.extname(file)] || "application/octet-stream", "Cache-Control": "no-cache" });
    res.end(await readFile(file));
  } catch { res.writeHead(404, { "Content-Type": "text/plain" }).end("não encontrado"); }
}).listen(port, "127.0.0.1", () => {
  const url = `http://localhost:${port}`;
  console.log(`\nVox Studio aberto em ${url}\n(sem licença e sem chave). Para parar: Ctrl+C\n`);
  if (!process.env.NO_OPEN) {
    const cmd = process.platform === "darwin" ? ["open", [url]] : process.platform === "win32" ? ["cmd", ["/c", "start", "", url]] : ["xdg-open", [url]];
    try { spawn(cmd[0], cmd[1], { stdio: "ignore", detached: true }).unref(); } catch {}
  }
});
