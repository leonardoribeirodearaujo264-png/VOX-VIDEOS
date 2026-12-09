// Vox project core for the agents. A project lives in projects/<name>/project.json:
//   { name, pid, artifact, vox: <the document the Vox Studio shows>, credits: [...], uploads: {...} }
// Every change goes through the functions below (never by editing the file by hand), and `syncPayload`
// gives the exact document to write to the Vox database so the preview updates live.
import { readFileSync, writeFileSync, mkdirSync, existsSync, readdirSync, statSync } from "node:fs";
import { spawnSync } from "node:child_process";
import path from "node:path";
import { fileURLToPath } from "node:url";

export const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../../..");
export const PROJECTS = path.join(ROOT, "projects");
export const VOX_ARTIFACT = process.env.VOX_ARTIFACT || "07ff3f4e-24bc-4901-b402-0d5d2dcebaf1";
export const FORMATS = { "9:16": [1080, 1920], "1:1": [1080, 1080], "4:5": [1080, 1350], "16:9": [1920, 1080] };
export const TRANSITIONS = ["none", "fade", "slide", "zoom", "wipe"];
export const CAPTION_PRESETS = ["hormozi", "mrbeast", "clean", "karaoke", "box"];
export const TEXT_STYLES = ["titulo", "legenda", "destaque", "caixa", "noticia", "elegante", "simples"];
export const POSITIONS = { topo: [0.5, 0.18], "centro": [0.5, 0.45], "terco-inferior": [0.5, 0.7], base: [0.5, 0.76], "canto-superior-esquerdo": [0.24, 0.16], "canto-superior-direito": [0.76, 0.16], "canto-inferior-esquerdo": [0.24, 0.72], "canto-inferior-direito": [0.72, 0.72] };
const IMAGE_SECONDS = 4;

const clamp = (v, a, b) => Math.min(b, Math.max(a, v));
const num = (v, d) => (v === undefined || v === null || v === "" || !Number.isFinite(Number(v)) ? d : Number(v));
const uid = () => Math.random().toString(36).slice(2, 9);
const r3 = (x) => Math.round(x * 1000) / 1000;
export const slug = (s) => String(s || "").normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "").slice(0, 60) || "projeto";

/* ---------- files ---------- */
export function projectDir(name) { return path.join(PROJECTS, slug(name)); }
export function load(name) {
  const f = path.join(projectDir(name), "project.json");
  if (!existsSync(f)) throw new Error(`Projeto "${name}" não existe. Crie com new_project.`);
  return JSON.parse(readFileSync(f, "utf8"));
}
export function save(proj) {
  const d = projectDir(proj.name); mkdirSync(path.join(d, "assets"), { recursive: true });
  writeFileSync(path.join(d, "project.json"), JSON.stringify(proj, null, 2));
  return proj;
}
export function listProjects() {
  if (!existsSync(PROJECTS)) return [];
  return readdirSync(PROJECTS).filter((n) => existsSync(path.join(PROJECTS, n, "project.json"))).map((n) => { const p = JSON.parse(readFileSync(path.join(PROJECTS, n, "project.json"), "utf8")); return { name: p.name, pid: p.pid, clips: p.vox.clips.length, rev: p.vox.rev }; });
}
export function newProject(name, format = "9:16") {
  if (!FORMATS[format]) throw new Error("Formato: " + Object.keys(FORMATS).join(", "));
  const d = projectDir(name);
  if (existsSync(path.join(d, "project.json"))) throw new Error(`O projeto "${name}" já existe.`);
  const pid = "p" + Date.now().toString(36) + uid();
  return save({ name: slug(name), title: String(name), pid, artifact: VOX_ARTIFACT, credits: [], uploads: {}, vox: { v: 2, name: String(name).slice(0, 80), format, clips: [], music: [], items: [], captions: null, zooms: [], broll: [], bg: "#0b1020", style: "", rev: 0, by: "claude" } });
}

