#!/usr/bin/env node
// The "vox" MCP server: the editing tools (add_clip, trim_clip, set_transition, add_music, add_3d, add_captions, ...)
// over stdio. Registered in .mcp.json at the repo root, so Claude Code and the agents get them as mcp__vox__<tool>.
import { Server } from "@modelcontextprotocol/sdk/server/index.js";
import { StdioServerTransport } from "@modelcontextprotocol/sdk/server/stdio.js";
import { CallToolRequestSchema, ListToolsRequestSchema } from "@modelcontextprotocol/sdk/types.js";
import { TOOLS, callTool } from "./lib/tools.mjs";

const server = new Server({ name: "vox", version: "0.1.0" }, { capabilities: { tools: {} } });
server.setRequestHandler(ListToolsRequestSchema, async () => ({ tools: TOOLS.map(({ name, description, inputSchema }) => ({ name, description, inputSchema })) }));
server.setRequestHandler(CallToolRequestSchema, async (req) => {
  try { const r = await callTool(req.params.name, req.params.arguments || {}); return { content: [{ type: "text", text: JSON.stringify(r) }] }; }
  catch (e) { return { isError: true, content: [{ type: "text", text: "ERRO: " + e.message }] }; }
});
await server.connect(new StdioServerTransport());
