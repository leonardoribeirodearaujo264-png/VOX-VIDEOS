import { useEffect, useRef, useState } from "react";
import {
  cenaEm, cobrir, ganhoColorMatch, hexParaRgb, mediaCor,
} from "../composicao.js";
import { encaixar, modoDe } from "../layout.js";
import { carregarSegmentador, delegadoEmUso, explicarFalha, segmentarQuadro }
  from "../segmentacao.js";

/** Compositor do preview.
 *
 *  Desenha, nesta ordem: fundo -> cena do trecho -> sombra -> pessoa.
 *  O <video> continua tocando o tempo todo e serve so de textura: trocar
 *  fundo, cor ou cena nao pausa nem recarrega nada, que e o requisito.
 *
 *  Quando nao ha fundo nem cena, o canvas nem entra em cena -- o <video>
 *  aparece direto, sem custo de segmentacao.
 */
export default function Palco({ video, fundo, cenas, tempoAtual, largura,
  altura, ativo, aoEstado, aoPrimeiroQuadro }) {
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

  // mudou o jeito de recortar -> as mascaras guardadas nao valem mais
  useEffect(() => {
    ultimoT.current = -1;      // forca re-segmentar com os novos parametros
    ganhoCM.current = null;
  }, [fundo?.borda, fundo?.contencao, fundo?.color_match, fundo?.modo]);

  // carrega imagem/video de fundo e das cenas sob demanda, uma vez cada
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

    const desenhar = () => {
      if (parar) return;
      requestAnimationFrame(desenhar);
      const v = video?.current;
      const c = tela.current;
      if (!v || !c || !v.videoWidth || !seg.current) return;

      const W = c.width, H = c.height;
      const ctx = c.getContext("2d");
      const t = v.currentTime;

      // ---- 1. mascara: so re-segmenta quando o quadro mudou ----
      // sem esta guarda o modelo rodava a cada rAF (ate 60x/s) mesmo com o
      // video parado ou a 30 fps -- o dobro do trabalho, de graca
      const mk = mascara.current;
      if (t !== ultimoT.current || !mk.width) {
        try {
          if (!segmentarQuadro(seg.current, v, performance.now(), mk,
            fundo.borda, fundo.contencao)) return;
          ultimoT.current = t;
        } catch (e) {
          setErro(e.message);
          return;
        }
      }

      // ---- 2. camada de fundo ----
      const bg = auxFundo.current;
      if (bg.width !== W || bg.height !== H) { bg.width = W; bg.height = H; }
      const bctx = bg.getContext("2d");
      bctx.clearRect(0, 0, W, H);

      if (fundo.modo === "desfoque") {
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

      ctx.clearRect(0, 0, W, H);
      ctx.drawImage(bg, 0, 0);

      // ---- 4. sombra: a propria mascara, borrada e deslocada ----
      if (fundo.sombra > 0) {
        ctx.save();
        ctx.globalAlpha = fundo.sombra * 0.8;
        ctx.globalCompositeOperation = "multiply";
        ctx.filter = `blur(${(26 * W / 1080).toFixed(1)}px)`;
        ctx.drawImage(mk, -W * 0.012, H * 0.016, W, H);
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
      pctx.drawImage(v, rv.x, rv.y, rv.w, rv.h);
      pctx.globalCompositeOperation = "destination-in";
      pctx.drawImage(mk, 0, 0, W, H);
      pctx.globalCompositeOperation = "source-over";

      if (fundo.color_match > 0) {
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
        pctx.drawImage(mk, 0, 0, W, H);
        pctx.globalCompositeOperation = "source-over";
      }

      ctx.drawImage(pf, 0, 0);
      // avisa a primeira vez que houve pintura: ate la o <video> fica visivel,
      // senao o usuario ve um retangulo preto enquanto o modelo carrega (ou
      // enquanto a janela esta atras de outra e o rAF nao roda)
      if (!pintou.current) { pintou.current = true; aoPrimeiroQuadro?.(true); }
    };

    const id = requestAnimationFrame(desenhar);
    return () => { parar = true; cancelAnimationFrame(id); };
  }, [ativo, fundo, cenas, video, aoPrimeiroQuadro]);

  if (!ativo) return null;
  return (
    <>
      <canvas ref={tela} width={Math.round(largura)} height={Math.round(altura)}
        className="absolute inset-0 h-full w-full" />
      {erro && (
        <div className="absolute inset-x-3 bottom-3 rounded-md border
          border-red-500/40 bg-red-950/90 px-2.5 py-1.5 text-[10px] text-red-200">
          {erro}
        </div>
      )}
    </>
  );
}
