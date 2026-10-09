import { expect, test } from "@playwright/test";
import { estadoDoPreview, montarApiFalsa, projetoFalso } from "./apoio.js";

/**
 * O defeito: ao usar o chat, o preview ficava PRETO e o video sumia.
 *
 * Duas coisas separadas podiam causar isso e as duas sao cobertas aqui:
 *
 * 1. os atalhos de teclado (Espaco, s, Delete, setas) disparando com o foco
 *    no campo de texto -- um paragrafo comum tem dezenas de espacos;
 * 2. a resposta da IA com o projeto inteiro chegando ao estado como
 *    `undefined`, o que desmontava o editor e tirava o <video> do DOM.
 *
 * A causa de verdade era a (2). A (1) continua testada para nao voltar.
 */

const PARAGRAFO =
  "Remove os silencios do comeco, deixa a legenda bem maior e mais "
  + "chamativa, poe uma seta amarela apontando para o produto por volta "
  + "dos cinco segundos e salva assim mesmo, por favor.";

/** Abre o app, abre o projeto e deixa o video parado numa posicao conhecida. */
async function abrirComVideoParado(page) {
  await montarApiFalsa(page);
  await page.goto("/");

  await page.getByRole("button", { name: /^teste/ }).click();

  const video = page.locator("video");
  await expect(video).toBeVisible();
  await page.waitForFunction(() => {
    const v = document.querySelector("video");
    return v && v.readyState >= 2;
  });

  // toca e pausa pelos BOTOES da interface, para a posicao de parada ser a
  // que o aplicativo conhece, e nao uma escrita por fora
  const play = page.getByTitle("Reproduzir (Espaço)");
  await play.click();
  await page.waitForFunction(() => {
    const v = document.querySelector("video");
    return v && !v.paused && v.currentTime > 0.3;
  });
  await play.click();
  await page.waitForFunction(() => document.querySelector("video").paused);

  return video;
}

test("digitar um paragrafo no chat nao apaga o preview nem move o video", async ({ page }) => {
  await abrirComVideoParado(page);

  await page.getByRole("button", { name: "Chat IA" }).click();
  const campo = page.getByPlaceholder("o que você quer mudar no vídeo?");
  await campo.click();

  const antes = await estadoDoPreview(page);
  expect(antes.temVideo).toBe(true);
  expect(antes.visivel).toBe(true);
  expect(antes.posicao).toBeGreaterThan(0);

  // teclas de verdade, uma a uma, como quem digita
  await page.keyboard.type(PARAGRAFO, { delay: 5 });
  await expect(campo).toHaveValue(PARAGRAFO);

  const aoDigitar = await estadoDoPreview(page);
  expect(aoDigitar.temVideo, "o <video> saiu do DOM enquanto se digitava").toBe(true);
  expect(aoDigitar.visivel, "o preview ficou preto enquanto se digitava").toBe(true);
  expect(aoDigitar.src).toBe(antes.src);
  expect(aoDigitar.prontidao).toBeGreaterThanOrEqual(2);
  // o Espaco do paragrafo nao pode ter virado play/pause
  expect(aoDigitar.pausado, "a barra de espaco disparou o play").toBe(true);
  expect(aoDigitar.posicao,
    "o video mudou de posicao enquanto se digitava").toBeCloseTo(antes.posicao, 3);

  // ENVIAR: aqui a IA responde com o projeto inteiro. Era neste ponto que o
  // editor desmontava e sobrava a area preta.
  const resposta = page.waitForResponse(
    (r) => r.url().includes("/chat") && r.request().method() === "POST");
  await page.keyboard.press("Enter");
  await resposta;
  // o estado do preview e conferido ANTES de procurar a resposta na tela:
  // quando o editor desmonta, a resposta tambem some junto, e o erro que
  // aparecia era "elemento nao encontrado", que nao conta o que quebrou
  await page.waitForTimeout(400);

  const aoEnviar = await estadoDoPreview(page);
  expect(aoEnviar.editorAberto, "o editor fechou sozinho depois da resposta da IA").toBe(true);
  expect(aoEnviar.temVideo, "o <video> saiu do DOM depois da resposta da IA").toBe(true);
  expect(aoEnviar.visivel, "o preview ficou preto depois da resposta da IA").toBe(true);
  expect(aoEnviar.src).toBe(antes.src);
  expect(aoEnviar.posicao,
    "o video voltou do comeco depois da resposta da IA").toBeCloseTo(antes.posicao, 3);

  await expect(page.getByText("Pronto, ajustei o que você pediu.")).toBeVisible();
});

