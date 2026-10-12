import { defineConfig, devices } from "@playwright/test";

/** Teste de USO REAL: o app de verdade (backend na 8000 com a base de teste
 *  em _tmp/base_qualidade, Vite na 3000), a API da Anthropic de verdade, o
 *  Remotion de verdade. Nada e falsificado; cada passo deixa um print em
 *  _relatorios/uso-real-<data>/.
 *
 *    npx playwright test -c playwright.real.config.js
 *
 *  Antes: suba o backend com VOX_DIR_BASE=D:/VOX-VIDEOS/_tmp/base_qualidade
 *  (ver C:/Users/<voce>/skills/.claude/launch.json: vox-qualidade-backend)
 *  e `npm run dev`. Gasta API (teto por rodada no painel).
 */
export default defineConfig({
  testDir: "./e2e-real",
  timeout: 45 * 60_000,
  expect: { timeout: 30_000 },
  fullyParallel: false,
  workers: 1,
  retries: 0,
  reporter: [["list"]],
  use: {
    baseURL: "http://localhost:3000",
    viewport: { width: 1440, height: 900 },
    trace: "retain-on-failure",
    video: "off",
    actionTimeout: 30_000,
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
});
