import { expect, test } from "@playwright/test";
import { PID, montarApiFalsa, projetoFalso } from "./apoio.js";

/**
 * Posição livre de tudo: arrastar o @ e um ícone para onde quiser, girar,
 * redimensionar, mover com as setas e desfazer — e o project.json que o
 * PATCH leva ao backend tem de conter exatamente o que a tela mostra, em
 * coordenadas normalizadas (0 a 1). É o mesmo número que o render usa.
 */

async function abrir(page, extra = {}) {
  const projeto = projetoFalso({
    marca: { ativa: true, arroba: "@leticiamatiasadv_", pos: "sup-esq", tamanho: 34, opacidade: 0.78,
      estilo: "pilula", cor: "FFFFFF", cor_fundo: "000000", fonte: "Montserrat ExtraBold", sublinha: "", logo: null,
      x: 0.2, y: 0.12 },
    elementos: [{ id: "e1", icone: "gavel", t0: 0.0, t1: 6.0, x: 0.78, y: 0.22, cor: "FFE600", tamanho: 180,
      entrada: "pop", transicao: 0.25, opacidade: 1 }],
    ...extra,
  });
  const patches = [];
  await montarApiFalsa(page, { projeto });
  // depois da api falsa: a rota registrada por ultimo e a que vale
  await page.route(`**/api/projetos/${PID}/rosto`, (r) => r.fulfill({ status: 200, contentType: "application/json",
    body: JSON.stringify({ pronto: true, trilha: { amostras_por_s: 5, caixas: Array.from({ length: 30 }, () => [0.3, 0.3, 0.4, 0.28]) } }) }));
  await page.route(`**/api/projetos/${PID}`, async (r) => {
    if (r.request().method() === "PATCH") {
      patches.push(r.request().postDataJSON());
      return r.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ ...projeto, ...patches.at(-1) }) });
    }
    return r.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(projeto) });
  });
  await page.goto("/");
  await page.getByText("teste", { exact: true }).first().click();
  await expect(page.locator("video")).toBeVisible();
  return { patches };
}

const palco = async (page) => page.locator("video").first().boundingBox();

test("arrastar o @ para o meio à direita grava x,y normalizados", async ({ page }) => {
  const { patches } = await abrir(page);
  const marca = page.locator('[data-camada="@"]');
  await expect(marca).toBeVisible();
  const v = await palco(page);
  const b = await marca.boundingBox();
  await page.mouse.move(b.x + b.width / 2, b.y + b.height / 2);
  await page.mouse.down();
  // alvo: x = 0.75, y = 0.5 do quadro (Alt desliga o ímã para o número sair exato)
  await page.keyboard.down("Alt");
  await page.mouse.move(v.x + v.width * 0.75, v.y + v.height * 0.5, { steps: 12 });
  await page.mouse.up();
  await page.keyboard.up("Alt");
  await page.waitForTimeout(900);     // o App salva com espera de 700 ms
  const ultimo = patches.at(-1);
  expect(ultimo.marca.x).toBeGreaterThan(0.72);
  expect(ultimo.marca.x).toBeLessThan(0.78);
  expect(ultimo.marca.y).toBeGreaterThan(0.47);
  expect(ultimo.marca.y).toBeLessThan(0.53);
  expect(ultimo.marca.travado).toBe(true);        // mexeu à mão: fica travado
  // o painel de propriedades mostra o mesmo número
  await expect(page.locator('[data-painel="propriedades"]')).toBeVisible();
});

test("girar e redimensionar um ícone pelas alças, setas do teclado e desfazer", async ({ page }) => {
  const { patches } = await abrir(page);
  const el = page.locator('[data-camada="gavel"]');
  await expect(el).toBeVisible();
  await el.click();
  const painel = page.locator('[data-painel="propriedades"]');
  await expect(painel).toBeVisible();
  // rotação pelo campo numérico
  const rot = painel.getByLabel("rotação", { exact: true });
  await rot.fill("30");
  await rot.press("Tab");
  await page.waitForTimeout(900);
  expect(patches.at(-1).elementos[0].rot).toBe(30);
  // redimensionar: alça sudeste para fora
  const b = await el.boundingBox();
  const alca = el.locator("span.cursor-nwse-resize").last();
  const ab = await alca.boundingBox();
  await page.mouse.move(ab.x + ab.width / 2, ab.y + ab.height / 2);
  await page.mouse.down();
  await page.mouse.move(ab.x + 40, ab.y + 40, { steps: 8 });
  await page.mouse.up();
  await page.waitForTimeout(900);
  const tam = patches.at(-1).elementos[0].tamanho;
  expect(tam).toBeGreaterThan(180);
  // setas: 10 px para a direita com Shift
  const xAntes = patches.at(-1).elementos[0].x;
  // o Tab deixou o foco no campo seguinte; setas so valem fora de campo de texto
  await page.evaluate(() => document.activeElement?.blur());
  await page.keyboard.press("Shift+ArrowRight");
  await page.waitForTimeout(900);
  const xDepois = patches.at(-1).elementos[0].x;
  expect(xDepois).toBeGreaterThan(xAntes);
  // desfazer volta o passo
  await page.keyboard.press("Control+z");
  await page.waitForTimeout(900);
  expect(patches.at(-1).elementos[0].x).toBeCloseTo(xAntes, 4);
  void b;
});

test("a trilha de rosto chega à tela e a caixa do rosto pode ser mostrada", async ({ page }) => {
  await abrir(page, { elementos: [] });
  const botao = page.getByTitle("mostrar/esconder a caixa do rosto detectado");
  await expect(botao).toBeVisible();
  await botao.click();
  await expect(page.locator('[data-caixa="rosto"]')).toBeVisible();
});
