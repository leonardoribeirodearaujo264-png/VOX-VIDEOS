import { defineConfig, devices } from "@playwright/test";

/** Testes de ponta a ponta da INTERFACE.
 *
 *  Rodam contra o bundle de producao (`dist`) servido pelo `vite preview`,
 *  com a API toda falsificada por `page.route`. Nao sobem o backend Python
 *  nem tocam nos projetos do cliente: o teste tem de poder rodar numa
 *  maquina sem ffmpeg, sem modelo de transcricao e sem chave de IA.
 */
const PORTA = 4178;

export default defineConfig({
  testDir: "./e2e",
  timeout: 45_000,
  expect: { timeout: 10_000 },
  fullyParallel: false,
  workers: 1,
  forbidOnly: !!process.env.CI,
  retries: 0,
  reporter: [["list"]],
  use: {
    baseURL: `http://localhost:${PORTA}`,
    trace: "retain-on-failure",
  },
  projects: [
    { name: "chromium", use: { ...devices["Desktop Chrome"] } },
  ],
  webServer: {
    command: `npm run build && npx vite preview --port ${PORTA} --strictPort`,
    url: `http://localhost:${PORTA}`,
    reuseExistingServer: !process.env.CI,
    timeout: 240_000,
  },
});
