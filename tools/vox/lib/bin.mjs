// Finds the command-line tools `npm run setup` installed (pip puts them in ~/.local/bin or Python's Scripts folder).
import { spawnSync } from "node:child_process";
import { existsSync, readdirSync } from "node:fs";
import os from "node:os";
import path from "node:path";

const win = process.platform === "win32";
const cache = new Map();
function candidates(name) {
  const exe = win ? [name + ".exe", name + ".cmd", name] : [name];
  const dirs = [path.join(os.homedir(), ".local", "bin")];
  if (process.platform === "darwin") { const lib = path.join(os.homedir(), "Library", "Python"); if (existsSync(lib)) for (const v of readdirSync(lib)) dirs.push(path.join(lib, v, "bin")); dirs.push("/opt/homebrew/bin", "/usr/local/bin"); }
  if (win) { const roam = path.join(process.env.APPDATA || "", "Python"); if (existsSync(roam)) for (const v of readdirSync(roam)) dirs.push(path.join(roam, v, "Scripts")); }
  return [...exe, ...dirs.flatMap((d) => exe.map((e) => path.join(d, e)))];
}
const works = (cmd, args) => spawnSync(cmd, args, { stdio: "ignore", shell: false }).status === 0;
// Returns [command, ...prefixArgs] ready for spawnSync, or null.
export function bin(name, probeArgs = ["--version"], pyModule = null) {
  if (cache.has(name)) return cache.get(name);
  let found = null;
  for (const c of candidates(name)) if (works(c, probeArgs)) { found = [c]; break; }
  if (!found && pyModule) for (const py of ["python3", "python", "py"]) if (works(py, ["-m", pyModule, ...probeArgs])) { found = [py, "-m", pyModule]; break; }
  cache.set(name, found);
  return found;
}
export function run(name, args, opts = {}) {
  const b = Array.isArray(name) ? name : bin(name);
  if (!b) throw new Error(`${name} não está instalado: rode npm run setup`);
  const r = spawnSync(b[0], [...b.slice(1), ...args], { encoding: "utf8", maxBuffer: 1 << 28, ...opts });
  if (r.status !== 0) throw new Error(`${name} falhou: ${(r.stderr || r.stdout || "").slice(-600)}`);
  return r.stdout;
}
