import { expect, test } from "@playwright/test";
import { ESTILO_LEGENDA, PALAVRAS, PID, irAteAPrimeiraLegenda, montarApiFalsa, projetoFalso } from "./apoio.js";

/**
 * Gravacao com revisao e a legenda como camada.
 *
 *  1. recarregar a pagina NO MEIO de uma gravacao (dentro dos 700 ms de
 *     espera) nao perde a edicao: a gravacao pendente vai por keepalive e
 *     a pagina reaberta mostra o que foi feito;
 *  2. um PATCH recusado com 409 (alguem gravou no meio) avisa e recarrega o
 *     estado do servidor;
 *  3. a legenda tem caixa de transformacao: arrastar muda y_pct/desloc, e
 *     puxar a alca muda o tamanho da letra -- os mesmos campos do ASS.
 *
 * A API falsa aqui tem ESTADO: o PATCH funde no projeto guardado e o GET
 * devolve o guardado, como o backend.
 */

const ELEMENTO = { id: "e1", icone: "gavel", t0: 0.0, t1: 6.0, x: 0.78, y: 0.22, cor: "FFE600", tamanho: 180,
                   entrada: "pop", transicao: 0.25, opacidade: 1 };

function fundir(dst, src) {
  for (const [k, v] of Object.entries(src)) {
    if (v && typeof v === "object" && !Array.isArray(v) && dst[k] && typeof dst[k] === "object" && !Array.isArray(dst[k])
        && Object.keys(v).length) fundir(dst[k], v);
    else dst[k] = v;
  }
}

async function abrirComEstado(page, extra = {}, opcoes = {}) {
  const estado = { projeto: projetoFalso({ revisao: 3, elementos: [ELEMENTO], ...extra }), patches: [], recusar: 0 };
  await montarApiFalsa(page, { projeto: estado.projeto, ...opcoes });
  await page.route(`**/api/projetos/${PID}`, async (r) => {
    if (r.request().method() === "PATCH") {
      const corpo = r.request().postDataJSON();
      estado.patches.push(corpo);
      if (estado.recusar > 0) {
        estado.recusar -= 1;
        return r.fulfill({ status: 409, contentType: "application/json", body: JSON.stringify({ detail: {
          motivo: "revisao_antiga", revisao_enviada: corpo.revisao, revisao_gravada: estado.projeto.revisao,
          mensagem: "o projeto foi gravado por outra parte" } }) });
      }
      const { revisao, ...resto } = corpo;
      void revisao;
      fundir(estado.projeto, resto);
      estado.projeto.revisao += 1;
      return r.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(estado.projeto) });
    }
    return r.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(estado.projeto) });
  });
  await page.goto("/");
  await page.getByText("teste", { exact: true }).first().click();
  await expect(page.locator("video")).toBeVisible();
  return estado;
}

const palco = async (page) => page.locator("video").first().boundingBox();

async function arrastarPara(page, seletor, fx, fy) {
  const v = await palco(page);
  const b = await page.locator(seletor).boundingBox();
  await page.mouse.move(b.x + b.width / 2, b.y + b.height / 2);
  await page.mouse.down();
  await page.keyboard.down("Alt");
  await page.mouse.move(v.x + v.width * fx, v.y + v.height * fy, { steps: 10 });
  await page.mouse.up();
  await page.keyboard.up("Alt");
}

test("recarregar a página no meio de uma gravação não perde a edição", async ({ page }) => {
  const estado = await abrirComEstado(page);
  await arrastarPara(page, '[data-camada="gavel"]', 0.3, 0.6);
  // sem esperar os 700 ms: recarrega JA
  await page.reload();
  await page.getByText("teste", { exact: true }).first().click();
  await expect(page.locator("video")).toBeVisible();
  // a gravacao pendente foi por keepalive e o GET devolve o projeto com ela
  expect(estado.patches.length).toBeGreaterThan(0);
  const x = estado.projeto.elementos[0].x;
  expect(x).toBeGreaterThan(0.27);
  expect(x).toBeLessThan(0.33);
  expect(estado.projeto.elementos[0].travado).toBe(true);
  // e a tela reaberta mostra o icone la (centro da caixa ~ 0.3 da largura)
  const v = await palco(page);
  const b = await page.locator('[data-camada="gavel"]').boundingBox();
  expect((b.x + b.width / 2 - v.x) / v.width).toBeGreaterThan(0.25);
  expect((b.x + b.width / 2 - v.x) / v.width).toBeLessThan(0.35);
});

