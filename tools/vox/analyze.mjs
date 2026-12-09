#!/usr/bin/env node
// Vox analysis of a raw video, before any edit.
//   node tools/vox/analyze.mjs <video> [--project <name>] [--every 1.5] [--lang auto|en|pt]
// Writes to projects/<name>/analysis/<video>/ (or next to the video):
//   analysis.json  everything below, machine-readable
//   analysis.md    the same, short, for reading in the conversation
//   sheets/*.jpg   contact sheets: 8 frames each with their timestamp, one frame every --every seconds
//   scenes/*.jpg   one frame at the start of each scene change (PySceneDetect)
// Silences come from auto-editor (the same detection it uses to cut); words and times from whisper.cpp.
import { mkdirSync, writeFileSync, readFileSync, readdirSync, rmSync, existsSync } from "node:fs";
import path from "node:path";
import { spawnSync } from "node:child_process";
import { bin, run } from "./lib/bin.mjs";
import { probe, projectDir, ROOT } from "./lib/project.mjs";
import { transcribeFile } from "./lib/whisper.mjs";

const argv = process.argv.slice(2), opt = (k, d) => { const i = argv.indexOf("--" + k); return i >= 0 ? argv[i + 1] : d; };
const input = argv.find((a, i) => !a.startsWith("--") && !(i > 0 && argv[i - 1].startsWith("--")));
if (!input) { console.error("uso: node tools/vox/analyze.mjs <vídeo> [--project nome] [--every 1.5] [--lang auto]"); process.exit(2); }
const file = path.resolve(input); if (!existsSync(file)) { console.error("não achei " + file); process.exit(2); }
const every = Math.max(0.5, Number(opt("every", 1.5)) || 1.5), lang = opt("lang", "auto"), project = opt("project");
const out = project ? path.join(projectDir(project), "analysis", path.basename(file)) : path.join(path.dirname(file), ".vox-work", path.basename(file));
mkdirSync(out, { recursive: true });
const log = (m) => process.stderr.write("▸ " + m + "\n");
const r2 = (x) => Math.round(x * 100) / 100;
const hms = (t) => { const m = Math.floor(t / 60), s = t - m * 60; return String(m).padStart(2, "0") + ":" + s.toFixed(1).padStart(4, "0"); };

const meta = probe(file);
log(`vídeo ${meta.w}x${meta.h}, ${meta.dur.toFixed(1)} s`);

// 1. frames every N seconds, with the time written on them, tiled 4x2 into contact sheets
log("frames e folhas de contato");
const fdir = path.join(out, "frames"), sdir = path.join(out, "sheets");
for (const d of [fdir, sdir]) { rmSync(d, { recursive: true, force: true }); mkdirSync(d, { recursive: true }); }
const scale = meta.h >= meta.w ? "scale=-2:480" : "scale=640:-2";
const label = "drawtext=text='%{pts\\:hms}':x=8:y=8:fontsize=26:fontcolor=white:box=1:boxcolor=black@0.6:boxborderw=6";
let ok = spawnSync("ffmpeg", ["-y", "-loglevel", "error", "-i", file, "-vf", `fps=1/${every},${scale},${label}`, "-q:v", "4", path.join(fdir, "f_%04d.jpg")]).status === 0;
if (!ok) ok = spawnSync("ffmpeg", ["-y", "-loglevel", "error", "-i", file, "-vf", `fps=1/${every},${scale}`, "-q:v", "4", path.join(fdir, "f_%04d.jpg")]).status === 0; // ffmpeg without fonts
const frames = readdirSync(fdir).filter((f) => f.endsWith(".jpg")).sort().map((f, i) => ({ t: r2(i * every + every / 2), path: path.relative(ROOT, path.join(fdir, f)) }));
spawnSync("ffmpeg", ["-y", "-loglevel", "error", "-i", path.join(fdir, "f_%04d.jpg"), "-vf", "tile=4x2:padding=6:color=white", "-q:v", "4", path.join(sdir, "sheet_%02d.jpg")]);
const sheets = readdirSync(sdir).filter((f) => f.endsWith(".jpg")).sort().map((f, i) => ({ path: path.relative(ROOT, path.join(sdir, f)), from: r2(i * 8 * every), to: r2(Math.min(meta.dur, (i + 1) * 8 * every)) }));