/* ---------- media probing ---------- */
export function probe(file) {
  const r = spawnSync("ffprobe", ["-v", "error", "-print_format", "json", "-show_format", "-show_streams", file], { encoding: "utf8" });
  if (r.status !== 0) throw new Error("ffprobe não abriu " + file + ": " + (r.stderr || "").slice(0, 200));
  const j = JSON.parse(r.stdout), v = j.streams.find((s) => s.codec_type === "video" && s.disposition?.attached_pic !== 1), a = j.streams.find((s) => s.codec_type === "audio");
  const isImage = !!v && (/^(png|mjpeg|webp|gif|bmp|tiff)$/.test(v.codec_name) && !(Number(j.format.duration) > 0.5));
  let w = v ? Number(v.width) : 0, h = v ? Number(v.height) : 0;
  const rot = Number(v?.tags?.rotate || v?.side_data_list?.find((x) => x.rotation !== undefined)?.rotation || 0);
  if (Math.abs(rot) === 90 || Math.abs(rot) === 270) [w, h] = [h, w];
  return { kind: isImage ? "image" : v ? "video" : a ? "audio" : "other", dur: Number(j.format.duration) || 0, w, h, hasAudio: !!a, size: Number(j.format.size) || statSync(file).size };
}

/* ---------- timeline math (same as the Vox Studio) ---------- */
export function clipSegs(c) {
  const out = []; let at = c.in;
  for (const x of [...(c.cuts || [])].sort((a, b) => a.s - b.s)) { if (x.s > at) out.push([at, Math.min(x.s, c.out)]); at = Math.max(at, x.e); if (at >= c.out) break; }
  if (at < c.out) out.push([at, c.out]);
  return out.filter(([s, e]) => e - s > 0.01);
}
const spd = (c) => c.speed || 1;
export const clipLen = (c) => clipSegs(c).reduce((a, [s, e]) => a + e - s, 0) / spd(c);
export function layout(P) {
  const segs = [], starts = new Map(); let o = 0;
  for (const c of P.clips) { starts.set(c.id, o); for (const [s, e] of clipSegs(c)) { segs.push({ c, s, e, o0: o }); o += (e - s) / spd(c); } }
  return { segs, starts, len: o };
}
export const outDuration = (P) => (P.clips.length ? layout(P).len : Math.max(10, ...P.items.map((i) => i.end), ...P.music.map((m) => m.start + m.len)));
// Second `src` of clip c's file → second of the final video; null when that moment was cut.
export function srcToOut(P, c, src) {
  const L = layout(P); let o = L.starts.get(c.id) ?? 0;
  for (const [s, e] of clipSegs(c)) { if (src < s - 1e-6) return null; if (src <= e + 1e-6) return o + (src - s) / spd(c); o += (e - s) / spd(c); }
  return null;
}
export function findClip(P, ref) {
  if (ref === undefined || ref === null || ref === "") ref = 1;
  const n = Number(ref);
  if (Number.isInteger(n) && n >= 1 && P.clips[n - 1] && !P.clips.some((c) => c.id === String(ref))) return P.clips[n - 1];
  const c = P.clips.find((x) => x.id === String(ref));
  if (!c) throw new Error(`Não existe o clipe ${ref}. Use o número (1, 2...) ou o id.`);
  return c;
}

/* ---------- uploads (local file → Vox asset) ---------- */
// The agent uploads the file to the Vox (upload_asset) and passes the returned opaque_id as asset_id.
function remember(proj, file, assetId) {
  const rel = path.relative(ROOT, path.resolve(file));
  if (assetId) proj.uploads[rel] = String(assetId);
  return proj.uploads[rel] || null;
}
export function pendingUploads(proj) {
  const need = [];
  const used = [...proj.vox.clips, ...proj.vox.music, ...proj.vox.broll].filter((x) => !x.assetId && x.file).map((x) => x.file);
  for (const it of proj.vox.items) if (it.kind === "model" && !it.value && it.file) used.push(it.file);
  for (const f of new Set(used)) need.push(f);
  return need;
}
function credit(proj, file, info) {
  if (!info || (!info.source && !info.license && !info.author)) return "";
  const rel = path.relative(ROOT, path.resolve(file));
  const c = { file: rel, source: String(info.source || ""), url: String(info.url || ""), author: String(info.author || ""), license: String(info.license || ""), license_url: String(info.license_url || "") };
  proj.credits = proj.credits.filter((x) => x.file !== rel); proj.credits.push(c);
  return [c.author && "por " + c.author, c.source, c.license].filter(Boolean).join(" · ");
}
const fromSidecar = (file) => { const j = file + ".json"; return existsSync(j) ? JSON.parse(readFileSync(j, "utf8")) : null; };

