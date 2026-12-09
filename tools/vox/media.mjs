#!/usr/bin/env node
// Vox media: finds and downloads ONLY free-licensed media, and records source, author and license.
//   node tools/vox/media.mjs search <music|video|photo|model|hdri> "<query>" --project <name> [--orientation portrait] [--min 20] [--max 180]
//   node tools/vox/media.mjs get <music|video|photo|model|hdri> <n> --project <name>
//   node tools/vox/media.mjs link <url> --project <name> [--own "why this is the client's own video"]
// Sources: music → Openverse (CC0 / CC-BY / CC-BY-SA, commercial use) and Jamendo (if JAMENDO_CLIENT_ID);
//          video and photo → Pexels (PEXELS_API_KEY) and Pixabay (PIXABAY_API_KEY);
//          model and hdri → Poly Haven (CC0). Keys come from .env at the repo root.
// Each download lands in projects/<name>/assets/ with a <file>.json next to it holding the credit.
import { existsSync, mkdirSync, readFileSync, writeFileSync, statSync, createWriteStream, readdirSync, rmSync } from "node:fs";
import { pipeline } from "node:stream/promises";
import { Readable } from "node:stream";
import { spawnSync } from "node:child_process";
import path from "node:path";
import { ROOT, projectDir, slug } from "./lib/project.mjs";
import { bin, run } from "./lib/bin.mjs";

