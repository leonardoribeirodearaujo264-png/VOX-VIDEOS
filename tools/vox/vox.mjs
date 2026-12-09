#!/usr/bin/env node
// Vox tools from the command line (the same tools the vox MCP server offers):
//   node tools/vox/vox.mjs list
//   node tools/vox/vox.mjs <tool> '{"project":"cliente","...":...}'
import { TOOLS, callTool } from "./lib/tools.mjs";
const [name, json] = process.argv.slice(2);
if (!name || name === "list" || name === "--help") {
  for (const t of TOOLS) console.log(`${t.name}: ${t.description}\n  args: ${Object.keys(t.inputSchema.properties).join(", ")}${t.inputSchema.required.length ? " (obrigatórios: " + t.inputSchema.required.join(", ") + ")" : ""}`);
  process.exit(0);
}
let args = {};
try { args = json ? JSON.parse(json) : {}; } catch { console.error("Os argumentos têm de ser um JSON entre aspas simples."); process.exit(2); }
try { console.log(JSON.stringify(await callTool(name, args), null, name === "sync" ? 0 : 1)); }
catch (e) { console.error("ERRO: " + e.message); process.exit(1); }
