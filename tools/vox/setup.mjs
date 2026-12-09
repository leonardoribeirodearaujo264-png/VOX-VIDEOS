#!/usr/bin/env node
// Vox setup: FFmpeg, whisper.cpp (medium, multilingual: English + Portuguese), PySceneDetect, auto-editor and yt-dlp.
// Works on macOS, Linux and Windows. Run from the repo root with: npm run setup
import { spawnSync } from "node:child_process";
import { existsSync, readdirSync, rmSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
const WHISPER_DIR = path.join(here, ".whisper");
const WHISPER_VERSION = "1.7.4";
const MODEL = process.env.VOX_WHISPER_MODEL || "medium"; // multilingual; never the ".en" model, the client talks English and the team Portuguese
const win = process.platform === "win32";
const log = (m) => console.log("\n▸ " + m);
const has = (cmd, args = ["--version"]) => spawnSync(cmd, args, { stdio: "ignore", shell: win }).status === 0;
const run = (cmd, args, opts = {}) => { const r = spawnSync(cmd, args, { stdio: "inherit", shell: win, ...opts }); if (r.status !== 0) throw new Error(`${cmd} ${args.join(" ")} failed`); };

const problems = [];
const step = async (name, fn) => { log(name); try { await fn(); console.log("  ok"); } catch (e) { console.log("  FAILED: " + e.message); problems.push(name + ": " + e.message); } };

await step("FFmpeg", () => {
  if (has("ffmpeg", ["-version"]) && has("ffprobe", ["-version"])) return;
  if (process.platform === "darwin" && has("brew")) return run("brew", ["install", "ffmpeg"]);
  if (process.platform === "linux" && has("apt-get", ["--version"])) return run("sh", ["-c", "(command -v sudo >/dev/null && sudo apt-get update && sudo apt-get install -y ffmpeg) || (apt-get update && apt-get install -y ffmpeg)"]);
  if (win && has("winget")) return run("winget", ["install", "-e", "--id", "Gyan.FFmpeg"]);
  throw new Error("install FFmpeg from https://ffmpeg.org/download.html and run again");
});

const py = ["python3", "python", "py"].find((p) => has(p, ["--version"]));
await step("PySceneDetect, auto-editor, yt-dlp (pip)", () => {
  if (!py) throw new Error("Python 3.10+ not found: install it from https://www.python.org");
  const pkgs = ["scenedetect[opencv-headless]==0.7.4", "auto-editor==31.12.0", "yt-dlp"];
  const base = [ "-m", "pip", "install", "--upgrade", "--user", ...pkgs];
  const r = spawnSync(py, base, { stdio: "inherit", shell: win });
  if (r.status !== 0) run(py, ["-m", "pip", "install", "--upgrade", "--break-system-packages", "--user", ...pkgs]);
});

await step("Node packages (@remotion/captions, @remotion/install-whisper-cpp)", () => run("npm", ["install", "--no-audit", "--no-fund"], { cwd: here }));

await step(`whisper.cpp ${WHISPER_VERSION} + model ${MODEL}`, async () => {
  const { installWhisperCpp, downloadWhisperModel } = await import("@remotion/install-whisper-cpp");
  // The installer wants to create the folder itself; an empty leftover from a failed run is removed first.
  if (existsSync(WHISPER_DIR) && !existsSync(path.join(WHISPER_DIR, "build")) && readdirSync(WHISPER_DIR).length === 0) rmSync(WHISPER_DIR, { recursive: true });
  await installWhisperCpp({ to: WHISPER_DIR, version: WHISPER_VERSION, printOutput: true });
  await downloadWhisperModel({ model: MODEL, folder: WHISPER_DIR, printOutput: true });
});

await step("Check", () => {
  const miss = [];
  if (!has("ffmpeg", ["-version"])) miss.push("ffmpeg");
  if (py && spawnSync(py, ["-c", "import scenedetect"], { shell: win }).status !== 0) miss.push("scenedetect");
  if (py && spawnSync(py, ["-m", "auto_editor", "--version"], { shell: win }).status !== 0 && !has("auto-editor")) miss.push("auto-editor");
  if (py && spawnSync(py, ["-m", "yt_dlp", "--version"], { shell: win }).status !== 0) miss.push("yt-dlp");
  if (!existsSync(path.join(WHISPER_DIR, `ggml-${MODEL}.bin`))) miss.push("whisper model");
  if (miss.length) throw new Error("missing: " + miss.join(", "));
});

if (problems.length) { console.log("\nSetup finished with problems:\n- " + problems.join("\n- ")); process.exit(1); }
console.log("\nVox setup done. Put PEXELS_API_KEY, PIXABAY_API_KEY and JAMENDO_CLIENT_ID in .env (see .env.example).");
