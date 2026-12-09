// The Vox editing tools, shared by the MCP server (mcp.mjs) and the command line (vox.mjs).
// Each tool loads projects/<project>/project.json, changes it and saves it. To show the change in the
// Vox preview, call `sync` and write its result to the Vox database (claude-artifacts db_write).
import { existsSync, readFileSync, writeFileSync } from "node:fs";
import path from "node:path";
import * as V from "./project.mjs";

const P = { project: { type: "string", description: "nome do projeto (pasta em projects/)" } };
const clip = { clip: { type: ["string", "number"], description: "número do clipe na ordem (1, 2...) ou id; padrão 1" } };
const credit = { credit: { type: "object", description: "{source, author, license, url} se o arquivo não veio do media.mjs" } };
const pos = { position: { type: "string", enum: Object.keys(V.POSITIONS) } };
const t = (name, description, properties, required, run, edits = true) => ({ name, description, inputSchema: { type: "object", properties: { ...P, ...properties }, required: ["project", ...required] }, run, edits });

export const TOOLS = [
  t("new_project", "Cria um projeto do Vox (pasta projects/<nome>). format: 9:16 (padrão, Reels/TikTok/Shorts 1080x1920), 1:1, 4:5, 16:9.", { format: { type: "string", enum: Object.keys(V.FORMATS) } }, [], (a) => { const p = V.newProject(a.project, a.format || "9:16"); return { projeto: p.name, pid: p.pid }; }, false),
  t("status", "Mostra o projeto: clipes, cortes, músicas, B-roll, zooms, legendas, itens, créditos e arquivos que ainda precisam de upload.", {}, [], (a, p) => V.brief(p), false),
  t("add_clip", "Coloca um vídeo ou foto no vídeo principal (no fim, ou em position). path relativo à raiz do repo. asset_id = opaque_id do upload_asset do arquivo no Vox.", { path: { type: "string" }, asset_id: { type: "string" }, position: { type: "number" }, duration: { type: "number", description: "fotos: segundos na tela" } }, ["path"], (a, p) => V.addClip(p, a)),
  t("trim_clip", "Apara um clipe: in/out em segundos do arquivo; volume 0-2; fit cover|contain; duration para fotos.", { ...clip, in: { type: "number" }, out: { type: "number" }, volume: { type: "number" }, fit: { type: "string", enum: ["cover", "contain"] }, duration: { type: "number" } }, [], (a, p) => V.trimClip(p, a)),
  t("cut_silences", "Tira trechos de um clipe, em segundos DO ARQUIVO (como vêm da análise / auto-editor): ranges [[ini, fim], ...]. Legendas, zooms e itens depois andam junto.", { ...clip, ranges: { type: "array", items: { type: "array", items: { type: "number" } } } }, ["ranges"], (a, p) => V.cutSource(p, a)),
  t("cut_range", "Tira um trecho do vídeo FINAL (segundos da saída), atravessando clipes.", { start: { type: "number" }, end: { type: "number" } }, ["start", "end"], (a, p) => V.cutOutput(p, a)),
  t("set_transition", "Transição de entrada de um clipe (não vale para o primeiro): type none|fade|slide|zoom|wipe, duration 0.1-2 s (rápida: 0.2-0.4).", { ...clip, type: { type: "string", enum: V.TRANSITIONS }, duration: { type: "number" } }, ["clip", "type"], (a, p) => V.setTransition(p, a)),
  t("move_clip", "Muda a ordem de um clipe (to = nova posição, 1 = primeiro).", { ...clip, to: { type: "number" } }, ["clip", "to"], (a, p) => V.moveClip(p, a)),
  t("remove_clip", "Tira um clipe do vídeo principal.", { ...clip }, ["clip"], (a, p) => V.removeClip(p, a)),
  t("add_music", "Coloca música de licença livre (baixada pelo media.mjs, que grava a licença). volume_db relativo à voz: -18 (padrão, 15-20 dB abaixo da fala). start/length em s do vídeo; in = s do arquivo; fade_in/fade_out.", { path: { type: "string" }, asset_id: { type: "string" }, volume_db: { type: "number" }, start: { type: "number" }, length: { type: "number" }, in: { type: "number" }, fade_in: { type: "number" }, fade_out: { type: "number" }, ...credit }, ["path"], (a, p) => V.addMusic(p, a)),
  t("set_music", "Ajusta uma música (music = id ou número): volume_db, start, length, in, fade_in, fade_out, duck.", { music: { type: ["string", "number"] }, volume_db: { type: "number" }, start: { type: "number" }, length: { type: "number" }, in: { type: "number" }, fade_in: { type: "number" }, fade_out: { type: "number" }, duck: { type: "boolean" } }, ["music"], (a, p) => V.setMusic(p, a)),
  t("add_broll", "B-roll por cima da fala (sem som; a voz continua): start e length em s do vídeo final (2-4 s), in = s do arquivo.", { path: { type: "string" }, asset_id: { type: "string" }, start: { type: "number" }, length: { type: "number" }, in: { type: "number" }, ...credit }, ["path", "start"], (a, p) => V.addBroll(p, a)),
  t("add_zoom", "Zoom punch-in entre start e end (s do vídeo final). scale 1.15-1.35 (padrão 1.25); x,y = foco (0-1; rosto ≈ 0.5, 0.42).", { start: { type: "number" }, end: { type: "number" }, scale: { type: "number" }, x: { type: "number" }, y: { type: "number" } }, ["start", "end"], (a, p) => V.addZoom(p, a)),
  t("add_text", "Texto na tela (gancho, CTA): style " + V.TEXT_STYLES.join("|") + "; position; start/end; animation pop|fade|slide|zoom|typewriter.", { text: { type: "string" }, style: { type: "string", enum: V.TEXT_STYLES }, start: { type: "number" }, end: { type: "number" }, ...pos, color: { type: "string" }, bg: { type: "string" }, animation: { type: "string" } }, ["text", "start", "end"], (a, p) => V.addText(p, a)),
  t("add_3d", "Elemento 3D: path de um .glb (Poly Haven via media.mjs; gira em 3D com loop spin, turn = graus) OU element = nome da biblioteca 3D do Vox (search_3d). start/end, position, size 0.1-0.8.", { path: { type: "string" }, asset_id: { type: "string" }, element: { type: "string" }, start: { type: "number" }, end: { type: "number" }, ...pos, size: { type: "number" }, turn: { type: "number" }, loop: { type: "string", enum: ["none", "float", "pulse", "spin", "wiggle", "bounce"] } }, ["start", "end"], (a, p) => V.add3d(p, a)),
  t("search_3d", "Procura na biblioteca de elementos 3D do Vox (português ou inglês).", { query: { type: "string" } }, ["query"], (a) => V.search3d(a.query), false),
  t("add_captions", "Legendas virais palavra por palavra do clipe (whisper.cpp + createTikTokStyleCaptions): 1-3 palavras por vez no terço inferior, palavra ativa em destaque. preset hormozi|mrbeast|clean|karaoke|box. Transcreve sozinho (ou usa a análise). Respeita os cortes.", { preset: { type: "string", enum: V.CAPTION_PRESETS }, ...clip, max_words: { type: "number" }, y: { type: "number" }, size: { type: "number" }, language: { type: "string", description: "auto (padrão), en, pt..." }, emoji_words: { type: "object", description: "{\"palavra\": \"🔥\"}: emoji acima da palavra quando ela é falada" } }, ["preset"], async (a, p) => {
    const c = V.findClip(p.vox, a.clip), file = path.join(V.ROOT, c.file || "");
    if (!c.file || !existsSync(file)) throw new Error("O arquivo original do clipe não está nesta máquina.");
    const W = await import("./whisper.mjs");
    const tr = await W.transcribeFile(file, { workDir: path.join(V.projectDir(p.name), "analysis", path.basename(file)), language: a.language || "auto" });
    const res = V.addCaptions(p, { clip: a.clip, preset: a.preset, y: a.y, size: a.size, pages: W.viralPages(tr, { maxWords: Math.max(1, Math.min(3, Number(a.max_words) || 3)) }) });
    if (a.emoji_words) V.setCaptions(p, { emoji_words: a.emoji_words });
    return { ...res, idioma: tr.language };
  }),
  t("set_captions", "Muda o preset das legendas, a altura (y 0.1-0.9; 0.7 = terço inferior), o tamanho (size), corrige uma página (page_id + text) ou põe emojis em palavras (emoji_words).", { preset: { type: "string", enum: V.CAPTION_PRESETS }, y: { type: "number" }, size: { type: "number" }, page_id: { type: "string" }, text: { type: "string" }, emoji_words: { type: "object" } }, [], (a, p) => V.setCaptions(p, a)),
  t("remove", "Tira um item, música, B-roll ou zoom pelo id; id \"captions\" tira todas as legendas.", { id: { type: "string" } }, ["id"], (a, p) => V.removeItem(p, a)),
  t("set_format", "Muda o formato do vídeo.", { format: { type: "string", enum: Object.keys(V.FORMATS) } }, ["format"], (a, p) => V.setFormat(p, a)),
  t("prepare_uploads", "Lista os arquivos do projeto que ainda não estão no Vox e prepara uma cópia aceita pelo upload (música vira .mp4 só com áudio; vídeo fora do padrão ou > 32 MB é recomprimido). Envie cada `enviar` com upload_asset (name = nome_no_upload) e registre com set_asset(path = arquivo, asset_id = opaque_id).", {}, [], (a, p) => V.prepareUploads(p), false),
  t("set_asset", "Registra o opaque_id que o upload_asset devolveu para um arquivo local (path).", { path: { type: "string" }, asset_id: { type: "string" } }, ["path", "asset_id"], (a, p) => V.setAsset(p, a)),
  t("pull", "Traz de volta as mudanças feitas à mão no Vox: file = arquivo salvo pelo db_get (as_file) do documento projects/<pid>.", { file: { type: "string" } }, ["file"], (a, p) => { const txt = readFileSync(path.resolve(V.ROOT, a.file), "utf8").trim(); let raw; try { raw = JSON.parse(txt); } catch { raw = JSON.parse(txt.split(/\r?\n/).find((l) => l.trim())); } const doc = raw.data ?? (Array.isArray(raw) ? raw[0]?.data : raw); return { ...V.pull(p, doc), versao_db: raw.version ?? null }; }),
  t("request_export", "Pede para a pessoa exportar o MP4: o Vox mostra o aviso e destaca o botão Exportar (só depois que ela disser que quer).", {}, [], (a, p) => { p.vox.exportAsk = Date.now(); return { ok: true }; }),
  t("sync", "Gera o documento para mostrar o projeto no preview do Vox. Escreva com db_write: slug, op set, path e data deste resultado (ifVersion = versão da última leitura/escrita desse documento; sem ifVersion só na primeira vez).", {}, [], (a, p) => { const pay = V.syncPayload(p); writeFileSync(path.join(V.projectDir(p.name), "sync.json"), JSON.stringify(pay)); return pay; }),
];

export async function callTool(name, args = {}) {
  const tool = TOOLS.find((x) => x.name === name); if (!tool) throw new Error("Ferramenta desconhecida: " + name + ". Use: " + TOOLS.map((x) => x.name).join(", "));
  if (name === "new_project" || name === "search_3d") return tool.run(args);
  if (!args.project) { const all = V.listProjects(); if (all.length === 1) args.project = all[0].name; else throw new Error("Informe project. Projetos: " + all.map((x) => x.name).join(", ")); }
  const proj = V.load(args.project);
  const res = await tool.run(args, proj);
  if (tool.edits || name === "sync") V.save(proj);
  return res;
}