test("a gravação leva a versão e, recusada com 409, a tela avisa e recarrega", async ({ page }) => {
  const estado = await abrirComEstado(page);
  // o "servidor" ja esta numa revisao mais nova com o icone em outro lugar
  estado.projeto.revisao = 9;
  estado.projeto.elementos[0].x = 0.15;
  estado.recusar = 1;
  await arrastarPara(page, '[data-camada="gavel"]', 0.6, 0.6);
  await page.waitForTimeout(1200);
  expect(estado.patches.at(-1).revisao).toBe(3);                 // mandou a revisao que conhecia
  await expect(page.getByText(/recarregando o estado atual/)).toBeVisible();
  // o estado do servidor venceu: o icone esta em x=0.15
  const v = await palco(page);
  const b = await page.locator('[data-camada="gavel"]').boundingBox();
  expect((b.x + b.width / 2 - v.x) / v.width).toBeLessThan(0.22);
  // a proxima gravacao vai com a revisao nova
  await page.keyboard.press("ArrowRight");
  await page.locator('[data-camada="gavel"]').click();
  await page.keyboard.press("Shift+ArrowRight");
  await page.waitForTimeout(1000);
  expect(estado.patches.at(-1).revisao).toBe(9);
});

test("a legenda tem caixa de transformação: mover e redimensionar vão para os campos do ASS", async ({ page }) => {
  const estado = await abrirComEstado(page,
    { legenda: { estilo: ESTILO_LEGENDA.id, ajustes: {}, ativa: true }, etapas: { proxy: true, transcricao: true, galeria: false, render: false } },
    { estilos: [ESTILO_LEGENDA], palavras: PALAVRAS });
  // a caixa so existe quando ha um bloco de legenda no instante: entra na
  // primeira fala (0,2 s em diante)
  await irAteAPrimeiraLegenda(page);
  const leg = page.locator('[data-camada="legenda"]');
  await expect(leg).toBeVisible();
  const v = await palco(page);
  // 1. redimensionar pela alca de CIMA (a base do bloco, que e o y_pct do
  //    ASS, fica onde esta): a letra cresce. Antes de mover, porque mover a
  //    mao TRAVA a camada e as alcas somem.
  await leg.click();
  const alca = leg.locator("span.cursor-ns-resize").first();
  await expect(alca).toBeVisible();
  const ab = await alca.boundingBox();
  await page.mouse.move(ab.x + ab.width / 2, ab.y + ab.height / 2);
  await page.mouse.down();
  await page.mouse.move(ab.x + ab.width / 2, ab.y + ab.height / 2 - 25, { steps: 6 });
  await page.mouse.up();
  await page.waitForTimeout(1000);
  expect(estado.projeto.legenda.ajustes.tamanho).toBeGreaterThan(ESTILO_LEGENDA.params.tamanho);
  expect(estado.projeto.legenda.ajustes.y_pct ?? 73).toBeCloseTo(73, 0);
  // 2. mover 10% para baixo e 3% para a direita
  const b = await leg.boundingBox();
  await page.mouse.move(b.x + b.width / 2, b.y + b.height / 2);
  await page.mouse.down();
  await page.keyboard.down("Alt");
  await page.mouse.move(b.x + b.width / 2 + v.width * 0.03, b.y + b.height / 2 + v.height * 0.10, { steps: 8 });
  await page.mouse.up();
  await page.keyboard.up("Alt");
  await page.waitForTimeout(1000);
  const aj = estado.projeto.legenda.ajustes;
  expect(aj.y_pct).toBeGreaterThan(80);
  expect(aj.y_pct).toBeLessThan(86);
  expect(aj.desloc_x_pct).toBeGreaterThan(2);
  expect(aj.desloc_x_pct).toBeLessThanOrEqual(6.3);
  expect(aj.travado).toBe(true);
  // sem alca de girar: o ASS nao gira
  await expect(leg.locator('[title^="girar"]')).toHaveCount(0);
});