/* ---------- edits ---------- */
export function addClip(proj, a) {
  const P = proj.vox, file = path.resolve(ROOT, a.path); if (!existsSync(file)) throw new Error("Arquivo não encontrado: " + a.path);
  const m = probe(file); if (m.kind !== "video" && m.kind !== "image") throw new Error("add_clip aceita vídeo ou foto.");
  const assetId = remember(proj, file, a.asset_id);
  const c = { id: uid(), kind: m.kind, name: path.basename(file), assetId, file: path.relative(ROOT, file), dur: m.kind === "image" ? 3600 : r3(m.dur), in: 0, out: m.kind === "image" ? num(a.duration, IMAGE_SECONDS) : r3(m.dur), cuts: [], trans: { type: "none", d: 0.4 }, fit: "cover", volume: 1, kb: m.kind === "image", w: m.w, h: m.h };
  const pos = a.position ? clamp(Math.round(num(a.position, P.clips.length + 1)), 1, P.clips.length + 1) - 1 : P.clips.length;
  if (!P.clips.length && m.w && !a.keep_format) { const r = m.w / m.h; P.format = a.format && FORMATS[a.format] ? a.format : r > 1.3 ? "16:9" : r > 0.9 ? "1:1" : "9:16"; }
  P.clips.splice(pos, 0, c); credit(proj, file, a.credit || fromSidecar(file));
  return { clip: pos + 1, id: c.id, tipo: c.kind, duracao_s: r3(clipLen(c)), precisa_upload: !assetId };
}
export function trimClip(proj, a) {
  const c = findClip(proj.vox, a.clip);
  if (a.in !== undefined) c.in = clamp(num(a.in, c.in), 0, Math.max(0, c.dur - 0.1));
  if (a.out !== undefined) c.out = clamp(num(a.out, c.out), c.in + 0.1, c.dur);
  if (c.kind === "image" && a.duration !== undefined) c.out = c.in + clamp(num(a.duration, IMAGE_SECONDS), 0.3, 600);
  c.cuts = c.cuts.filter((x) => x.e > c.in && x.s < c.out);
  if (a.volume !== undefined) c.volume = clamp(num(a.volume, 1), 0, 2);
  if (a.fit) c.fit = a.fit === "contain" ? "contain" : "cover";
  return { clip: c.id, in: c.in, out: c.out, duracao_s: r3(clipLen(c)) };
}
// Removes stretches given in seconds of the clip's own file (what analysis and auto-editor report).
export function cutSource(proj, a) {
  const P = proj.vox, c = findClip(P, a.clip), before = outDuration(P);
  const ranges = (a.ranges || []).map((r) => (Array.isArray(r) ? { s: r[0], e: r[1] } : r)).map((r) => ({ s: clamp(num(r.s ?? r.start, 0), c.in, c.out), e: clamp(num(r.e ?? r.end, 0), c.in, c.out) })).filter((r) => r.e - r.s >= 0.05);
  // Shift overlays that sit after each cut, using output times computed before the cut.
  const outRanges = ranges.map((r) => [srcToOutClamp(P, c, r.s), srcToOutClamp(P, c, r.e)]).filter(([x, y]) => y - x > 0.01).sort((x, y) => y[0] - x[0]);
  for (const r of ranges) c.cuts.push({ id: uid(), s: r3(r.s), e: r3(r.e) });
  for (const [lo, hi] of outRanges) shiftAfterCut(P, lo, hi);
  return { cortes: ranges.length, duracao_antes_s: r3(before), duracao_depois_s: r3(outDuration(P)) };
}
function srcToOutClamp(P, c, src) {
  const L = layout(P); let o = L.starts.get(c.id) ?? 0;
  for (const [s, e] of clipSegs(c)) { if (src <= s) return o; if (src <= e) return o + (src - s) / spd(c); o += (e - s) / spd(c); }
  return o;
}
// Removes a stretch of the final video (seconds of the output), across clips.
export function cutOutput(proj, a) {
  const P = proj.vox, lo = Math.min(num(a.start, 0), num(a.end, 0)), hi = Math.max(num(a.start, 0), num(a.end, 0));
  if (hi - lo < 0.05) throw new Error("Trecho curto demais.");
  const L = layout(P); let any = false;
  for (const g of L.segs) { const k = spd(g.c), g1 = g.o0 + (g.e - g.s) / k, s = Math.max(lo, g.o0), e = Math.min(hi, g1); if (e - s > 0.02) { g.c.cuts.push({ id: uid(), s: r3(g.s + (s - g.o0) * k), e: r3(g.s + (e - g.o0) * k) }); any = true; } }
  if (!any) throw new Error("Esse trecho está fora do vídeo.");
  shiftAfterCut(P, lo, hi);
  return { nova_duracao_s: r3(outDuration(P)) };
}
function shiftAfterCut(P, lo, hi) {
  const len = hi - lo, inCut = (s, e) => s >= lo && e <= hi, mv = (t) => (t >= hi ? t - len : t > lo ? lo : t);
  for (const it of P.items) { if (it.start >= hi) { it.start -= len; it.end -= len; } else if (it.end > lo) it.end = Math.max(it.start + 0.2, it.end - Math.min(len, it.end - lo)); }
  for (const m of P.music) if (m.start >= hi) m.start -= len;
  if (P.captions) P.captions.pages = P.captions.pages.filter((p) => !inCut(p.start, p.end)).map((p) => ({ ...p, start: mv(p.start), end: Math.max(mv(p.start) + 0.05, mv(p.end)), words: p.words.filter((w) => !inCut(w.s, w.e)).map((w) => ({ ...w, s: mv(w.s), e: Math.max(mv(w.s) + 0.02, mv(w.e)) })) })).filter((p) => p.words.length);
  P.zooms = P.zooms.filter((z) => !inCut(z.start, z.end)).map((z) => ({ ...z, start: mv(z.start), end: Math.max(mv(z.start) + 0.1, mv(z.end)) }));
  P.broll = P.broll.filter((b) => !inCut(b.start, b.start + b.len)).map((b) => ({ ...b, start: mv(b.start) }));
}
export function setTransition(proj, a) {
  const c = findClip(proj.vox, a.clip), i = proj.vox.clips.indexOf(c);
  const type = String(a.type || a.transition || "none"); if (!TRANSITIONS.includes(type)) throw new Error("Transições: " + TRANSITIONS.join(", "));
  if (i === 0 && type !== "none") throw new Error("O primeiro clipe não tem transição de entrada.");
  c.trans = { type, d: clamp(num(a.duration, 0.35), 0.1, 2) };
  return { clip: i + 1, transicao: type, duracao_s: c.trans.d };
}
export function moveClip(proj, a) { const P = proj.vox, c = findClip(P, a.clip), to = clamp(Math.round(num(a.to, 1)), 1, P.clips.length) - 1; P.clips.splice(P.clips.indexOf(c), 1); P.clips.splice(to, 0, c); if (to === 0) c.trans = { type: "none", d: c.trans.d }; return { clip: c.id, posicao: to + 1 }; }
export function removeClip(proj, a) { const P = proj.vox, c = findClip(P, a.clip); P.clips.splice(P.clips.indexOf(c), 1); if (P.clips[0]) P.clips[0].trans = { type: "none", d: P.clips[0].trans.d }; return { removido: c.name }; }
// Music volume in dB relative to the voice: -18 dB is about 13% of the voice level.
export function addMusic(proj, a) {
  const P = proj.vox, file = path.resolve(ROOT, a.path); if (!existsSync(file)) throw new Error("Arquivo não encontrado: " + a.path);
  const m = probe(file); if (m.kind !== "audio" && !(m.kind === "video" && m.hasAudio)) throw new Error("add_music aceita um arquivo de áudio.");
  const info = a.credit || fromSidecar(file);
  if (!info || !info.license) throw new Error("Música sem licença registrada. Baixe com media.mjs (que grava a licença) ou passe credit {source, author, license, url}.");
  const assetId = remember(proj, file, a.asset_id), db = clamp(num(a.volume_db, -18), -40, 0);
  const total = outDuration(P), start = clamp(num(a.start, 0), 0, 36000), inS = clamp(num(a.in, 0), 0, Math.max(0, m.dur - 0.2));
  const mu = { id: uid(), name: String(a.name || path.basename(file).replace(/\.[^.]+$/, "")).slice(0, 120), assetId, file: path.relative(ROOT, file), srcDur: r3(m.dur), start, in: inS, len: r3(clamp(num(a.length, Math.min(m.dur - inS, Math.max(1, total - start))), 0.2, m.dur - inS)), volume: r3(Math.pow(10, db / 20)), volume_db: db, fadeIn: clamp(num(a.fade_in, 0.8), 0, 10), fadeOut: clamp(num(a.fade_out, 1.5), 0, 10), duck: a.duck === true, credit: credit(proj, file, info) };
  P.music.push(mu);
  return { musica: P.music.length, id: mu.id, volume_db: db, duracao_s: mu.len, precisa_upload: !assetId };
}
export function setMusic(proj, a) {
  const P = proj.vox, m = P.music.find((x) => x.id === String(a.music)) || P.music[num(a.music, 1) - 1]; if (!m) throw new Error("Não existe essa música.");
  if (a.volume_db !== undefined) { m.volume_db = clamp(num(a.volume_db, -18), -40, 0); m.volume = r3(Math.pow(10, m.volume_db / 20)); }
  for (const [k, f] of [["start", "start"], ["fade_in", "fadeIn"], ["fade_out", "fadeOut"], ["in", "in"]]) if (a[k] !== undefined) m[f] = Math.max(0, num(a[k], m[f]));
  if (a.length !== undefined) m.len = clamp(num(a.length, m.len), 0.2, m.srcDur - m.in);
  if (a.duck !== undefined) m.duck = !!a.duck;
  return { musica: m.id, volume_db: m.volume_db, inicio_s: m.start, duracao_s: m.len };
}
export function addBroll(proj, a) {
  const P = proj.vox, file = path.resolve(ROOT, a.path); if (!existsSync(file)) throw new Error("Arquivo não encontrado: " + a.path);
  const m = probe(file); if (m.kind !== "video" && m.kind !== "image") throw new Error("add_broll aceita vídeo ou foto.");
  const info = a.credit || fromSidecar(file);
  if (!info || !info.license) throw new Error("B-roll sem licença registrada. Baixe com media.mjs ou passe credit {source, author, license, url}.");
  const assetId = remember(proj, file, a.asset_id), srcDur = m.kind === "image" ? 3600 : r3(m.dur), inS = clamp(num(a.in, 0), 0, Math.max(0, srcDur - 0.2));
  const b = { id: uid(), kind: m.kind, name: path.basename(file), assetId, file: path.relative(ROOT, file), srcDur, in: inS, start: clamp(num(a.start, 0), 0, 36000), len: r3(clamp(num(a.length, 2.5), 0.3, Math.min(srcDur - inS, 8))), fit: "cover", credit: credit(proj, file, info) };
  P.broll.push(b); P.broll.sort((x, y) => x.start - y.start);
  return { broll: b.id, inicio_s: b.start, duracao_s: b.len, precisa_upload: !assetId };
}
export function addZoom(proj, a) {
  const s = Math.max(0, num(a.start, 0)), z = { id: uid(), start: s, end: Math.max(s + 0.2, num(a.end, s + 1.5)), scale: clamp(num(a.scale, 1.25), 1.02, 2.5), x: clamp(num(a.x, 0.5), 0, 1), y: clamp(num(a.y, 0.42), 0, 1) };
  proj.vox.zooms.push(z); proj.vox.zooms.sort((x, y) => x.start - y.start);
  return { zoom: z.id, inicio_s: z.start, fim_s: z.end, escala: z.scale };
}
export function addText(proj, a) {
  const st = TEXT_STYLES.includes(a.style) ? a.style : "titulo", s = Math.max(0, num(a.start, 0)), [x, y] = POSITIONS[a.position] || [num(a.x, 0.5), num(a.y, 0.18)];
  const base = { titulo: ["Montserrat", 96, 900, "#ffffff", "#0f172a", null, true], legenda: ["Inter", 58, 800, "#ffffff", "#000000", null, false], destaque: ["Anton", 110, 400, "#facc15", "#000000", null, true], caixa: ["Poppins", 60, 800, "#ffffff", null, "#2563eb", false], noticia: ["Bebas Neue", 84, 400, "#ffffff", null, "#dc2626", true], elegante: ["Playfair Display", 76, 800, "#ffffff", null, null, false], simples: ["Inter", 52, 600, "#0f172a", null, "#ffffff", false] }[st];
  const it = { id: uid(), type: "text", text: String(a.text || "").slice(0, 300), style: st, font: base[0], size: num(a.size, base[1]), weight: base[2], color: a.color || base[3], stroke: a.stroke === undefined ? base[4] : a.stroke, bg: a.bg === undefined ? base[5] : a.bg, upper: base[6], x, y, w: 0.86, rot: 0, opacity: 1, start: s, end: Math.max(s + 0.3, num(a.end, s + 3)), anim: a.animation || "pop" };
  if (!it.text) throw new Error("Texto vazio");
  proj.vox.items.push(it);
  return { texto: it.id, inicio_s: it.start, fim_s: it.end };
}
// 3D: a .glb model file (uploaded, rendered with three.js) or a ready element from the Vox 3D library by name.
export function add3d(proj, a) {
  const s = Math.max(0, num(a.start, 0)), [x, y] = POSITIONS[a.position] || [num(a.x, 0.5), num(a.y, 0.45)];
  const it = { id: uid(), type: "element", x, y, w: clamp(num(a.size, 0.4), 0.04, 1.2), rot: 0, opacity: 1, start: s, end: Math.max(s + 0.3, num(a.end, s + 3)), anim: a.animation || "pop", color: "#ffffff" };
  if (a.path) {
    const file = path.resolve(ROOT, a.path); if (!/\.glb$/i.test(file) || !existsSync(file)) throw new Error("add_3d com path precisa de um arquivo .glb existente (use media.mjs model para baixar e converter).");
    const assetId = remember(proj, file, a.asset_id);
    Object.assign(it, { kind: "model", value: assetId ? "/_blob/" + assetId : "", file: path.relative(ROOT, file), name: path.basename(file), yaw: num(a.turn, 0), loop: a.loop || "spin" });
    credit(proj, file, a.credit || fromSidecar(file));
  } else {
    const lib = library(), q = fold(a.element || a.name || ""), hit = lib.find((e) => fold(e.n) === q || fold(e.e) === q) || lib.find((e) => e.hay.includes(q));
    if (!hit) throw new Error(`Nenhum elemento 3D para "${a.element}". Procure com search_3d.`);
    Object.assign(it, { kind: "3d", value: hit.i, loop: a.loop || "float" });
  }
  proj.vox.items.push(it);
  return { elemento: it.id, tipo: it.kind, precisa_upload: it.kind === "model" && !it.value };
}
const fold = (s) => String(s).toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "").trim();
let LIB = null;
export function library() {
  if (LIB) return LIB;
  const d = JSON.parse(readFileSync(path.join(ROOT, "apps/claude-studio/elements/index.json"), "utf8"));
  LIB = d.items.map((it, i) => ({ ...it, i, hay: fold(it.n + " " + it.k + " " + it.e) }));
  return LIB;
}
export function search3d(q, limit = 12) { const ws = fold(q).split(/\s+/).filter(Boolean); return library().filter((e) => ws.every((w) => e.hay.includes(w))).slice(0, limit).map((e) => ({ nome: e.n, english: e.e, grupo: e.g })); }
// Captions from word timings in SOURCE seconds of a clip (whisper.cpp), mapped to the final video; words inside cuts are dropped.
export function addCaptions(proj, a) {
  const P = proj.vox, c = findClip(P, a.clip), preset = CAPTION_PRESETS.includes(a.preset) ? a.preset : "hormozi";
  const pages = [];
  for (const pg of a.pages || []) {
    const words = [];
    for (const w of pg.words || []) {
      const s = srcToOut(P, c, num(w.s, 0)), e = srcToOut(P, c, num(w.e, 0) - 0.01);
      if (s === null || e === null) continue;
      const o = { t: String(w.t).trim(), s: r3(s), e: r3(Math.max(s + 0.05, e + 0.01)) }; if (w.emoji) o.emoji = w.emoji;
      if (o.t) words.push(o);
    }
    if (words.length) pages.push({ id: uid(), start: words[0].s, end: r3(words[words.length - 1].e), words });
  }
  for (let i = 0; i < pages.length - 1; i++) pages[i].end = r3(Math.min(Math.max(pages[i].end, pages[i].words.at(-1).e), pages[i + 1].start)); // no overlap
  P.captions = { preset, y: clamp(num(a.y, 0.7), 0.1, 0.9), size: clamp(num(a.size, 1), 0.5, 1.8), pages };
  return { preset, paginas: pages.length, palavras: pages.reduce((n, p) => n + p.words.length, 0) };
}
export function setCaptions(proj, a) {
  const C = proj.vox.captions; if (!C) throw new Error("Ainda não há legendas.");
  if (a.preset !== undefined) { if (!CAPTION_PRESETS.includes(a.preset)) throw new Error("Presets: " + CAPTION_PRESETS.join(", ")); C.preset = a.preset; }
  if (a.y !== undefined) C.y = clamp(num(a.y, 0.7), 0.1, 0.9);
  if (a.size !== undefined) C.size = clamp(num(a.size, 1), 0.5, 1.8);
  if (a.page_id && a.text !== undefined) {
    const pg = C.pages.find((p) => p.id === a.page_id); if (!pg) throw new Error("Essa legenda não existe.");
    const ts = String(a.text).split(/\s+/).filter(Boolean);
    if (!ts.length) C.pages = C.pages.filter((p) => p !== pg);
    else if (ts.length === pg.words.length) pg.words.forEach((w, i) => (w.t = ts[i]));
    else { const per = (pg.end - pg.start) / ts.length; pg.words = ts.map((t, i) => ({ t, s: r3(pg.start + i * per), e: r3(pg.start + (i + 1) * per - 0.02) })); }
  }
  if (a.emoji_words) for (const [word, emoji] of Object.entries(a.emoji_words)) for (const pg of C.pages) for (const w of pg.words) if (fold(w.t).replace(/[^\p{L}\p{N}]/gu, "") === fold(word)) w.emoji = emoji;
  return { preset: C.preset, y: C.y, size: C.size, paginas: C.pages.length };
}
export function removeItem(proj, a) {
  const P = proj.vox, id = String(a.id);
  for (const k of ["items", "music", "broll", "zooms"]) { const i = P[k].findIndex((x) => x.id === id); if (i >= 0) { P[k].splice(i, 1); return { removido: id, de: k }; } }
  if (a.id === "captions") { P.captions = null; return { removido: "legendas" }; }
  throw new Error("Não achei nada com o id " + id);
}
export function setFormat(proj, a) { if (!FORMATS[a.format]) throw new Error("Formato: " + Object.keys(FORMATS).join(", ")); proj.vox.format = a.format; return { formato: a.format }; }
export function setAsset(proj, a) {
  const rel = path.relative(ROOT, path.resolve(ROOT, a.path)), id = String(a.asset_id || "").trim(); if (!/^[A-Za-z0-9_-]{8,}$/.test(id)) throw new Error("asset_id inválido: use o opaque_id do upload_asset.");
  proj.uploads[rel] = id; let n = 0;
  for (const x of [...proj.vox.clips, ...proj.vox.music, ...proj.vox.broll]) if (x.file === rel) { x.assetId = id; n++; }
  for (const it of proj.vox.items) if (it.kind === "model" && it.file === rel) { it.value = "/_blob/" + id; n++; }
  return { arquivo: rel, asset_id: id, usado_em: n };
}

