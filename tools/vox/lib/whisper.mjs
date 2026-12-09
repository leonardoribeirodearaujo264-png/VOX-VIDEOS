// Transcription with whisper.cpp (installed by `npm run setup`) and TikTok-style grouping with @remotion/captions.
import { spawnSync } from "node:child_process";
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { transcribe, toCaptions } from "@remotion/install-whisper-cpp";
import { createTikTokStyleCaptions } from "@remotion/captions";

const here = path.dirname(fileURLToPath(import.meta.url));
export const WHISPER_DIR = path.resolve(here, "../.whisper");
export const WHISPER_MODEL = process.env.VOX_WHISPER_MODEL || "medium";

export function toWav16k(input, out) {
  mkdirSync(path.dirname(out), { recursive: true });
  const r = spawnSync("ffmpeg", ["-y", "-loglevel", "error", "-i", input, "-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", out], { encoding: "utf8" });
  if (r.status !== 0) throw new Error("ffmpeg não extraiu o áudio: " + (r.stderr || "").slice(0, 300));
  return out;
}

// Returns { language, text, words: [{ t, s, e, p }] } in seconds of the file. Cached next to the work folder.
export async function transcribeFile(input, { workDir, language = "auto", force = false } = {}) {
  if (!existsSync(path.join(WHISPER_DIR, `ggml-${WHISPER_MODEL}.bin`))) throw new Error("whisper.cpp não está instalado: rode npm run setup");
  const dir = workDir || path.join(path.dirname(input), ".vox-work", path.basename(input));
  const cache = path.join(dir, "transcript.json");
  if (!force && existsSync(cache)) return JSON.parse(readFileSync(cache, "utf8"));
  const wav = toWav16k(input, path.join(dir, "audio16k.wav"));
  const res = await transcribe({ inputPath: wav, whisperPath: WHISPER_DIR, whisperCppVersion: "1.7.4", model: WHISPER_MODEL, modelFolder: WHISPER_DIR, tokenLevelTimestamps: true, language, splitOnWord: true, printOutput: false });
  const { captions } = toCaptions({ whisperCppOutput: res });
  const speech = speechIntervals(wav);
  const words = snapToSpeech(captions.map((c) => ({ t: c.text.trim(), s: c.startMs / 1000, e: c.endMs / 1000, p: c.confidence ?? null })).filter((w) => w.t && !/^\[.*\]$/.test(w.t)), speech);
  // Keep the Remotion captions in step with the corrected word times.
  const fixed = []; let wi = 0;
  for (const c of captions) { const t = c.text.trim(); if (!t || /^\[.*\]$/.test(t)) continue; const w = words[wi++]; fixed.push({ ...c, startMs: Math.round(w.s * 1000), endMs: Math.round(w.e * 1000), timestampMs: Math.round(w.s * 1000) }); }
  const out = { language: res.result?.language || language, text: words.map((w) => w.t).join(" "), words, speech, captions: fixed };
  writeFileSync(cache, JSON.stringify(out, null, 1));
  return out;
}

// Where there is voice, from FFmpeg silencedetect (no extra dependency).
export function speechIntervals(wav, { noise = "-35dB", minSilence = 0.25 } = {}) {
  const r = spawnSync("ffmpeg", ["-hide_banner", "-nostats", "-i", wav, "-af", `silencedetect=noise=${noise}:d=${minSilence}`, "-f", "null", "-"], { encoding: "utf8" });
  const log = r.stderr || "", dur = Number((log.match(/Duration: (\d+):(\d+):([\d.]+)/) || []).slice(1).reduce((a, v, i) => a + Number(v) * [3600, 60, 1][i], 0)) || Infinity;
  const sil = []; let st = null;
  for (const m of log.matchAll(/silence_(start|end): ([\d.]+)/g)) { if (m[1] === "start") st = Number(m[2]); else if (st !== null) { sil.push([st, Number(m[2])]); st = null; } }
  if (st !== null) sil.push([st, dur]);
  const out = []; let at = 0;
  for (const [a, b] of sil) { if (a - at > 0.05) out.push([at, a]); at = b; }
  if (dur - at > 0.05 && dur !== Infinity) out.push([at, dur]);
  return out.map(([a, b]) => [Math.round(a * 1000) / 1000, Math.round(b * 1000) / 1000]);
}
// Whisper's word times drift into pauses; pull each word inside the voiced stretch it overlaps most, keeping order.
export function snapToSpeech(words, speech) {
  if (!speech.length) return words;
  const inside = (t) => speech.find(([a, b]) => t >= a && t <= b);
  const next = (t) => speech.find(([a]) => a >= t), prev = (t) => [...speech].reverse().find(([, b]) => b <= t);
  let last = 0;
  return words.map((w) => {
    let s = w.s, e = w.e;
    if (!inside(s)) { const n = next(s); if (n && n[0] < e + 1.5) s = n[0]; }
    if (!inside(e)) { const p = prev(e); if (p && p[1] > s) e = p[1]; }
    const seg = inside(s); if (seg && e > seg[1] + 0.05 && e - s > 1.2) e = seg[1];
    s = Math.max(s, last); e = Math.max(e, s + 0.08); last = e;
    return { ...w, s: Math.round(s * 1000) / 1000, e: Math.round(e * 1000) / 1000 };
  });
}
// TikTok-style pages (createTikTokStyleCaptions), then split so a page never shows more than maxWords words.
export function viralPages(transcript, { maxWords = 3, combineMs = 900 } = {}) {
  const { pages } = createTikTokStyleCaptions({ captions: transcript.captions, combineTokensWithinMilliseconds: combineMs });
  const out = [];
  for (const pg of pages) {
    const ws = pg.tokens.map((t) => ({ t: t.text.trim(), s: t.fromMs / 1000, e: t.toMs / 1000 })).filter((w) => w.t);
    for (let i = 0; i < ws.length; i += maxWords) out.push({ words: ws.slice(i, i + maxWords) });
  }
  return out;
}
