import { useEffect, useRef, useState } from "react";
import {
  cenaEm, cobrir, ganhoColorMatch, mediaCor, parametrosSombra, sigmaDesfoque,
} from "../composicao.js";
import { encaixar, modoDe } from "../layout.js";
import { carregarSegmentador, decidirRecorte, delegadoEmUso, explicarFalha,
  FRASE_SEM_PESSOA, QUADROS_DECISAO, segmentarQuadro } from "../segmentacao.js";

/** Compositor do preview.
 *
 *  Desenha, nesta ordem (a MESMA de grafo.montar no render):
 *    fundo (cor | desfoque | imagem/video | cenario)
 *      -> camadas "fundo" (camadasAtras com profundidade "fundo")
 *        -> cena do trecho
 *          -> camadas "atras" (titulo atras da cabeca, por exemplo)
 *            -> sombra de contato
 *              -> pessoa recortada, com color match.
 *  As camadas "frente", a legenda e o @ continuam em HTML no Preview, por
 *  cima deste canvas.
 *
 *  O <video> continua tocando o tempo todo e serve so de textura: trocar
 *  fundo, cor ou cena nao pausa nem recarrega nada, que e o requisito.
 *
 *  `camadasAtras` chega PRONTA do Preview (frontend/src/profundidade.js,
 *  prepararCamadasAtras): lista de baixo para cima com
 *  { id, profundidade, tipo: "imagem"|"video", src | elemento, x, y, w, h,
 *    rot, opacidade, escalaAnim, pivo?, t0, desfoque, revelado, encaixe }
 *  em fracoes da tela. Quando ha alguma, o recorte precisa estar ligado
 *  (`ativo`), mesmo sem fundo trocado -- quem decide e precisaRecorte().
 *
 *  Quando nao ha fundo, cena nem camada atras, o canvas nem entra em cena
 *  -- o <video> aparece direto, sem custo de segmentacao.
 */