test("com o foco no campo do chat, nenhum atalho de teclado dispara", async ({ page }) => {
  await abrirComVideoParado(page);

  await page.getByRole("button", { name: "Chat IA" }).click();
  const campo = page.getByPlaceholder("o que você quer mudar no vídeo?");
  await campo.click();

  const antes = await estadoDoPreview(page);

  // cada uma destas tem um atalho global: play/pause, dividir, apagar e
  // andar um quadro. Com o foco aqui, nenhuma pode agir sobre o projeto.
  for (const tecla of ["Space", "s", "Delete", "Backspace", "ArrowLeft", "ArrowRight"]) {
    await page.keyboard.press(tecla);
  }

  const depois = await estadoDoPreview(page);
  expect(depois.pausado, "Espaço disparou play/pause").toBe(true);
  expect(depois.posicao, "as setas moveram o cabeçote").toBeCloseTo(antes.posicao, 3);
  expect(depois.temVideo).toBe(true);
  expect(depois.visivel).toBe(true);

  // "s" divide a timeline. O botão "Limpar cortes" só existe quando há
  // corte: se ele apareceu, a tecla vazou do campo para o atalho.
  await expect(page.getByRole("button", { name: "Limpar cortes" }))
    .toHaveCount(0);

  // e as teclas foram para o campo, como manda a regra: Espaço e "s"
  // escreveram, Backspace apagou o "s", Delete no fim do texto não fez nada
  await expect(campo).toHaveValue(" ");
});

test("resposta da IA em PATCH parcial tambem preserva o preview", async ({ page }) => {
  // o outro formato que o backend manda: `acao` com o projeto inteiro
  await montarApiFalsa(page, {
    respostaChat: [
      { tipo: "acao", ferramenta: "ajustar_legenda", resumo: "legenda maior",
        projeto: projetoFalso({ legenda: { estilo: null, ajustes: { tamanho: 90 }, ativa: true } }) },
      { tipo: "fim", uso: { acoes: 1, tokens_entrada: 8, tokens_saida: 4 } },
    ],
  });
  await page.goto("/");
  await page.getByRole("button", { name: /^teste/ }).click();
  await expect(page.locator("video")).toBeVisible();
  await page.waitForFunction(() => {
    const v = document.querySelector("video");
    return v && v.readyState >= 2;
  });

  await page.getByRole("button", { name: "Chat IA" }).click();
  const campo = page.getByPlaceholder("o que você quer mudar no vídeo?");
  await campo.click();
  await page.keyboard.type("deixa a legenda maior", { delay: 5 });
  const resposta = page.waitForResponse(
    (r) => r.url().includes("/chat") && r.request().method() === "POST");
  await page.keyboard.press("Enter");
  await resposta;
  await page.waitForTimeout(400);

  const depois = await estadoDoPreview(page);
  expect(depois.editorAberto, "o editor fechou sozinho na ação da IA").toBe(true);
  expect(depois.temVideo, "o <video> saiu do DOM na ação da IA").toBe(true);
  expect(depois.visivel, "o preview ficou preto na ação da IA").toBe(true);

  await expect(page.getByText("legenda maior", { exact: true })).toBeVisible();
});
