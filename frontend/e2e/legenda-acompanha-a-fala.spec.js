import { expect, test } from "@playwright/test";
import {
  BLOCOS, ESTILO_LEGENDA, PALAVRAS, irAteAPrimeiraLegenda, legendaNaTela,
  montarApiFalsa, projetoFalso,
} from "./apoio.js";

/**
 * A outra metade do sintoma relatado pela cliente: "legenda travada em
 * 'Oi pessoal', nao avanca".
 *
 * Causa no front (ver Preview.jsx): o <video> so nasce quando o proxy fica
 * pronto, DEPOIS do Preview montar. Os efeitos do relogio liam
 * `video.current` com dependencias que sao so setters estaveis -- rodavam
 * uma vez com `null` e nunca mais. O video tocava e `tempoAtual` ficava
 * preso em 0, entao a legenda ficava parada no primeiro bloco.
 *
 * Este teste NAO olha `tempoAtual`: toca o video e mede o TEXTO na tela ao
 * longo do tempo, que e o que a cliente ve.
 */
test("a legenda acompanha a fala do comeco ao fim", async ({ page }) => {
  // `proxyPronto: false` de proposito: e assim que o defeito aparecia, com
  // o <video> entrando depois que o Preview ja montou
  await montarApiFalsa(page, {
    proxyPronto: false,
    estilos: [ESTILO_LEGENDA],
    palavras: PALAVRAS,
    projeto: projetoFalso({
      legenda: { estilo: ESTILO_LEGENDA.id, ajustes: {}, ativa: true },
    }),
  });
  await page.goto("/");
  await page.getByRole("button", { name: /^teste/ }).click();

  await expect(page.locator("video")).toBeVisible();
  await page.waitForFunction(() => {
    const v = document.querySelector("video");
    return v && v.readyState >= 2;
  });

  // dentro do primeiro bloco a legenda ja esta na tela
  await irAteAPrimeiraLegenda(page);
  await expect
    .poll(async () => (await legendaNaTela(page))?.texto)
    .toBe(BLOCOS[0]);

  await page.evaluate(() => { document.querySelector("video").currentTime = 0; });
  await page.getByTitle("Reproduzir (Espaço)").click();

  // amostra o TEXTO na tela junto com o tempo do proprio <video>
  const amostras = await page.evaluate(async () => {
    const ler = () => {
      const v = document.querySelector("video");
      if (!v) return "";
      for (const el of v.parentElement.children) {
        if (el.tagName !== "DIV" || !el.querySelector("span")) continue;
        const t = el.textContent.trim();
        if (t) return t;
      }
      return "";
    };
    const v = document.querySelector("video");
    const out = [];
    const limite = performance.now() + 12000;
    while (performance.now() < limite) {
      out.push({ t: +v.currentTime.toFixed(2), legenda: ler() });
      if (v.currentTime >= 5.7) break;
      await new Promise((r) => setTimeout(r, 120));
    }
    return out;
  });

  // chegou mesmo ao fim do video
  expect(amostras[amostras.length - 1].t,
    "o video nao avancou ate o fim").toBeGreaterThan(5.0);

  // 1. a legenda nao ficou travada, e passou pelos tres blocos NA ORDEM.
  //    Os vazios sao as frestas entre blocos (o bloco 1 acaba em 1,90 e o
  //    2 comeca em 2,05) e o trecho antes da primeira palavra.
  const sequencia = amostras.map((a) => a.legenda)
    .filter((x) => x !== "")
    .filter((x, i, a) => x !== a[i - 1]);
  expect(sequencia, "a legenda nao percorreu os tres blocos em ordem")
    .toEqual(BLOCOS);

  // 2. em cada instante, a legenda na tela e a da palavra que esta sendo
  //    dita. A folga de 0,35 s existe porque o relogio vem de `timeupdate`,
  //    que dispara umas 4 vezes por segundo.
  let conferidas = 0;
  let vazias = 0;
  for (const { t, legenda } of amostras) {
    const candidatas = PALAVRAS.filter(
      (w) => t >= w.start - 0.35 && t <= w.end + 0.35);
    if (!candidatas.length) continue;
    if (legenda === "") { vazias += 1; continue; }
    expect(candidatas.some((w) => legenda.includes(w.text)),
      `em ${t}s a tela mostrava "${legenda}", e a fala era `
      + `"${candidatas.map((w) => w.text).join("/")}"`).toBe(true);
    conferidas += 1;
  }
  expect(conferidas,
    "nenhuma amostra caiu sobre uma palavra").toBeGreaterThan(20);
  expect(vazias,
    "a legenda sumiu em cima da fala, nao so nas frestas").toBeLessThan(4);

  // eslint-disable-next-line no-console
  console.log("legenda medida:",
    JSON.stringify(amostras.filter((_, i) => i % 4 === 0)));
});

/**
 * Projeto INTEIRO vindo da IA substitui; patch funde.
 *
 * Guarda a diferenca entre `aplicarProjeto` e `mudar` no caminho do chat.
 * Com `funde`, uma chave que a IA TIROU de um objeto aninhado sobrevive --
 * aqui, a pessoa pede para voltar a cor padrao da legenda e o verde fica
 * na tela.
 */
test("projeto inteiro da IA substitui, nao funde: chave tirada some", async ({ page }) => {
  const comVerde = projetoFalso({
    legenda: { estilo: ESTILO_LEGENDA.id,
               ajustes: { cor: "00FF00", tamanho: 90 }, ativa: true },
  });
  // o que o backend devolve depois de "tira a cor da legenda": o mesmo
  // projeto SEM a chave `cor` dentro de `ajustes`
  const semVerde = projetoFalso({
    legenda: { estilo: ESTILO_LEGENDA.id, ajustes: { tamanho: 90 }, ativa: true },
  });

  await montarApiFalsa(page, {
    estilos: [ESTILO_LEGENDA],
    palavras: PALAVRAS,
    projeto: comVerde,
    respostaChat: [
      { tipo: "texto", delta: "Tirei a cor, voltou ao padrão." },
      { tipo: "fim", uso: { acoes: 1, tokens_entrada: 9, tokens_saida: 4 },
        projeto: semVerde },
    ],
  });
  await page.goto("/");
  await page.getByRole("button", { name: /^teste/ }).click();
  await expect(page.locator("video")).toBeVisible();
  await page.waitForFunction(() => {
    const v = document.querySelector("video");
    return v && v.readyState >= 2;
  });

  await irAteAPrimeiraLegenda(page);
  await expect.poll(async () => (await legendaNaTela(page))?.cor)
    .toBe("rgb(0, 255, 0)");

  await page.getByRole("button", { name: "Chat IA" }).click();
  await page.getByPlaceholder("o que você quer mudar no vídeo?").click();
  await page.keyboard.type("tira a cor da legenda", { delay: 5 });
  const resposta = page.waitForResponse(
    (r) => r.url().includes("/chat") && r.request().method() === "POST");
  await page.keyboard.press("Enter");
  await resposta;

  // FFFFFF do preset: o verde dos ajustes antigos nao pode ter sobrevivido
  await expect.poll(async () => (await legendaNaTela(page))?.cor,
    { message: "o ajuste de cor que a IA removeu continuou na tela" })
    .toBe("rgb(255, 255, 255)");
});
