import { expect, test } from "@playwright/test";
import { estadoDoPreview, montarApiFalsa } from "./apoio.js";

/**
 * O MESMO sintoma (preview preto, video sumido) por outro caminho.
 *
 * `abrir()` semeia o historico com o projeto como ele chega do servidor --
 * e, num video recem-importado, isso e ANTES do proxy existir: a posicao 0
 * da pilha guarda `etapas.proxy === false` e nenhuma chave `proxy`.
 * Desfazer ate o fundo da pilha restaurava esse estado, `urlVideo` virava
 * null e o <video> saia do DOM.
 *
 * O conserto nao foi semear a pilha mais tarde: o que o servidor calcula
 * (video, etapas, proxy) simplesmente nao volta no tempo junto com a
 * edicao. Por isso o teste desfaz MAIS vezes do que a pilha tem.
 */
test("Ctrl+Z repetido ate o fundo da pilha nao apaga o preview", async ({ page }) => {
  await montarApiFalsa(page, { proxyPronto: false });
  await page.goto("/");
  await page.getByText("teste", { exact: true }).first().click();

  // enquanto o proxy nao volta nao existe <video>: e esta a janela em que
  // o historico e semeado
  await expect(page.getByText("Preparando o vídeo…", { exact: true })).toBeVisible();
  // (o <video> pode ja ter entrado entre a frase e esta linha: o proxy falso
  // volta na hora; o que importa e o que vem depois do desfazer)

  const video = page.locator("video");
  await expect(video).toBeVisible();
  await page.waitForFunction(() => {
    const v = document.querySelector("video");
    return v && v.readyState >= 2;
  });
  const antes = await estadoDoPreview(page);
  expect(antes.temVideo).toBe(true);

  // uma edicao de verdade, para a pilha ter um passo alem da semente:
  // leva o cabecote para frente e divide a timeline
  const play = page.getByTitle("Reproduzir (Espaço)");
  await play.click();
  await page.waitForFunction(() => {
    const v = document.querySelector("video");
    return v && v.currentTime > 0.5;
  });
  await play.click();
  await page.getByTitle("Dividir no cursor (S)").click();
  await expect(page.getByRole("button", { name: "Limpar cortes" })).toBeVisible();

  // desfaz MAIS vezes do que a pilha tem passos
  for (let i = 0; i < 6; i += 1) await page.keyboard.press("Control+z");
  await page.waitForTimeout(400);

  const depois = await estadoDoPreview(page);
  expect(depois.editorAberto, "o editor fechou ao desfazer ate o fundo").toBe(true);
  expect(depois.temVideo, "o <video> saiu do DOM ao desfazer ate o fundo").toBe(true);
  expect(depois.visivel, "o preview ficou preto ao desfazer ate o fundo").toBe(true);
  expect(depois.src, "o <video> recarregou com outra URL").toBe(antes.src);
  await expect(page.getByText("gerando pré-visualização…")).toHaveCount(0);

  // e o desfazer funcionou de verdade: o corte sumiu
  await expect(page.getByRole("button", { name: "Limpar cortes" })).toHaveCount(0);
});