export function brief(proj) {
  const P = proj.vox, L = layout(P);
  return {
    projeto: proj.name, pid: proj.pid, formato: P.format, duracao_s: r3(outDuration(P)), rev: P.rev,
    clipes: P.clips.map((c, i) => ({ n: i + 1, id: c.id, tipo: c.kind, nome: c.name, inicio_s: r3(L.starts.get(c.id)), duracao_s: r3(clipLen(c)), in: c.in, out: c.out, cortes: c.cuts.length, transicao: c.trans.type })),
    musicas: P.music.map((m) => ({ id: m.id, nome: m.name, volume_db: m.volume_db, inicio_s: m.start, duracao_s: m.len, credito: m.credit })),
    broll: P.broll.map((b) => ({ id: b.id, nome: b.name, inicio_s: b.start, duracao_s: b.len })),
    zooms: P.zooms.map((z) => ({ id: z.id, inicio_s: z.start, fim_s: z.end, escala: z.scale })),
    legendas: P.captions ? { preset: P.captions.preset, paginas: P.captions.pages.length, primeiras: P.captions.pages.slice(0, 6).map((p) => ({ id: p.id, inicio_s: p.start, texto: p.words.map((w) => w.t).join(" ") })) } : null,
    itens: P.items.map((i) => ({ id: i.id, tipo: i.type === "text" ? "texto" : i.kind, texto: i.text, inicio_s: i.start, fim_s: i.end })),
    falta_enviar: pendingUploads(proj), creditos: proj.credits,
  };
}
// The document to write to the Vox database (db_write set, path projects/<pid>). Bumps the revision so open previews update.
export function syncPayload(proj) {
  const P = proj.vox; P.rev = (P.rev || 0) + 1; P.by = "claude"; P.updated = Date.now();
  const total = outDuration(P); if (P.clips.length) for (const m of P.music) m.len = r3(Math.max(0.2, Math.min(m.len, total - m.start)));
  const clean = (o) => { const { file, volume_db, ...rest } = o; return rest; };
  const doc = { ...P, clips: P.clips.map(clean), music: P.music.map(clean), broll: P.broll.map(clean), items: P.items.map(clean) };
  return { slug: proj.artifact, path: "projects/" + proj.pid, rev: P.rev, falta_enviar: pendingUploads(proj), data: doc };
}
// Brings back what the person changed by hand in the Vox (the database document), keeping local file paths.
export function pull(proj, doc) {
  if (!doc || typeof doc !== "object" || !Array.isArray(doc.clips)) throw new Error("Documento do Vox inválido.");
  const old = proj.vox, files = new Map();
  for (const k of ["clips", "music", "broll", "items"]) for (const x of old[k] || []) if (x.file) files.set(x.id, { file: x.file, volume_db: x.volume_db });
  const keep = (x) => { const f = files.get(x.id); return f ? { ...x, ...f } : x; };
  proj.vox = { ...doc, v: 2, name: doc.name ?? old.name, format: doc.format ?? old.format, clips: doc.clips.map(keep), music: (doc.music || []).map(keep), items: (doc.items || []).map(keep), captions: doc.captions ?? null, zooms: doc.zooms || [], broll: (doc.broll || []).map(keep), bg: doc.bg ?? old.bg, style: doc.style ?? "", rev: Math.max(Number(doc.rev) || 0, old.rev || 0), by: doc.by || "voce" };
  for (const m of proj.vox.music) if (m.volume_db === undefined && m.volume > 0) m.volume_db = r3(20 * Math.log10(m.volume));
  return { rev: proj.vox.rev, clipes: proj.vox.clips.length, itens: proj.vox.items.length };
}
// The Vox only stores some file types (mp4, webm, jpg, png, webp, gif, glb...) up to 32 MB.
// prepareUploads makes an upload-ready copy of each pending file: audio → AAC in .mp4, other video → H.264 .mp4 under 32 MB.
const UPLOADABLE = /\.(mp4|webm|jpe?g|png|webp|gif|glb)$/i, MAX = 31.5 * 1024 * 1024;
export function prepareUploads(proj) {
  const out = [], dir = path.join(projectDir(proj.name), "upload"); mkdirSync(dir, { recursive: true });
  for (const rel of pendingUploads(proj)) {
    const src = path.join(ROOT, rel), m = /\.glb$/i.test(rel) ? { kind: "model", size: statSync(src).size } : probe(src); let up = src;
    if (m.kind === "audio") { up = path.join(dir, path.basename(rel).replace(/\.[^.]+$/, "") + ".audio.mp4"); ff(["-i", src, "-vn", "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", up]); }
    else if (!UPLOADABLE.test(src) || m.size > MAX) {
      if (m.kind === "image") { up = path.join(dir, path.basename(rel).replace(/\.[^.]+$/, "") + ".jpg"); ff(["-i", src, "-vf", "scale='min(2160,iw)':-2", "-q:v", "3", up]); }
      else if (m.kind === "video") {
        up = path.join(dir, path.basename(rel).replace(/\.[^.]+$/, "") + ".vox.mp4");
        const kbps = Math.max(600, Math.floor((MAX * 8) / 1000 / Math.max(1, m.dur) * 0.9) - 160);
        ff(["-i", src, "-c:v", "libx264", "-preset", "veryfast", "-b:v", kbps + "k", "-maxrate", kbps + "k", "-bufsize", kbps * 2 + "k", "-vf", "scale='if(gt(iw,ih),min(1920,iw),-2)':'if(gt(iw,ih),-2,min(1920,ih))'", "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", up]);
      }
    }
    const size = statSync(up).size;
    out.push({ arquivo: rel, enviar: path.relative(ROOT, up), nome_no_upload: path.basename(up).replace(/\.audio\.mp4$/, ".mp4").replace(/\.vox\.mp4$/, ".mp4"), mb: +(size / 1048576).toFixed(2), cabe: size <= 32 * 1024 * 1024 });
  }
  return out;
}
function ff(args) { const r = spawnSync("ffmpeg", ["-y", "-loglevel", "error", ...args], { encoding: "utf8" }); if (r.status !== 0) throw new Error("ffmpeg: " + (r.stderr || "").slice(0, 300)); }
