import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const AQUI = path.dirname(fileURLToPath(import.meta.url));
const PROXY = fs.readFileSync(path.join(AQUI, "proxy-teste.mp4"));

export const PID = "20260101-000000-e2e";

/** O projeto como o backend devolve, com o proxy JA pronto -- e esse o
 *  estado em que a pessoa abre o chat para pedir uma edicao. */
export function projetoFalso(extra = {}) {
  return {
    id: PID,
    nome: "teste",
    criado_em: "2026-01-01T00:00:00",
    atualizado_em: "2026-01-01T00:00:00",
    video: {
      arquivo: "teste.mp4", duracao: 6.0, largura: 128, altura: 224,
      fps: 25.0, rotacao: 0, codec: "h264", tem_audio: false,
      audio_inicio: 0.0, hdr: false, tamanho_mb: 0.03,
    },
    formato: "9:16",
    etapas: { proxy: true, transcricao: false, galeria: false, render: false },
    proxy: { arquivo: "preview.mp4", segundos: 0.03, largura: 128, altura: 224, tamanho_mb: 0.03 },
    legenda: { estilo: null, ajustes: {}, ativa: true },
    marca: { ativa: false, arroba: "", pos: "sup-esq", tamanho: 34, opacidade: 0.78,
             estilo: "pilula", cor: "FFFFFF", cor_fundo: "000000",
             fonte: "Montserrat ExtraBold", sublinha: "", logo: null, x: null, y: null },
    auto: { remover_silencios: true, silencio_limiar: -32, silencio_minimo: 0.8,
            silencio_margem: 0.15, normalizar: true, reduzir_ruido: false,
            melhorar_voz: false, zoom_dinamico: false, zoom_intensidade: 1.06,
            cortar_pontas: false },
    cortes: [],
    preview: { qualidade: "equilibrada" },
    // `modo: "nenhum"` de proposito: sem recorte o preview e o <video> puro,
    // entao o teste olha direto para o elemento de video e nao depende do
    // modelo de segmentacao, que nao existe no ambiente de teste.
    fundo: { modo: "nenhum", cor: "101014", arquivo: null, desfoque_real: 26,
             escala: 1, pos_x: 0, pos_y: 0, profundidade: 6, color_match: 0.45,
             sombra: 0.4, borda: 2, contencao: 0.55 },
    cenas: [],
    elementos: [],
    render: { qualidade: "alta", fps: null, hardware: "auto" },
    ...extra,
  };
}

/** Monta um corpo SSE igual ao que as rotas de stream do backend emitem. */
export function sse(eventos) {
  return eventos.map((e) => `data: ${JSON.stringify(e)}\n\n`).join("");
}

/**
 * Falsifica a API inteira.
 */
export async function montarApiFalsa(page, opcoes = {}) {
  const projeto = opcoes.projeto || projetoFalso();
  // `proxyPronto: false` reproduz a abertura de um video recem-importado:
  // o projeto chega SEM proxy, e o <video> so nasce quando o POST /proxy
  // volta. E nesse intervalo que `abrir` semeia o historico.
  const comecaSemProxy = opcoes.proxyPronto === false;
  const projetoSemProxy = () => {
    const p = JSON.parse(JSON.stringify(projeto));
    p.etapas = { ...p.etapas, proxy: false };
    delete p.proxy;
    return p;
  };

  let proxyPedidoEm = null;
  await page.route("**/api/**", async (rota) => {
    const req = rota.request();
    const url = new URL(req.url());
    const rota_ = url.pathname;
    const json = (corpo, status = 200) =>
      rota.fulfill({ status, contentType: "application/json",
                     body: JSON.stringify(corpo) });

    // o proxy: o arquivo de verdade, para o <video> ter quadro e currentTime
    if (rota_.endsWith("/midia/proxy")) {
      const faixa = req.headers()["range"];
      if (faixa) {
        const m = /bytes=(\d+)-(\d*)/.exec(faixa);
        const ini = Number(m[1]);
        const fim = m[2] ? Number(m[2]) : PROXY.length - 1;
        return rota.fulfill({
          status: 206,
          headers: {
            "content-type": "video/mp4",
            "accept-ranges": "bytes",
            "content-range": `bytes ${ini}-${fim}/${PROXY.length}`,
          },
          body: PROXY.subarray(ini, fim + 1),
        });
      }
      return rota.fulfill({
        status: 200,
        headers: { "content-type": "video/mp4", "accept-ranges": "bytes" },
        body: PROXY,
      });
    }

    if (rota_ === "/api/saude") {
      return json({ ok: true, ffmpeg: "ffmpeg de teste", python: "3.12",
                    projetos: true, encoder: "libx264 (CPU)" });
    }
    if (rota_ === "/api/capacidades") return json({ formatos: [] });
    // `tem_chave: true` evita que a janela de configuracao abra sozinha e
    // roube o foco do campo do chat
    if (rota_ === "/api/config") return json({ tem_chave: true, disfarce: "sk-...ok" });
    if (rota_ === "/api/licenca") return json({ ativa: true });
    if (rota_ === "/api/estilos") return json(opcoes.estilos || []);
    if (rota_ === "/api/presets") return json([]);
    if (rota_ === "/api/elementos") return json({ categorias: [] });

    if (rota_ === "/api/projetos") {
      return json([{ id: projeto.id, nome: projeto.nome, criado_em: projeto.criado_em,
                     atualizado_em: projeto.atualizado_em, video: projeto.video,
                     etapas: projeto.etapas }]);
    }
    // o GET do projeto vem SEM proxy quando `proxyPronto: false`; o POST
    // /proxy e que devolve o projeto completo, como faz o backend
    if (rota_ === `/api/projetos/${PID}/proxy`) {
      // uma pausa curta para a janela "sem proxy ainda" existir de verdade
      await new Promise((r) => setTimeout(r, 300));
      return json(projeto);
    }
    // contrato novo (rodada da importacao, 12/10/2026): a tela pede a copia
    // de edicao como TAREFA e acompanha; quando termina, rele o projeto
    if (rota_ === `/api/projetos/${PID}/proxy/tarefa`) {
      proxyPedidoEm = proxyPedidoEm ?? Date.now();
      return json({ id: "proxy-teste", tipo: "proxy", estado: "rodando", progresso: 0, etapas: [] });
    }
    if (rota_ === "/api/tarefas/proxy-teste") {
      const pronto = proxyPedidoEm !== null && Date.now() - proxyPedidoEm >= 300;
      return json(pronto
        ? { id: "proxy-teste", tipo: "proxy", estado: "ok", progresso: 1, resultado: projeto, etapas: [] }
        : { id: "proxy-teste", tipo: "proxy", estado: "rodando", progresso: 0.5, pronto_ate: 0, etapas: [] });
    }
    if (rota_ === `/api/projetos/${PID}`) {
      if (req.method() === "PATCH") return json(projeto);
      const proxyFeito = proxyPedidoEm !== null && Date.now() - proxyPedidoEm >= 300;
      return json(comecaSemProxy && !proxyFeito ? projetoSemProxy() : projeto);
    }
    if (rota_ === `/api/projetos/${PID}/transcricao`) {
      return json({ words: opcoes.palavras || [] });
    }
    if (rota_ === `/api/projetos/${PID}/versoes`) return json([]);
    return json({});
  });
}

