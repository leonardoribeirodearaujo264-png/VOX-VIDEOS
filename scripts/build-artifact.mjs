#!/usr/bin/env node
// Builds the Vox editor as a Claude artifact: `pnpm build:artifact` writes apps/web/dist-artifact/.
//
// A Claude artifact is a folder of static files served under a sub-path, inside a sandbox:
// - at most 512 files per version, 32 MiB per file;
// - names starting with "_" are reserved by the host, so _headers / _redirects cannot ship;
// - no service workers, no SharedArrayBuffer, no fetch() of data: URLs.
// vite.config.ts handles the code side under VOX_ARTIFACT=1; this script runs that build and trims the output.

import { execFileSync } from "node:child_process";
import { copyFileSync, existsSync, mkdirSync, readdirSync, readFileSync, rmSync, statSync, writeFileSync } from "node:fs";
import { createRequire } from "node:module";
import { dirname, join, relative } from "node:path";
import { fileURLToPath } from "node:url";

const root = fileURLToPath(new URL("..", import.meta.url));
const web = join(root, "apps/web");
const out = join(web, "dist-artifact");
const MAX_FILES = 500; // the host allows 512; keep room for files added beside the build
const MAX_FILE_BYTES = 32 * 1024 * 1024;

rmSync(out, { recursive: true, force: true });
execFileSync("pnpm", ["exec", "vite", "build", "--outDir", out, "--emptyOutDir"], {
  cwd: web,
  stdio: "inherit",
  env: { ...process.env, VOX_ARTIFACT: "1" },
  shell: process.platform === "win32",
});

// ffmpeg.wasm (single-threaded: the sandbox has no SharedArrayBuffer) ships beside the app, because the CDN the web
// build downloads it from is outside the sandbox. The app points the ffmpeg fallback here (src/artifact/claude-artifact.ts).
{
  const require = createRequire(join(web, "package.json"));
  const entry = require.resolve("@ffmpeg/core"); // .../@ffmpeg/core/dist/<format>/ffmpeg-core.js
  const coreDir = join(dirname(dirname(entry)), "esm");
  mkdirSync(join(out, "ffmpeg"), { recursive: true });
  for (const name of ["ffmpeg-core.js", "ffmpeg-core.wasm"]) copyFileSync(join(coreDir, name), join(out, "ffmpeg", name));
}

// Host-reserved or useless in the sandbox.
for (const name of ["_headers", "_redirects", "sw.js"]) rmSync(join(out, name), { force: true });

// Keep only the latin subset of each bundled Google font: the other subsets (cyrillic, greek, vietnamese, ...) are
// most of the files and would push the build over the host's file limit.
const fontsDir = join(out, "fonts");
const fontsCss = join(fontsDir, "google-fonts.css");
if (existsSync(fontsCss)) {
  const css = readFileSync(fontsCss, "utf8");
  const pruned = css.replace(/\/\*\s*([\w-]+)\s*\*\/\s*@font-face\s*\{[^}]*\}\s*/g, (block, subset) =>
    subset === "latin" ? block : "",
  );
  writeFileSync(fontsCss, pruned);
  const referenced = new Set();
  for (const file of readdirSync(fontsDir).filter((name) => name.endsWith(".css"))) {
    for (const match of readFileSync(join(fontsDir, file), "utf8").matchAll(/url\((?:\.\/)?([^)"']+)\)/g)) {
      referenced.add(match[1]);
    }
  }
  // Fonts the app loads by name from code (not through a stylesheet) must stay.
  const keepByName = /jetbrains|fraunces|inter|helvetiker/i;
  for (const file of readdirSync(fontsDir)) {
    if (file.endsWith(".woff2") && !referenced.has(file) && !keepByName.test(file)) rmSync(join(fontsDir, file));
  }
}

const files = [];
const walk = (dir) => {
  for (const name of readdirSync(dir)) {
    const path = join(dir, name);
    if (statSync(path).isDirectory()) walk(path);
    else files.push(path);
  }
};
walk(out);

const problems = [];
if (files.length > MAX_FILES) problems.push(`${files.length} files (limit ${MAX_FILES})`);
for (const file of files) {
  const rel = relative(out, file);
  if (rel.split("/").some((part) => part.startsWith("_") && part !== "__vite-browser-external")) {
    if (!/^assets\/__vite-browser-external/.test(rel)) problems.push(`reserved name: ${rel}`);
  }
  if (statSync(file).size > MAX_FILE_BYTES) problems.push(`over 32 MiB: ${rel}`);
}
const bytes = files.reduce((sum, file) => sum + statSync(file).size, 0);
console.log(`\nVox artifact build: ${files.length} files, ${(bytes / 1048576).toFixed(1)} MiB in ${relative(root, out)}`);
if (problems.length) {
  console.error("Not publishable as an artifact:\n  " + problems.join("\n  "));
  process.exit(1);
}