export default function Palco({ video, fundo, cenas, camadasAtras, divisao, largura,
  altura, ativo, aoEstado, aoPrimeiroQuadro, zoom }) {
  // zoom do instante (zoom.js: global, por trecho, alternado nos cortes):
  // no render o zoompan vale para a pessoa E para o alfa (grafo.py), entao
  // aqui a pessoa recortada e a base "nenhum" recebem a MESMA conta. Antes
  // o canvas ignorava o zoom e o preview com cenario nao batia com o MP4.
  const zoomRef = useRef(null);
  useEffect(() => { zoomRef.current = zoom || null; });
  const tela = useRef(null);
  const mascara = useRef(null);
  const auxFundo = useRef(null);
  const auxPessoa = useRef(null);
  // Em vez de um cache de muitos quadros: guardar SO o ultimo.
  //
  // Tocando, todo quadro e novo -- o cache nunca acertava e ainda alocava um
  // canvas por quadro (240 entradas de 256x256 = ~63 MB, mais a pressao de
  // coleta de lixo a 30 por segundo). Parado, que e quando o usuario mexe nos
  // controles, basta lembrar do quadro atual para nao re-segmentar a 60 Hz.
  const ultimoT = useRef(-1);
  const ganhoCM = useRef(null);
  const ganhoEm = useRef(0);
  const seg = useRef(null);
  const midias = useRef(new Map());
  const [erro, setErro] = useState(null);
  const pintou = useRef(false);
  // As camadas mudam a cada quadro (animacao); ficam num ref para o laco de
  // desenho ler a versao atual sem reiniciar o requestAnimationFrame.
  const camadasRef = useRef([]);
  useEffect(() => { camadasRef.current = camadasAtras || []; });
  // tela dividida do instante (divisao.js): {altura, oy, hb, cor}
  const divisaoRef = useRef(null);
  useEffect(() => { divisaoRef.current = divisao || null; });

  // carrega o modelo so quando alguem liga o recorte
  useEffect(() => {
    if (!ativo) return;
    let vivo = true;
    aoEstado?.({ carregando: true, erro: null });
    carregarSegmentador()
      .then((s) => {
        if (!vivo) return;
        seg.current = s;
        aoEstado?.({ carregando: false, erro: null,
                     delegado: delegadoEmUso() });
      })
      .catch((e) => {
        if (!vivo) return;
        // `e.message` do MediaPipe passa de 600 caracteres e cobria o video
        // inteiro. O detalhe vai para o console; na tela, uma frase.
        console.error("recorte:", e);
        const m = explicarFalha(e);
        setErro(m);
        aoEstado?.({ carregando: false, erro: m });
      });
    return () => { vivo = false; };
  }, [ativo, aoEstado]);

  // mudou o jeito de recortar ou o cenario -> mascaras e ganho nao valem mais
  useEffect(() => {
    ultimoT.current = -1;      // forca re-segmentar com os novos parametros
    ganhoCM.current = null;
  }, [fundo?.borda, fundo?.contencao, fundo?.color_match, fundo?.modo,
      fundo?.url, fundo?.cenario_id, fundo?.cor]);

  // carrega imagem/video de fundo, das cenas e das camadas sob demanda, uma vez cada
  const midia = (url, tipo) => {
    if (!url) return null;
    let m = midias.current.get(url);
    if (!m) {
      if (tipo === "video") {
        m = document.createElement("video");
        m.src = url; m.loop = true; m.muted = true; m.playsInline = true;
        m.play().catch(() => { /* autoplay bloqueado: fica no primeiro quadro */ });
      } else {
        m = new Image();
        m.src = url;
      }
      m.addEventListener("error", () => {
        setErro("não consegui carregar " + String(url).split("/").pop()
          + " para o preview. Confira o arquivo na aba Fundo ou Elementos.");
      }, { once: true });
      midias.current.set(url, m);
    }
    return m;
  };

  useEffect(() => {
    if (!ativo) return;
    let parar = false;
    pintou.current = false;
    aoPrimeiroQuadro?.(false);
    mascara.current ||= document.createElement("canvas");
    auxFundo.current ||= document.createElement("canvas");
    auxPessoa.current ||= document.createElement("canvas");
    // Cobertura dos primeiros quadros segmentados e o que se decidiu com
    // ela (segmentacao.decidirRecorte). Uma mascara que vem vazia em todo
    // quadro nao lanca erro nenhum: sem esta conta a pessoa sumia e o
    // preview ficava so com o cenario (prints de 12/10/2026).
    const historico = [];
    let decidido = false;
    let trocando = false;
    let desistiu = false;

    /** Deixa o <video> cru visivel de novo e explica, em vez de um quadro
     *  preto: limpa o canvas (fica transparente) e avisa quem escuta. */
    const desistir = (frase) => {
      desistiu = true;
      const c = tela.current;
      if (c) c.getContext("2d").clearRect(0, 0, c.width, c.height);
      pintou.current = false;
      aoPrimeiroQuadro?.(false);
      setErro(frase);
      aoEstado?.({ carregando: false, erro: frase, delegado: delegadoEmUso() });
    };

    /** Um <video> de camada (motion/3D) anda junto com o cabecote: tocando,
     *  deixa correr; parado ou arrastando, segue o tempo. O WebM comeca em
     *  t0 da camada, como o setpts do render. */
    const sincronizar = (m, tLocal, tocando) => {
      if (m.loop) m.loop = false;
      if (tocando) {
        if (m.paused) { m.currentTime = Math.max(0, tLocal); m.play().catch(() => {}); }
      } else {
        if (!m.paused) m.pause();
        if (Math.abs(m.currentTime - tLocal) > 0.08) m.currentTime = Math.max(0, tLocal);
      }
    };

    /** Desenha UMA camada atras no contexto `ctx` (W x H), com a mesma
     *  geometria que o Preview usa na frente: centro, tamanho em fracao,
     *  rotacao e escala da animacao em torno do pivo (centro, ou o ponto
     *  renderizado do motion), opacidade, desfoque e revelado. */
    const desenharCamada = (ctx, cam, W, H, t, tocando) => {
      const ehVideo = cam.tipo === "video";
      const m = cam.elemento || midia(cam.src, ehVideo ? "video" : "imagem");
      if (!m) return;
      const sw = m.videoWidth || m.naturalWidth || 0;
      const sh = m.videoHeight || m.naturalHeight || 0;
      if (!sw || !sh) return;
      if (ehVideo && !cam.elemento) sincronizar(m, t - (cam.t0 || 0), tocando);
      const w = cam.w * W, h = cam.h * H;
      const cx = cam.x * W, cy = cam.y * H;
      const px = (cam.pivo?.x ?? cam.x) * W, py = (cam.pivo?.y ?? cam.y) * H;
      ctx.save();
      ctx.globalAlpha = Math.max(0, Math.min(1, cam.opacidade ?? 1));
      if (cam.desfoque > 0) ctx.filter = `blur(${(cam.desfoque * W / 1080).toFixed(2)}px)`;
      ctx.translate(px, py);
      if (cam.rot) ctx.rotate(cam.rot * Math.PI / 180);
      const e = cam.escalaAnim ?? 1;
      if (e !== 1) ctx.scale(e, e);
      ctx.translate(-px, -py);
      let dx = cx - w / 2, dy = cy - h / 2, dw = w, dh = h;
      if (cam.encaixe === "contain") {
        // como o objectFit: contain do <img> da frente: cabe inteira na caixa
        const r = Math.min(w / sw, h / sh);
        dw = sw * r; dh = sh * r; dx = cx - dw / 2; dy = cy - dh / 2;
      }
      if (cam.revelado != null && cam.revelado < 1) {
        ctx.beginPath();
        ctx.rect(cx - w / 2, cy - h / 2, w * Math.max(0, cam.revelado), h);
        ctx.clip();
      }
      ctx.drawImage(m, dx, dy, dw, dh);
      ctx.restore();
    };

    const desenhar = () => {
      if (parar) return;
      requestAnimationFrame(desenhar);
      if (desistiu || trocando) return;
      try {
        desenharQuadro();
      } catch (e) {
        // Qualquer excecao aqui dentro, antes, deixava o canvas parado no
        // ultimo passo que deu certo (fundo + cenario, sem a pessoa) e o
        // laco seguia estourando a cada quadro, sem nada na tela. Agora o
        // video cru volta e a frase diz o que houve.
        console.error("preview: compositor falhou", e);
        desistir(explicarFalha(e));
      }
    };

    const desenharQuadro = () => {
      const v = video?.current;
      const c = tela.current;
      if (!v || !c || !v.videoWidth || !seg.current) return;

      const W = c.width, H = c.height;
      const ctx = c.getContext("2d");
      const t = v.currentTime;
      const tocando = !v.paused && !v.ended;
      /** Desenha `fn` com o zoom do instante: scale(z) em torno do centro e
       *  o deslocamento dx/dy em fracao -- a mesma conta de estiloZoom. */
      const comZoom = (cx2, fn) => {
        const z = zoomRef.current;
        if (!z || (z.z === 1 && !z.dx && !z.dy)) { fn(); return; }
        cx2.save();
        cx2.translate(W / 2, H / 2);
        cx2.scale(z.z, z.z);
        cx2.translate(-W / 2 - (z.dx || 0) * W, -H / 2 - (z.dy || 0) * H);
        fn();
        cx2.restore();
      };

      // ---- 1. mascara: so re-segmenta quando o quadro mudou ----
      // sem esta guarda o modelo rodava a cada rAF (ate 60x/s) mesmo com o
      // video parado ou a 30 fps -- o dobro do trabalho, de graca
      const mk = mascara.current;
      if (t !== ultimoT.current || !mk.width) {
        const cobertura = segmentarQuadro(seg.current, v, performance.now(), mk,
          fundo.borda, fundo.contencao);
        if (cobertura == null) return;
        ultimoT.current = t;
        if (!decidido) {
          // so os primeiros quadros com imagem de verdade contam
          if (v.readyState >= 2) historico.push(cobertura);
          const decisao = decidirRecorte(historico, delegadoEmUso());
          if (decisao === "ok") {
            decidido = true;
          } else if (decisao === "cpu") {
            // a GPU carregou mas nao enxerga ninguem: tenta a CPU, que faz
            // o mesmo recorte sem depender do driver de video
            decidido = true;
            trocando = true;
            console.warn("recorte: %d quadros com mascara vazia na GPU, trocando para CPU.",
              QUADROS_DECISAO);
            aoEstado?.({ carregando: true, erro: null });
            carregarSegmentador("CPU")
              .then((s) => {
                if (parar) return;
                seg.current = s;
                historico.length = 0;
                decidido = false;
                ultimoT.current = -1;
                aoEstado?.({ carregando: false, erro: null, delegado: delegadoEmUso() });
              })
              .catch((e) => { if (!parar) { console.error("recorte:", e); desistir(explicarFalha(e)); } })
              .finally(() => { trocando = false; });
            return;
          } else if (decisao === "sem_pessoa") {
            decidido = true;
            console.warn("recorte: mascara vazia tambem na CPU; mostrando o video sem recorte.");
            desistir(FRASE_SEM_PESSOA);
            return;
          }
        }
      }

      // ---- 2. camada de fundo ----
      const bg = auxFundo.current;
      if (bg.width !== W || bg.height !== H) { bg.width = W; bg.height = H; }
      const bctx = bg.getContext("2d");
      bctx.clearRect(0, 0, W, H);

      if (fundo.modo === "nenhum") {
        // camada atras da pessoa sem fundo trocado: a base e o proprio video
        // (o mesmo enquadramento), nao preto -- igual ao grafo.py
        const sw = v.videoWidth || W, sh = v.videoHeight || H;
        const r = encaixar(sw, sh, W, H, "cover");
        comZoom(bctx, () => bctx.drawImage(v, r.x, r.y, r.w, r.h));
      } else if (fundo.modo === "desfoque") {
        bctx.filter = `blur(${(fundo.desfoque_real * W / 1080).toFixed(1)}px)`;
        const r = cobrir(v.videoWidth, v.videoHeight, 1.12, 0, 0, W, H);
        bctx.drawImage(v, r.x, r.y, r.w, r.h);
        bctx.filter = "none";
      } else if (fundo.modo === "cor") {
        bctx.fillStyle = "#" + String(fundo.cor).replace("#", "");
        bctx.fillRect(0, 0, W, H);
      } else if (fundo.modo === "imagem" || fundo.modo === "video") {
        const m = midia(fundo.url, fundo.modo);
        const sw = m?.videoWidth || m?.naturalWidth || 0;
        const sh = m?.videoHeight || m?.naturalHeight || 0;
        bctx.fillStyle = "#000";
        bctx.fillRect(0, 0, W, H);
        if (sw && sh) {
          bctx.filter = fundo.profundidade
            ? `blur(${(fundo.profundidade * W / 1080).toFixed(1)}px)` : "none";
          // encaixe do ITEM, nao mais cover fixo: uma manchete 16:9 num
          // quadro 9:16 era ampliada ate cobrir e perdia justamente o texto
          // das bordas. Mesma funcao que o filter_complex usa.
          const r = encaixar(sw, sh, W, H, modoDe(fundo, fundo.modo),
            fundo.escala, fundo.pos_x, fundo.pos_y);
          bctx.drawImage(m, r.x, r.y, r.w, r.h);
          bctx.filter = "none";
        }
      } else if (fundo.modo === "cenario") {
        // Cenario da biblioteca ou proprio: imagem, ou video em loop. O
        // Preview resolve `fundo.url`; o encaixe, zoom e posicao sao a
        // MESMA conta de cenarios.filtros_cenario (layout.encaixar), e o
        // desfoque e 1:1 com o gblur do render (sigmaDesfoque).
        const m = midia(fundo.url, fundo.tipo === "video" ? "video" : "imagem");
        const sw = m?.videoWidth || m?.naturalWidth || 0;
        const sh = m?.videoHeight || m?.naturalHeight || 0;
        bctx.fillStyle = "#000";
        bctx.fillRect(0, 0, W, H);
        if (sw && sh) {
          const sig = sigmaDesfoque(fundo.desfoque, W);
          bctx.filter = sig >= 0.3 ? `blur(${sig.toFixed(2)}px)` : "none";
          const r = encaixar(sw, sh, W, H, modoDe(fundo, "video"),
            fundo.escala, fundo.pos_x, fundo.pos_y);
          bctx.drawImage(m, r.x, r.y, r.w, r.h);
          bctx.filter = "none";
        }
      }

      // ---- 2b. camadas "fundo": atras da pessoa e abaixo da cena ----
      const camadas = camadasRef.current;
      for (const cam of camadas) {
        if (cam.profundidade === "fundo") desenharCamada(bctx, cam, W, H, t, tocando);
      }

      // ---- 3. cena do trecho, por cima do fundo ----
      const ativa = cenaEm(cenas, t);
      if (ativa) {
        const m = midia(ativa.cena.url, ativa.cena.tipo || "video");
        const sw = m?.videoWidth || m?.naturalWidth || 0;
        const sh = m?.videoHeight || m?.naturalHeight || 0;
        if (sw && sh) {
          bctx.globalAlpha = ativa.opacidade;
          const r = encaixar(sw, sh, W, H, modoDe(ativa.cena, "cena"),
            ativa.cena.escala ?? 1, ativa.cena.pos_x ?? 0,
            ativa.cena.pos_y ?? 0);
          bctx.drawImage(m, r.x, r.y, r.w, r.h);
          bctx.globalAlpha = 1;
        }
      }

      // ---- 3b. camadas "atras": entre a cena e a pessoa ----
      for (const cam of camadas) {
        if (cam.profundidade !== "fundo") desenharCamada(bctx, cam, W, H, t, tocando);
      }

      // ---- 3c. faixa de cima da tela dividida (cor do modelo) ----
      const dv = divisaoRef.current;
      if (dv) {
        bctx.fillStyle = `#${String(dv.cor || "0B0B0F").replace("#", "")}`;
        const ah = Math.round(Number(dv.altura) * H);
        // pessoa em cima: a faixa do elemento e a de baixo (a MESMA conta de backend/dividir.py)
        bctx.fillRect(0, dv.pessoa === "cima" ? H - ah : 0, W, ah);
      }

      ctx.clearRect(0, 0, W, H);
      ctx.drawImage(bg, 0, 0);

      // ---- 4. sombra: a propria mascara, borrada e deslocada ----
      // Os numeros vem de composicao.SOMBRA, os mesmos do filtergraph
      // (cenarios.filtros_sombra / grafo): sigma, deslocamento e opacidade.
      const som = parametrosSombra(fundo.modo === "nenhum" ? 0 : fundo.sombra, W, H);
      if (som) {
        ctx.save();
        ctx.globalAlpha = som.opacidade;
        ctx.globalCompositeOperation = "multiply";
        ctx.filter = `blur(${som.sigma.toFixed(1)}px)`;
        comZoom(ctx, () => ctx.drawImage(mk, som.dx, som.dy, W, H));
        ctx.restore();
        ctx.filter = "none";
      }

      // ---- 5. pessoa recortada, com color match ----
      const pf = auxPessoa.current;
      if (pf.width !== W || pf.height !== H) { pf.width = W; pf.height = H; }
      const pctx = pf.getContext("2d", { willReadFrequently: true });
      pctx.globalCompositeOperation = "source-over";
      pctx.clearRect(0, 0, W, H);
      const rv = cobrir(v.videoWidth, v.videoHeight, 1, 0, 0, W, H);
      // pessoa e mascara com o MESMO zoom (como o zoompan vale para os dois
      // no grafo); a divisao, abaixo, recorta a pessoa ja ampliada
      comZoom(pctx, () => pctx.drawImage(v, rv.x, rv.y, rv.w, rv.h));
      pctx.globalCompositeOperation = "destination-in";
      comZoom(pctx, () => pctx.drawImage(mk, 0, 0, W, H));
      pctx.globalCompositeOperation = "source-over";

      if (fundo.color_match > 0 && fundo.modo !== "nenhum") {
        // multiplicar por uma cor solida da o mesmo ganho por canal que o
        // colorchannelmixer faz no render -- por isso as duas pontas batem.
        //
        // O ganho e recalculado no maximo 2x por segundo: cada medicao sao
        // dois getImageData, que forcam leitura da GPU e eram o filtro mais
        // caro do laco. A luz media de uma cena nao muda em 500 ms.
        const agora = performance.now();
        if (!ganhoCM.current || agora - ganhoEm.current > 500) {
          const amostraP = pctx.getImageData(W * 0.3, H * 0.3, W * 0.4 | 0, H * 0.3 | 0);
          const bctx2 = bg.getContext("2d", { willReadFrequently: true });
          const amostraF = bctx2.getImageData(0, 0, W, H * 0.5 | 0);
          ganhoCM.current = ganhoColorMatch(mediaCor(amostraP), mediaCor(amostraF),
            fundo.color_match);
          ganhoEm.current = agora;
        }
        const g = ganhoCM.current;
        pctx.globalCompositeOperation = "multiply";
        pctx.fillStyle = `rgb(${Math.round(g[0] * 255)},${Math.round(g[1] * 255)},${Math.round(g[2] * 255)})`;
        pctx.fillRect(0, 0, W, H);
        pctx.globalCompositeOperation = "destination-in";
        comZoom(pctx, () => pctx.drawImage(mk, 0, 0, W, H));
        pctx.globalCompositeOperation = "source-over";
      }

      if (dv && dv.hb > 0) {
        // a pessoa recortada vai para a faixa de baixo: janela [oy, oy+hb]
        // do quadro desenhada a partir de y = altura (a MESMA conta de
        // backend/dividir.py)
        const cima = dv.pessoa === "cima";
        const ah = Math.round(dv.altura * H);
        const sy = Math.round(dv.oy * H), sh = cima ? H - ah : Math.round(dv.hb * H);
        ctx.drawImage(pf, 0, sy, W, sh, 0, cima ? 0 : ah, W, sh);
      } else if (!dv) {
        ctx.drawImage(pf, 0, 0);
      }
      // avisa a primeira vez que houve pintura: ate la o <video> fica visivel,
      // senao o usuario ve um retangulo preto enquanto o modelo carrega (ou
      // enquanto a janela esta atras de outra e o rAF nao roda)
      if (!pintou.current) { pintou.current = true; aoPrimeiroQuadro?.(true); }
    };

    const id = requestAnimationFrame(desenhar);
    return () => { parar = true; cancelAnimationFrame(id); };
  }, [ativo, fundo, cenas, video, aoPrimeiroQuadro, aoEstado]);

  if (!ativo) return null;
  return (
    <>
      <canvas ref={tela} width={Math.round(largura)} height={Math.round(altura)}
        className="absolute inset-0 h-full w-full" />
      {erro && (
        <div className="absolute inset-x-3 bottom-3 rounded-md border
          border-red-500/40 bg-red-950/90 px-2.5 py-1.5 text-[11px] text-red-200">
          {erro}
        </div>
      )}
    </>
  );
}