/** Estilo real do catalogo: presets/legendas/01-reels-impacto.json */
export const ESTILO_LEGENDA = {
  id: "01-reels-impacto",
  nome: "REELS IMPACTO",
  descricao: "Fonte pesada, palavra ativa em VERMELHO.",
  arquivo: "01-reels-impacto.json",
  padrao: false,
  params: {
    fonte: "Montserrat ExtraBold", tamanho: 82, y_pct: 73.0, max_palavras: 4,
    cor: "FFFFFF", cor_destaque: "FF2B2B", contorno_px: 6, sombra_px: 2,
    caixa: false, caixa_cor: "000000", caixa_opacidade: 0,
    animacao: "escala", intensidade: 114, maiusculas: true, espacamento: 0,
    alinhamento: 2, margem_lateral_pct: 6.3, destaque_chave: true,
    pop_ms: 100, nome: "REELS IMPACTO", id: "01-reels-impacto",
  },
};

/** 12 palavras em 3 blocos de 4 (o `max_palavras` do preset), cobrindo o
 *  video de 6 s de ponta a ponta. A primeira frase e a da queixa da
 *  cliente: "legenda travada em 'Oi pessoal'". */
export const PALAVRAS = [
  { text: "Oi", start: 0.20, end: 0.60 },
  { text: "pessoal", start: 0.62, end: 1.10 },
  { text: "tudo", start: 1.20, end: 1.50 },
  { text: "bem", start: 1.52, end: 1.90 },

  { text: "hoje", start: 2.05, end: 2.40 },
  { text: "eu", start: 2.42, end: 2.60 },
  { text: "vou", start: 2.62, end: 2.90 },
  { text: "mostrar", start: 2.92, end: 3.45 },

  { text: "uma", start: 3.60, end: 3.90 },
  { text: "coisa", start: 3.92, end: 4.40 },
  { text: "muito", start: 4.50, end: 4.90 },
  { text: "importante", start: 4.92, end: 5.60 },
];

export const BLOCOS = [
  "Oi pessoal tudo bem",
  "hoje eu vou mostrar",
  "uma coisa muito importante",
];

/** Texto e cor da legenda ao vivo desenhada sobre o video.
 *
 *  A legenda e a unica DIV do palco que tem <span> com texto: a caixa de
 *  selecao so ganha spans quando esta selecionada, e a marca esta off. */
export function legendaNaTela(page) {
  return page.evaluate(() => {
    const v = document.querySelector("video");
    if (!v) return null;
    for (const el of v.parentElement.children) {
      if (el.tagName !== "DIV" || !el.querySelector("span")) continue;
      const texto = el.textContent.trim();
      if (texto) return { texto, cor: getComputedStyle(el).color };
    }
    return null;
  });
}

/** Leva o cabecote para dentro do primeiro bloco de legenda.
 *
 *  No quadro zero nao existe legenda nenhuma: a primeira palavra so comeca
 *  em 0,20 s, e `blocoEm` nao devolve bloco antes disso. */
export async function irAteAPrimeiraLegenda(page) {
  const play = page.getByTitle("Reproduzir (Espaço)");
  await play.click();
  await page.waitForFunction(() => {
    const v = document.querySelector("video");
    return v && v.currentTime > 0.45;
  });
  await play.click();
  await page.waitForFunction(() => document.querySelector("video").paused);
}

/** Estado visivel do preview, do jeito que a pessoa ve. */
export async function estadoDoPreview(page) {
  return page.evaluate(() => {
    const v = document.querySelector("video");
    if (!v) {
      return { temVideo: false, editorAberto: !document.body.innerText
        .includes("Importe um vídeo pela barra da esquerda") };
    }
    const r = v.getBoundingClientRect();
    const e = getComputedStyle(v);
    return {
      temVideo: true,
      visivel: r.width > 0 && r.height > 0 && e.opacity !== "0"
        && e.visibility !== "hidden" && e.display !== "none",
      posicao: v.currentTime,
      pausado: v.paused,
      src: v.getAttribute("src"),
      prontidao: v.readyState,
      editorAberto: !document.body.innerText
        .includes("Importe um vídeo pela barra da esquerda"),
    };
  });
}