// 2. scene changes
log("trocas de cena (PySceneDetect)");
let scenes = [];
const sd = bin("scenedetect", ["version"], "scenedetect");
if (sd) {
  const sc = path.join(out, "scenes"); rmSync(sc, { recursive: true, force: true }); mkdirSync(sc, { recursive: true });
  try {
    run(sd, ["-q", "-i", file, "-o", sc, "detect-adaptive", "list-scenes", "-f", "scenes.csv", "save-images", "-n", "1", "-H", "480"]);
    const csv = readFileSync(path.join(sc, "scenes.csv"), "utf8").trim().split(/\r?\n/).slice(2).map((l) => l.split(","));
    const imgs = readdirSync(sc).filter((f) => f.endsWith(".jpg")).sort();
    scenes = csv.map((c, i) => ({ n: i + 1, start: r2(Number(c[3])), end: r2(Number(c[6])), frame: imgs[i] ? path.relative(ROOT, path.join(sc, imgs[i])) : null }));
    // Dissolves and camera moves can hide cuts from the adaptive detector: retry with the content detector.
    if (scenes.length <= 1 && meta.dur > 8) {
      rmSync(sc, { recursive: true, force: true }); mkdirSync(sc, { recursive: true });
      run(sd, ["-q", "-i", file, "-o", sc, "detect-content", "-t", "15", "list-scenes", "-f", "scenes.csv", "save-images", "-n", "1", "-H", "480"]);
      const csv2 = readFileSync(path.join(sc, "scenes.csv"), "utf8").trim().split(/\r?\n/).slice(2).map((l) => l.split(","));
      const imgs2 = readdirSync(sc).filter((f) => f.endsWith(".jpg")).sort();
      if (csv2.length > 1) scenes = csv2.map((c, i) => ({ n: i + 1, start: r2(Number(c[3])), end: r2(Number(c[6])), frame: imgs2[i] ? path.relative(ROOT, path.join(sc, imgs2[i])) : null }));
    }
  } catch (e) { log("PySceneDetect falhou: " + e.message.slice(0, 200)); }
} else log("PySceneDetect não encontrado (rode npm run setup)");

// 3. silences and pauses (auto-editor)
log("silêncios (auto-editor)");
let silences = [];
const ae = bin("auto-editor", ["--version"]);
if (ae) {
  try {
    const tl = path.join(out, "auto-editor.v1.json");
    run(ae, [file, "--margin", "0.12s", "--export", "v1", "-o", tl, "--no-open", "--progress", "none"]);
    const j = JSON.parse(readFileSync(tl, "utf8")), [n, d] = j.timebase.split("/").map(Number), fps = n / d;
    silences = j.chunks.filter((c) => c[2] !== 1).map((c) => ({ start: r2(c[0] / fps), end: r2(c[1] / fps) })).filter((s) => s.end - s.start >= 0.2);
  } catch (e) { log("auto-editor falhou: " + e.message.slice(0, 200)); }
} else log("auto-editor não encontrado (rode npm run setup)");

// 4. transcription
log("transcrição (whisper.cpp)");
const tr = await transcribeFile(file, { workDir: out, language: lang });
const sentences = []; let cur = null;
for (const w of tr.words) {
  if (!cur || w.s - cur.e > 0.6) { if (cur) sentences.push(cur); cur = { s: w.s, e: w.e, words: [] }; }
  cur.words.push(w.t); cur.e = w.e;
  if (/[.!?…]$/.test(w.t)) { sentences.push(cur); cur = null; }
}
if (cur) sentences.push(cur);
const said = sentences.map((s, i) => ({ n: i + 1, start: r2(s.s), end: r2(s.e), text: s.words.join(" ") }));
const silentTotal = silences.reduce((a, s) => a + s.end - s.start, 0);

const analysis = {
  file: path.relative(ROOT, file), duration: r2(meta.dur), width: meta.w, height: meta.h, has_audio: meta.hasAudio,
  language: tr.language, words: tr.words.length, words_per_minute: meta.dur ? Math.round(tr.words.length / (meta.dur / 60)) : 0,
  silences, silence_total: r2(silentTotal), speech: tr.speech, sentences: said, scenes, frames_every: every, frames, sheets,
  transcript: path.relative(ROOT, path.join(out, "transcript.json")),
};
writeFileSync(path.join(out, "analysis.json"), JSON.stringify(analysis, null, 1));
const md = [
  `# Análise: ${path.basename(file)}`,
  `${meta.w}x${meta.h} · ${meta.dur.toFixed(1)} s · idioma ${tr.language} · ${tr.words.length} palavras (${analysis.words_per_minute}/min) · silêncio total ${silentTotal.toFixed(1)} s`,
  ``, `## Fala (whisper.cpp)`, ...(said.length ? said.map((s) => `${s.n}. [${hms(s.start)}–${hms(s.end)}] ${s.text}`) : ["SEM FALA: o whisper não ouviu voz (provavelmente só música). Não há legenda de fala: use textos na tela; os 'silêncios' abaixo não são pausas de fala."]),
  ``, `## Silêncios e pausas (auto-editor)`, silences.length ? silences.map((s) => `${hms(s.start)}–${hms(s.end)} (${(s.end - s.start).toFixed(1)} s)`).join(" · ") : "nenhum",
  ``, `## Trocas de cena (PySceneDetect)`, scenes.length ? scenes.map((s) => `cena ${s.n}: ${hms(s.start)}–${hms(s.end)}${s.frame ? " → " + s.frame : ""}`).join("\n") : "uma cena só",
  ``, `## Folhas de contato (olhe estas imagens: 8 quadros cada, tempo escrito no canto)`, ...sheets.map((s) => `- ${s.path} (${hms(s.from)}–${hms(s.to)})`),
].join("\n");
writeFileSync(path.join(out, "analysis.md"), md);
console.log(md + `\n\n(analysis.json em ${path.relative(ROOT, out)})`);