// .env at the repo root (KEY=value lines)
const envFile = path.join(ROOT, ".env");
if (existsSync(envFile)) for (const l of readFileSync(envFile, "utf8").split(/\r?\n/)) { const m = l.match(/^\s*([A-Z0-9_]+)\s*=\s*"?([^"#]*)"?\s*$/); if (m && !process.env[m[1]]) process.env[m[1]] = m[2].trim(); }

const argv = process.argv.slice(2), opt = (k, d) => { const i = argv.indexOf("--" + k); return i >= 0 ? argv[i + 1] : d; };
const [cmd, kind, q] = argv;
const project = opt("project");
if (!cmd || !project) usage();
function usage() { console.error(readFileSync(new URL(import.meta.url), "utf8").split("\n").slice(1, 9).join("\n").replace(/^\/\/ ?/gm, "")); process.exit(2); }
const assets = path.join(projectDir(project), "assets"); mkdirSync(assets, { recursive: true });
const UA = { "User-Agent": "Vox-video-editor/0.1 (open source)" };
const say = (o) => console.log(JSON.stringify(o, null, 1));

// Commercial music and other creators' videos are never downloaded: they get the client's video blocked for copyright.
const BLOCKED = /(^|\.)(youtube\.com|youtu\.be|tiktok\.com|instagram\.com|cdninstagram\.com|facebook\.com|fb\.watch|spotify\.com|soundcloud\.com|deezer\.com|music\.apple\.com|tidal\.com|twitch\.tv|x\.com|twitter\.com|kwai\.com|vimeo\.com)$/i;
const NONCOMMERCIAL = /(^|[-_ /])(nc|nd)([-_ /]|$)|noncommercial|no-?deriv/i;

async function getJson(url, headers = {}) {
  const r = await fetch(url, { headers: { ...UA, ...headers } });
  if (!r.ok) throw new Error(`${new URL(url).host} respondeu ${r.status}${r.status === 401 || r.status === 403 ? " (chave da API inválida ou ausente no .env)" : ""}`);
  return r.json();
}
async function download(url, dest, headers = {}) {
  const r = await fetch(url, { headers: { ...UA, ...headers }, redirect: "follow" });
  if (!r.ok || !r.body) throw new Error(`download falhou (${r.status}) ${url}`);
  await pipeline(Readable.fromWeb(r.body), createWriteStream(dest));
  return dest;
}
const resultsFile = (k) => path.join(assets, `.search-${k}.json`);
const pick = (k, n) => {
  if (!existsSync(resultsFile(k))) throw new Error(`Faça antes: media.mjs search ${k} "<busca>" --project ${project}`);
  const list = JSON.parse(readFileSync(resultsFile(k), "utf8")), r = list[Number(n) - 1];
  if (!r) throw new Error(`Não existe o resultado ${n} (1 a ${list.length}).`);
  return r;
};
const fname = (title, id, ext) => `${slug(title).slice(0, 40)}-${String(id).replace(/[^\w-]/g, "").slice(0, 16)}.${ext}`;
function saveCredit(file, c) { writeFileSync(file + ".json", JSON.stringify({ ...c, downloaded: new Date().toISOString() }, null, 1)); return c; }

const audioExt = (e) => { e = String(e || "").toLowerCase().replace(/^\./, ""); return /^mp3\d*$/.test(e) ? "mp3" : ["ogg", "oga", "wav", "flac", "m4a", "aac", "opus"].includes(e) ? e : "mp3"; };
/* ---------- search ---------- */
async function searchMusic(query) {
  const min = Number(opt("min", 15)), max = Number(opt("max", 240)), out = [];
  try {
    const u = new URL("https://api.openverse.org/v1/audio/");
    u.search = new URLSearchParams({ q: query, license_type: "commercial,modification", page_size: "20", category: "music", mature: "false" }).toString();
    const j = await getJson(u.href);
    for (const r of j.results || []) {
      const dur = (r.duration || 0) / 1000;
      if (NONCOMMERCIAL.test(r.license || "") || (dur && (dur < min || dur > max)) || !r.url) continue;
      out.push({ source: "Openverse/" + (r.source || r.provider), id: r.id, title: r.title, author: r.creator || "", duration: Math.round(dur), license: "CC " + String(r.license).toUpperCase() + (r.license_version ? " " + r.license_version : ""), license_url: r.license_url, page: r.foreign_landing_url, url: r.url, ext: audioExt(r.filetype || path.extname(new URL(r.url).pathname).slice(1)) });
    }
  } catch (e) { console.error("Openverse: " + e.message); }
  if (process.env.JAMENDO_CLIENT_ID) {
    try {
      const u = new URL("https://api.jamendo.com/v3.0/tracks/");
      u.search = new URLSearchParams({ client_id: process.env.JAMENDO_CLIENT_ID, format: "json", limit: "20", search: query, include: "licenses", audioformat: "mp32", durationbetween: `${min}_${max}` }).toString();
      const j = await getJson(u.href);
      for (const r of j.results || []) {
        if (!r.audiodownload_allowed || !r.audiodownload || NONCOMMERCIAL.test(r.license_ccurl || "")) continue;
        out.push({ source: "Jamendo", id: r.id, title: r.name, author: r.artist_name, duration: r.duration, license: "CC " + (r.license_ccurl.match(/licenses\/([^/]+)/)?.[1] || "").toUpperCase(), license_url: r.license_ccurl, page: r.shareurl, url: r.audiodownload, ext: "mp3" });
      }
    } catch (e) { console.error("Jamendo: " + e.message); }
  }
  return out;
}
async function searchVisual(type, query) {
  const orient = opt("orientation", "portrait"), out = [];
  if (process.env.PEXELS_API_KEY) {
    try {
      const H = { Authorization: process.env.PEXELS_API_KEY };
      if (type === "video") {
        const j = await getJson(`https://api.pexels.com/videos/search?${new URLSearchParams({ query, orientation: orient, per_page: "15", size: "medium" })}`, H);
        for (const v of j.videos || []) {
          const files = (v.video_files || []).filter((f) => f.file_type === "video/mp4" && f.width && f.height).sort((a, b) => Math.abs(Math.max(a.width, a.height) - 1920) - Math.abs(Math.max(b.width, b.height) - 1920));
          if (files[0]) out.push({ source: "Pexels", id: v.id, title: (v.url.match(/video\/([^/]+)-\d+\/?$/)?.[1] || query).replace(/-/g, " "), author: v.user?.name || "", duration: v.duration, size: `${files[0].width}x${files[0].height}`, license: "Pexels License (uso comercial livre)", license_url: "https://www.pexels.com/license/", page: v.url, url: files[0].link, ext: "mp4" });
        }
      } else {
        const j = await getJson(`https://api.pexels.com/v1/search?${new URLSearchParams({ query, orientation: orient, per_page: "15" })}`, H);
        for (const p of j.photos || []) out.push({ source: "Pexels", id: p.id, title: p.alt || query, author: p.photographer, size: `${p.width}x${p.height}`, license: "Pexels License (uso comercial livre)", license_url: "https://www.pexels.com/license/", page: p.url, url: p.src.portrait && orient === "portrait" ? p.src.large2x : p.src.original, ext: "jpg" });
      }
    } catch (e) { console.error("Pexels: " + e.message); }
  } else console.error("Pexels: falta PEXELS_API_KEY no .env");
  if (process.env.PIXABAY_API_KEY) {
    try {
      const base = type === "video" ? "https://pixabay.com/api/videos/" : "https://pixabay.com/api/";
      const j = await getJson(`${base}?${new URLSearchParams({ key: process.env.PIXABAY_API_KEY, q: query.slice(0, 100), per_page: "15", safesearch: "true", ...(type === "photo" ? { image_type: "photo", orientation: orient === "portrait" ? "vertical" : "horizontal" } : {}) })}`);
      for (const h of j.hits || []) {
        if (type === "video") { const f = h.videos?.large?.url ? h.videos.large : h.videos?.medium; if (f?.url) out.push({ source: "Pixabay", id: h.id, title: h.tags, author: h.user, duration: h.duration, size: `${f.width}x${f.height}`, license: "Pixabay Content License (uso comercial livre)", license_url: "https://pixabay.com/service/license-summary/", page: h.pageURL, url: f.url, ext: "mp4" }); }
        else out.push({ source: "Pixabay", id: h.id, title: h.tags, author: h.user, size: `${h.imageWidth}x${h.imageHeight}`, license: "Pixabay Content License (uso comercial livre)", license_url: "https://pixabay.com/service/license-summary/", page: h.pageURL, url: h.largeImageURL, ext: "jpg" });
      }
    } catch (e) { console.error("Pixabay: " + e.message); }
  } else console.error("Pixabay: falta PIXABAY_API_KEY no .env");
  return out;
}
async function searchPolyHaven(type, query) {
  const t = type === "model" ? "models" : "hdris";
  const all = await getJson(`https://api.polyhaven.com/assets?t=${t}`);
  const ws = query.toLowerCase().split(/\s+/).filter(Boolean);
  return Object.entries(all).map(([id, a]) => ({ id, a, hay: [id, a.name, ...(a.tags || []), ...(a.categories || [])].join(" ").toLowerCase() }))
    .filter((x) => ws.every((w) => x.hay.includes(w))).sort((x, y) => (y.a.download_count || 0) - (x.a.download_count || 0)).slice(0, 15)
    .map(({ id, a }) => ({ source: "Poly Haven", id, title: a.name, author: Object.keys(a.authors || {}).join(", "), license: "CC0 (domínio público)", license_url: "https://polyhaven.com/license", page: `https://polyhaven.com/a/${id}`, ext: type === "model" ? "glb" : "hdr" }));
}

/* ---------- get ---------- */
async function getPolyHavenModel(r) {
  const files = await getJson(`https://api.polyhaven.com/files/${r.id}`);
  const g = files.gltf?.["1k"]?.gltf || files.gltf?.["2k"]?.gltf; if (!g) throw new Error("Esse modelo não tem glTF.");
  const work = path.join(assets, ".gltf-" + r.id); rmSync(work, { recursive: true, force: true }); mkdirSync(work, { recursive: true });
  const gl = path.join(work, path.basename(new URL(g.url).pathname)); await download(g.url, gl);
  for (const [rel, inc] of Object.entries(g.include || {})) { const d = path.join(work, rel); mkdirSync(path.dirname(d), { recursive: true }); await download(inc.url, d); }
  const dest = path.join(assets, fname(r.title, r.id, "glb"));
  const gp = path.join(path.dirname(new URL(import.meta.url).pathname.replace(/^\/(\w:)/, "$1")), "node_modules", "gltf-pipeline", "bin", "gltf-pipeline.js");
  run([process.execPath], [gp, "-i", gl, "-o", dest, "--binary"]);
  rmSync(work, { recursive: true, force: true });
  return dest;
}
async function get(k, n) {
  const r = pick(k, n);
  if (k === "model") { const dest = await getPolyHavenModel(r); return finish(dest, r); }
  if (k === "hdri") {
    const files = await getJson(`https://api.polyhaven.com/files/${r.id}`), h = files.hdri?.["1k"]?.hdr || files.hdri?.["2k"]?.hdr;
    const dest = path.join(assets, fname(r.title, r.id, "hdr")); await download(h.url, dest);
    const jpg = path.join(assets, fname(r.title, r.id, "jpg")); await download(`https://cdn.polyhaven.com/asset_img/primary/${r.id}.png?height=1920`, jpg).catch(() => null);
    if (existsSync(jpg)) saveCredit(jpg, { source: r.source, title: r.title + " (prévia do HDRI)", author: r.author, license: r.license, license_url: r.license_url, url: r.page });
    return finish(dest, r, existsSync(jpg) ? { preview: path.relative(ROOT, jpg) } : {});
  }
  const dest = path.join(assets, fname(r.title, r.id, r.ext));
  await download(r.url, dest);
  if (k === "music") { const p = spawnSync("ffprobe", ["-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", dest], { encoding: "utf8" }); if (!(Number(p.stdout) > 1)) throw new Error("O arquivo baixado não é um áudio válido."); }
  return finish(dest, r);
}
function finish(dest, r, extra = {}) {
  const c = saveCredit(dest, { source: r.source, title: r.title, author: r.author, license: r.license, license_url: r.license_url, url: r.page });
  return { arquivo: path.relative(ROOT, dest), tamanho_mb: +(statSync(dest).size / 1048576).toFixed(2), credito: c, ...extra, proximo: "upload_asset deste arquivo no Vox, depois add_music / add_broll / add_3d com o asset_id" };
}

/* ---------- link (client's own video) ---------- */
async function link(url) {
  let host; try { host = new URL(url).hostname; } catch { throw new Error("Link inválido."); }
  const own = opt("own");
  if (BLOCKED.test(host) && !own) throw new Error(`BLOQUEADO: ${host} é plataforma de outros criadores ou de música comercial. Só baixe se for vídeo da própria cliente: repita com --own "explicação" depois que a pessoa confirmar que o vídeo é dela.`);
  if (/spotify|soundcloud|deezer|music\.apple|tidal/i.test(host)) throw new Error("BLOQUEADO: música de streaming nunca é baixada (direitos autorais).");
  const y = bin("yt-dlp", ["--version"], "yt_dlp"); if (!y) throw new Error("yt-dlp não está instalado: rode npm run setup");
  const before = new Set(readdirSync(assets));
  run(y, ["--no-playlist", "-f", "bv*[height<=1920]+ba/b", "--merge-output-format", "mp4", "-o", path.join(assets, "cliente-%(id)s.%(ext)s"), url]);
  const got = readdirSync(assets).filter((f) => !before.has(f) && !f.endsWith(".part"));
  if (!got.length) throw new Error("yt-dlp não salvou nenhum arquivo.");
  const dest = path.join(assets, got[0]);
  saveCredit(dest, { source: "Cliente", title: got[0], author: "cliente", license: "Vídeo da própria cliente" + (own ? " (" + own + ")" : ""), url });
  return { arquivo: path.relative(ROOT, dest), proximo: "upload_asset no Vox e add_clip" };
}

try {
  if (cmd === "search") {
    if (!q) usage();
    const list = kind === "music" ? await searchMusic(q) : kind === "video" || kind === "photo" ? await searchVisual(kind, q) : kind === "model" || kind === "hdri" ? await searchPolyHaven(kind, q) : usage();
    writeFileSync(resultsFile(kind), JSON.stringify(list, null, 1));
    say(list.map((r, i) => ({ n: i + 1, titulo: r.title, autor: r.author, fonte: r.source, licenca: r.license, duracao_s: r.duration, tamanho: r.size, pagina: r.page })));
    if (!list.length) console.error("Nada encontrado. Tente outra busca (em inglês costuma achar mais).");
  } else if (cmd === "get") say(await get(kind, q));
  else if (cmd === "link") say(await link(kind));
  else usage();
} catch (e) { console.error("ERRO: " + e.message); process.exit(1); }
