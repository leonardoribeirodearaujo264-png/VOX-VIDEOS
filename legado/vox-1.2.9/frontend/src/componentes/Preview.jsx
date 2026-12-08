import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import * as Ic from "../icones.jsx";
import ImagemSegura from "./ImagemSegura.jsx";
import CaixaTransformacao from "./CaixaTransformacao.jsx";
import { estado as estadoAnim, estiloCss, normalizar as normalizarAnim } from "../animacao.js";
import { avisarGlobal } from "../avisos.js";
import * as T from "../tempo.js";
import * as AT from "../audio_trechos.js";
import { modoDoQuadro } from "../layout.js";
import { IconeBotao, Selecao, tempo } from "../ui.jsx";
import {
  LARG, ALT, blocoEm, caixaMarca, ehChave, estiloPalavra, estilosDoPreset,
  indiceAtivo, montarBlocos,
} from "../legenda.js";
import Palco from "./Palco.jsx";
import { precisaRecorte, prepararCamadasAtras, profundidadeDe } from "../profundidade.js";
import { em as divisaoEm, enquadramento as enqDivisao, estiloPessoa as estiloPessoaDividida } from "../divisao.js";
import { cantoMarca, estiloMarca } from "../marca.js";
import { estadoZoom, estiloZoom } from "../zoom.js";
import { caixaLegenda, presetDaCaixa } from "../legenda.js";
import { anotar, precisaBuscar } from "../relogio.js";
import { deveRecarregar } from "./AvisoPreparando.jsx";
import LegendasPremium from "./LegendasPremium.jsx";
import { FPS_PADRAO } from "../legendaPremium.js";
import { api } from "../api.js";
import { selosNaTela, tempoNoSelo } from "../previaDosSelos.js";

const FORMATOS = { "9:16": 9 / 16, "16:9": 16 / 9, "1:1": 1 };

/** Palco do editor: video + legenda ao vivo + marca d'agua, tudo na mesma
 *  escala do render final (1080x1920 reduzido por um fator unico). */
export default function Preview({
  projeto, preset, palavras, urlVideo, aoMudarPreset, aoMudarMarca,
  selecao, aoSelecionar, tempoAtual, aoMudarTempo, tocando, aoTocar,
  fundo, cenas, marca, aoEstadoRecorte, aoTranscrever,
  elementos, elEspiado, aoMudarElemento, aoApagarSelecao, elementos3d, motion, selos,
  aoMudar3d, aoMudarMotion, rosto, mostrarRosto, aoMostrarRosto,
  qualidade, aoMudarQualidade, refazendo, infoProxy, mudo, aoSoltar,
  prontoAte = null, semVideo = "gerando pré-visualização…",
}) {
  const video = useRef(null);
  // ------------------------------------------- vídeo que ainda cresce ----
  // Enquanto a cópia de edição é preparada, `prontoAte` (s) diz quanto já
  // toca. O navegador só conhece o pedaço que existia quando carregou: perto
  // desse fim, recarregamos com outro `r=` e voltamos ao mesmo instante.
  const parcial = prontoAte != null;
  const [recarga, setRecarga] = useState(0);
  const src = urlVideo && parcial
    ? `${urlVideo}${urlVideo.includes("?") ? "&" : "?"}r=${recarga}` : urlVideo;
  const prontoAteRef = useRef(prontoAte);
  prontoAteRef.current = prontoAte;
  const tocandoRef = useRef(tocando);
  tocandoRef.current = tocando;
  const ultimoT = useRef(0);
  const retomar = useRef(null);          // {t, tocar} até o novo src carregar
  const carregadoAte = useRef(0);        // fim do pedaço que o navegador tem
  const prontoNaRecarga = useRef(0);     // evita recarregar sem nada novo
  const srcAnterior = useRef(null);
  useLayoutEffect(() => {
    // troca de src (pedaço maior, ou a cópia final no lugar da parcial):
    // guarda onde estava para não voltar ao começo
    const caminho = (u) => String(u || "").split("?")[0];
    const mesmoVideo = srcAnterior.current && src && caminho(srcAnterior.current) === caminho(src);
    if (mesmoVideo && srcAnterior.current !== src && !retomar.current) {
      retomar.current = { t: ultimoT.current, tocar: tocandoRef.current };
    }
    if (!mesmoVideo) { retomar.current = null; prontoNaRecarga.current = 0; }
    if (src !== srcAnterior.current) carregadoAte.current = 0;
    srcAnterior.current = src;
  }, [src]);
  const talvezRecarregar = useCallback((forcarTocar = false) => {
    const v = video.current;
    if (!v || prontoAteRef.current == null || retomar.current) return false;
    const p = Number(prontoAteRef.current) || 0;
    if (p <= prontoNaRecarga.current) return false;
    // o navegador pediu o arquivo antes de ele ter um trecho inteiro (visto
    // em 12/10/2026 ao reabrir o app no meio do preparo: erro 4 e o vídeo
    // ficava preto para sempre): com mais segundos prontos, tenta de novo
    if (v.error) {
      prontoNaRecarga.current = p;
      retomar.current = { t: ultimoT.current, tocar: false };
      setRecarga((n) => n + 1);
      return true;
    }
    if (!deveRecarregar(v.currentTime, carregadoAte.current, p)) return false;
    prontoNaRecarga.current = p;
    retomar.current = { t: v.currentTime, tocar: forcarTocar || !v.paused || tocandoRef.current };
    setRecarga((n) => n + 1);
    return true;
  }, []);
  // a cada passo do preparo (mais segundos prontos), confere de novo:
  // parado perto do fim também precisa ver o pedaço novo
  useEffect(() => { if (parcial) talvezRecarregar(); }, [parcial, prontoAte, talvezRecarregar]);
  const palco = useRef(null);
  /** O <video> so existe depois que o proxy fica pronto, e isso acontece
   *  DEPOIS deste componente montar. Um `useRef` sozinho nao avisa ninguem
   *  quando o elemento aparece: os efeitos do relogio e do play rodavam uma
   *  vez com `video.current === null`, voltavam no `if (!v) return` e nunca
   *  mais rodavam -- as dependencias deles sao so setters estaveis. Resultado
   *  medido: o video tocava, mas `tempoAtual` ficava preso em 0, o contador
   *  marcava 00:00:00:00, a agulha da timeline nao andava e a legenda nao
   *  acompanhava. O ref de callback publica o elemento em estado, e ai os
   *  efeitos rodam de novo na hora em que ele entra no DOM. */
  const [elVideo, setElVideo] = useState(null);
  const guardarVideo = useCallback((el) => {
    video.current = el;
    setElVideo(el);
  }, []);
  const [cx, setCx] = useState({ l: 0, a: 0 });
  const [areaSegura, setAreaSegura] = useState(true);
  const [grade, setGrade] = useState(false);
  const [zoom, setZoom] = useState("auto");
  const [palcoPronto, setPalcoPronto] = useState(false);

  const formato = projeto?.formato || "9:16";
  const razao = FORMATOS[formato] || 9 / 16;
  // O quadro de saida. Tem de bater com FORMATOS do backend (app.py): o
  // preview e o render calculam a mesma posicao sobre estes numeros.
  const baseL = formato === "16:9" ? 1920 : 1080;
  const baseA = formato === "9:16" ? 1920 : 1080;

  // o palco cresce ate caber na area disponivel, mantendo a proporcao
  useLayoutEffect(() => {
    const el = palco.current;
    if (!el) return;
    const medir = () => {
      const r = el.getBoundingClientRect();
      // O que cabe e a area de DENTRO do padding: medindo a caixa inteira o
      // video saia 24 px mais alto que o espaco (medido: 446 num palco de 422
      // uteis) e os 12 px de baixo ficavam escondidos sob o transporte.
      const cs = getComputedStyle(el);
      const width = r.width - (parseFloat(cs.paddingLeft) || 0) - (parseFloat(cs.paddingRight) || 0);
      const height = r.height - (parseFloat(cs.paddingTop) || 0) - (parseFloat(cs.paddingBottom) || 0);
      if (!(width > 0) || !(height > 0)) return;
      let a = height, l = a * razao;
      if (l > width) { l = width; a = l / razao; }
      if (zoom !== "auto") { const f = parseFloat(zoom); l *= f; a *= f; }
      setCx({ l: Math.floor(l), a: Math.floor(a) });
    };
    medir();
    const ro = new ResizeObserver(medir);
    ro.observe(el);
    return () => ro.disconnect();
  }, [razao, zoom]);

  const escala = cx.l / baseL;

  // relogio: o video manda, a interface so acompanha. Os ultimos tempos que
  // o video reportou ficam anotados para o efeito de busca (abaixo) saber
  // distinguir "estado atrasado voltando" de "alguem pediu outro tempo".
  const reportados = useRef([]);
  useEffect(() => {
    const v = elVideo;
    if (!v) return;
    const t = () => {
      // recarregando: o zero do src novo não é tempo de verdade
      if (retomar.current) return;
      ultimoT.current = v.currentTime;
      reportados.current = anotar(reportados.current, v.currentTime);
      aoMudarTempo(v.currentTime);
      talvezRecarregar();
    };
    const p = () => aoTocar(true);
    const s = () => { if (!retomar.current) aoTocar(false); };
    // chegou ao fim do pedaço carregado com mais pronto: segue tocando
    const fim = () => { if (!talvezRecarregar(true) && !retomar.current) aoTocar(false); };
    const carregou = () => {
      carregadoAte.current = Number.isFinite(v.duration) && v.duration > 0
        ? v.duration : (Number(prontoAteRef.current) || 0);
      const r = retomar.current;
      if (!r) return;
      retomar.current = null;
      const alvo = Math.min(r.t, carregadoAte.current || r.t);
      if (alvo > 0) v.currentTime = alvo;
      if (r.tocar) v.play().catch(() => aoTocar(false));
    };
    v.addEventListener("timeupdate", t);
    v.addEventListener("play", p);
    v.addEventListener("pause", s);
    v.addEventListener("ended", fim);
    v.addEventListener("loadedmetadata", carregou);
    const falhou = () => { retomar.current = null; };
    v.addEventListener("error", falhou);
    // os metadados podem ter chegado antes deste efeito ligar os ouvintes
    if (v.readyState >= 1) carregou();
    return () => {
      v.removeEventListener("error", falhou);
      v.removeEventListener("timeupdate", t);
      v.removeEventListener("play", p);
      v.removeEventListener("pause", s);
      v.removeEventListener("ended", fim);
      v.removeEventListener("loadedmetadata", carregou);
    };
  }, [elVideo, aoMudarTempo, aoTocar, talvezRecarregar]);

  // quem comanda o play e o estado do app (atalho de teclado, botao, timeline)
  useEffect(() => {
    const v = elVideo;
    if (!v) return;
    if (tocando && v.paused) v.play().catch(() => aoTocar(false));
    if (!tocando && !v.paused) v.pause();
  }, [elVideo, tocando, aoTocar]);

  // Busca so quando o tempo veio de fora (relogio.js). A conta antiga,
  // |currentTime - tempoAtual| > 0,25 s, mandava o video DE VOLTA ao tempo
  // velho a cada render lento: medido em 12/10/2026 com cenario ligado, 11
  // saltos para tras em 6 s -- o "preview trava".
  useEffect(() => {
    const v = elVideo;
    if (!v) return;
    if (precisaBuscar(tempoAtual, v.currentTime, reportados.current)) v.currentTime = tempoAtual;
  }, [elVideo, tempoAtual]);

  // Fade em volta do salto. MESMO numero do export (FADE_EMENDA em
  // backend/motor.py): mudou la, muda aqui.
  //
  // Pular com `currentTime` e um corte seco: a onda salta de um valor para
  // outro e o ouvido registra como ESTALO. Baixar o ganho antes e devolver
  // depois troca o degrau por uma rampa. 10ms nao tira nada da silaba.
  const FADE_EMENDA_MS = 10;

  // ------------------------------------------------ saltar os cortes ------
  //
  // O proxy tem a duracao INTEIRA: os trechos removidos continuam dentro do
  // arquivo. Sem este laco o player passava reto por eles e mostrava material
  // que nao vai para o MP4 -- quem editava nao via o que ia exportar.
  //
  // `timeupdate` nao serve: dispara cerca de 4 vezes por segundo, e o salto
  // sairia com ate 250ms de atraso, ja dentro do trecho cortado. Por isso
  // requestVideoFrameCallback (um retorno por QUADRO exibido) com
  // requestAnimationFrame de reserva para navegador que nao tenha.
  // dur/fps/cortes vivem AQUI, antes do efeito que salta os cortes.
  // Um useEffect que cita um const declarado abaixo estoura
  // "Cannot access before initialization" e a tela fica em branco --
  // o mesmo tropeço ja aconteceu no chat e no App.
  const dur = projeto?.video?.duracao || 0;
  const fps = projeto?.video?.fps || 30;
  const cortes = projeto?.cortes;

  // ---------------------------------------- A1 desvinculada (contrato §4)
  // Cada quadro: instante da SAÍDA -> `tocarEm` -> {fonteT, volume} ou null.
  // null = silêncio. Busca só quando o <audio> desgarra mais de 0,12 s (cada
  // busca é um estalo); volume acima de 100% fica em 100% no preview, porque
  // o <audio> não passa de 1 -- a exportação aplica o ganho inteiro.
  const a1Solto = !!projeto?.trilhas?.A1?.desvinculada;
  const audioTrechos = projeto?.audio_trechos;
  const audioA1 = useRef(null);
  useEffect(() => {
    const a = audioA1.current;
    const v = elVideo;
    if (!a1Solto || !a || !v) return;
    let vivo = true;
    let id = null;
    const passo = () => {
      if (!vivo) return;
      const tS = T.fonteParaSaida(v.currentTime, cortes, dur);
      const r = tS == null ? null : AT.tocarEm(audioTrechos || [], tS);
      if (!r || !tocando) {
        a.volume = 0;
        if (!a.paused) a.pause();
      } else {
        if (Math.abs(a.currentTime - r.fonteT) > 0.12) a.currentTime = r.fonteT;
        a.volume = Math.max(0, Math.min(1, r.volume));
        if (a.paused) a.play().catch(() => {});
      }
      if (tocando) id = requestAnimationFrame(passo);
    };
    passo();
    return () => { vivo = false; if (id) cancelAnimationFrame(id); a.pause(); };
  }, [a1Solto, audioTrechos, elVideo, tocando, cortes, dur]);

  useEffect(() => {
    const v = elVideo;
    if (!v || !tocando) return;
    let vivo = true;
    let id = null;
    const temRVFC = typeof v.requestVideoFrameCallback === "function";

    // guarda o volume de quem ouve: o fade e nosso, a preferencia e dela
    const saltarSuave = (el, destino) => {
      const volume = el.volume;
      el.volume = 0;
      el.currentTime = destino;
      const t0 = performance.now();
      const subir = () => {
        if (!vivo) { el.volume = volume; return; }
        const f = Math.min(1, (performance.now() - t0) / FADE_EMENDA_MS);
        el.volume = volume * f;
        if (f < 1) requestAnimationFrame(subir);
      };
      requestAnimationFrame(subir);
      // se o quadro nao chegar (aba oculta), o volume volta de qualquer jeito
      setTimeout(() => { if (el.volume < volume) el.volume = volume; },
        FADE_EMENDA_MS * 4);
    };

    const olhar = () => {
      if (!vivo) return;
      const t = v.currentTime;
      if (T.acabou(t, cortes, dur)) {
        // Parar no ULTIMO QUADRO. Deixar o <video> chegar ao fim dispara
        // `ended`, que em alguns navegadores devolve currentTime a zero --
        // o preview "voltava para o comeco" sozinho.
        v.pause();
        const u = T.ultimoQuadro(cortes, dur, fps);
        if (Math.abs(v.currentTime - u) > 0.01) v.currentTime = u;
        aoMudarTempo(u);
        aoTocar(false);
        return;
      }
      const salto = T.proximoSalto(t, cortes, dur);
      if (salto !== null && Math.abs(salto - t) > 0.01) saltarSuave(v, salto);
    };

    // o laco por quadro reagenda a si mesmo; o timer tem ritmo proprio
    const olharEReagendar = () => { olhar(); agendar(); };

    const agendar = () => {
      if (!vivo) return;
      id = temRVFC ? v.requestVideoFrameCallback(olharEReagendar)
        : requestAnimationFrame(olharEReagendar);
    };
    agendar();

    // Rede de seguranca. requestVideoFrameCallback (e requestAnimationFrame)
    // so disparam enquanto o video esta sendo PINTADO: com a janela minimizada
    // ou a aba em segundo plano, o laco para e o player entra no trecho
    // removido -- medido: 135ms, quatro quadros, com o audio tocando o que
    // nao deveria existir. Um timer nao depende de pintura; e menos preciso,
    // mas e o que garante que o salto acontece de qualquer jeito.
    const rede = setInterval(olhar, 30);

    return () => {
      vivo = false;
      clearInterval(rede);
      if (id === null) return;
      if (temRVFC) v.cancelVideoFrameCallback?.(id);
      else cancelAnimationFrame(id);
    };
  }, [elVideo, tocando, cortes, dur, fps, aoMudarTempo, aoTocar]);

  // tela dividida neste instante (motor/divisao.py): a pessoa vai para a
  // faixa de baixo, a legenda para a divisa -- a MESMA conta do render
  const divisao = divisaoEm(projeto?.divisoes, tempoAtual);
  const enqDiv = divisao ? { ...enqDivisao(divisao.altura, null, divisao.pessoa), ...(divisao.oy != null ? { oy: Number(divisao.oy) } : {}) } : null;
  const presetTela = (divisao && preset && divisao.y_pct_legenda != null)
    ? { ...preset, y_pct: Number(divisao.y_pct_legenda) } : preset;
  const blocos = palavras?.length && preset
    ? montarBlocos(palavras, preset.max_palavras) : [];
  const bloco = blocoEm(blocos, tempoAtual);
  const ativo = indiceAtivo(bloco, tempoAtual);
  // Legendas premium: o servidor monta os blocos (os mesmos que a composição
  // Remotion recebe na exportação) e o preview só os desenha quadro a quadro.
  // Refaz o pedido quando legenda, revisão ou transcrição mudam (300 ms).
  const premiumAtivo = !!preset?.premium && projeto?.legenda?.ativa !== false;
  const [premium, setPremium] = useState(null);   // {pid, blocos, fps} | null
  const chaveLegenda = JSON.stringify(projeto?.legenda ?? null);
  // a legenda premium sobe para a divisa durante uma tela dividida: mudar a divisão refaz os blocos
  const chaveDivisoes = JSON.stringify((projeto?.divisoes ?? []).map((d) => [d.t0, d.t1, d.y_pct_legenda]));
  const pid = projeto?.id;
  const revisao = projeto?.revisao;
  useEffect(() => {
    if (!premiumAtivo || !pid) return;
    let vivo = true;
    const t = setTimeout(async () => {
      try {
        const r = await api.legendaPremium(pid);
        if (!vivo) return;
        setPremium(r?.ativo && Array.isArray(r.blocos)
          ? { pid, blocos: r.blocos, fps: r.fps || FPS_PADRAO } : null);
      } catch { /* sem blocos: nada desenhado, sem texto substituto */ }
    }, 300);
    return () => { vivo = false; clearTimeout(t); };
  }, [premiumAtivo, pid, chaveLegenda, chaveDivisoes, revisao, palavras]);
  // o canvas so entra quando ha algo para compor: sem isso o <video> aparece
  // direto e nao se paga nada pela segmentacao. Etapa 4: tambem quando ha
  // camada atras da pessoa (profundidade.js), mesmo sem fundo trocado.
  const compondo = precisaRecorte({ ...(projeto || {}), fundo, cenas: (cenas || []).filter((c) => c.url),
    elementos, elementos3d, motion });
  // fundo em modo cenario: a URL do arquivo (biblioteca ou midia/ do projeto).
  // Memorizado: este objeto e dependencia do laco de desenho do Palco, e um
  // objeto novo a cada render reiniciava o laco (e piscava o <video> cru
  // por baixo) a cada timeupdate.
  const idProjeto = projeto?.id;
  const fundoPalco = useMemo(() => fundo?.modo === "cenario"
    ? { ...fundo, url: fundo.cenario_id
        ? `/api/cenarios/${encodeURIComponent(fundo.cenario_id)}/arquivo`
        : (fundo.arquivo && idProjeto
          ? `/api/projetos/${idProjeto}/arquivo/midia/${encodeURIComponent(fundo.arquivo)}` : null) }
    : fundo, [fundo, idProjeto]);
  // camadas atras/fundo no instante atual, prontas para o canvas do Palco.
  // A fonte e o MESMO src que a camada da frente usaria.
  const camadasAtras = compondo ? prepararCamadasAtras(
    { ...(projeto || {}), elementos, elementos3d, motion }, tempoAtual, baseL, baseA,
    (tipo, item) => {
      if (tipo === "elemento") {
        return { tipo: "imagem", src: item.arquivo
          ? `/api/projetos/${projeto?.id}/arquivo/midia/${encodeURIComponent(item.arquivo)}`
          : `/api/elemento.png?icone=${encodeURIComponent(item.icone)}`
            + `&cor=${String(item.cor).replace("#", "")}&tamanho=${Math.round(item.tamanho)}`
            + `&espessura=${item.espessura ?? 2.2}&sombra=${item.sombra ?? 0.45}` };
      }
      if (tipo === "motion") return item.url ? { tipo: "video", src: item.url } : null;
      if (tipo === "3d") return item.posterUrl ? { tipo: "imagem", src: item.posterUrl } : null;
      return null;
    }) : [];

  // caixas das camadas vivas neste instante, para as guias magneticas
  const outrasCaixas = useCallback((excluir) => {
    const fora = [];
    for (const el of elementos || []) {
      if (excluir === "elemento:" + el.id || tempoAtual < el.t0 || tempoAtual > el.t1) continue;
      const w = el.arquivo ? (el.escala ?? 0.8) : (el.tamanho ?? 180) / baseL;
      const h = el.arquivo ? w * 0.36 * (baseL / baseA) : (el.tamanho ?? 180) / baseA;
      fora.push({ x: el.x, y: el.y, w, h });
    }
    for (const el of elementos3d || []) {
      if (excluir === "3d:" + el.id || tempoAtual < el.t0 || tempoAtual > el.t1) continue;
      const w = el.escala ?? 0.42;
      fora.push({ x: el.x ?? 0.5, y: el.y ?? 0.32, w, h: w * (baseL / baseA) });
    }
    for (const m of motion || []) {
      if (excluir === "motion:" + m.id || tempoAtual < m.t0 || tempoAtual > m.t1) continue;
      const tam = tamDoMotion(m);
      fora.push({ x: m.x ?? m.props?.x ?? 0.5, y: m.y ?? m.props?.y ?? 0.3, w: tam[0], h: tam[1] });
    }
    if (excluir !== "marca" && marca?.ativa && marca.x != null) {
      fora.push({ x: marca.x, y: marca.y, w: 0.3, h: 0.05 });
    }
    if (excluir !== "legenda" && preset) {
      fora.push(caixaLegenda(preset, baseL, baseA, 2));
    }
    return fora;
  }, [elementos, elementos3d, motion, marca, preset, tempoAtual, baseL, baseA]);
  const rostoAgora = rosto ? caixaRostoEm(rosto, tempoAtual) : null;

  // a legenda e uma camada como as outras: a caixa de transformacao move e
  // redimensiona (mover = y_pct/desloc_x_pct; altura = tamanho da letra;
  // largura = margens). Sem rotacao: o ASS do render nao gira.
  const linhasLegenda = bloco ? Math.max(1, Math.ceil((bloco.palavras?.length || 1) / Math.max(1, preset?.max_palavras || 4)) ) : 1;
  const caixaLeg = preset ? caixaLegenda(presetTela, baseL, baseA, Math.min(2, linhasLegenda)) : null;

  const passoFrame = (d) => aoMudarTempo(Math.max(0, Math.min(dur, tempoAtual + d / fps)));

  return (
    <section className="flex min-h-0 min-w-0 flex-1 flex-col bg-[#0b0b0d]">
      {/* A barra de cima (zoom, previa, rosto, area segura, grade) foi para a
          mesma linha do transporte, la embaixo: ganha ~45 px de altura para o
          video. */}

      {/* palco */}
      <div ref={palco} className="relative grid min-h-0 flex-1 place-items-center overflow-hidden p-3"
        onMouseDown={() => aoSelecionar(null)}
        onDragOver={(e) => { if (e.dataTransfer?.types?.includes("application/x-vox-item")) { e.preventDefault(); e.dataTransfer.dropEffect = "copy"; } }}
        onDrop={(e) => {
          const bruto = e.dataTransfer?.getData("application/x-vox-item");
          if (!bruto) return;
          e.preventDefault();
          try { aoSoltar?.(JSON.parse(bruto), tempoAtual); } catch { /* item invalido: ignora */ }
        }}>
        <div className="relative overflow-hidden shadow-[0_0_0_1px_rgba(255,255,255,.07),0_18px_60px_rgba(0,0,0,.6)]"
          style={{ width: cx.l, height: cx.a }}>
          {urlVideo ? (
            <>
              {/* Com fundo trocado o <video> some de vista mas continua
                  tocando: ele vira a textura que alimenta o canvas. Por isso
                  trocar de fundo nao pausa nem recarrega nada. */}
              {/* O enquadramento vem de modoDoQuadro(), a MESMA funcao que
                  o filter_complex usa. Com object-cover fixo, uma gravacao
                  vertical indo para 16:9 aparecia cortada aqui e inteira no
                  MP4 -- ou o contrario, sem nada que explicasse. */}
              {/* zoom (global e por trecho, com tremor) e preto e branco:
                  as mesmas contas do zoompan/hue do render (zoom.js) */}
              {/* faixa de cima da tela dividida (cor do modelo); o <video>
                  e cortado/deslocado para a faixa de baixo (divisao.js) */}
              {divisao && !compondo && (
                <div data-faixa="dividida" className="pointer-events-none absolute left-0 top-0 w-full"
                  style={{ height: `${Number(divisao.altura) * 100}%`, background: `#${(divisao.cor || "0B0B0F").replace("#", "")}`,
                    ...(divisao.pessoa === "cima" ? { top: "auto", bottom: 0 } : {}) }} />
              )}
              {/* A1 desvinculada: o som sai deste <audio>, guiado por
                  `tocarEm` (mesma regra da exportação); o <video> fica mudo */}
              {a1Solto && <audio ref={audioA1} src={src} preload="auto" muted={!!mudo} data-a1-audio />}
              <video ref={guardarVideo} src={src} playsInline preload="auto" muted={!!mudo || a1Solto}
                style={{ ...estiloZoom(estadoZoom(projeto, tempoAtual)),
                  ...((divisao && !compondo) ? estiloPessoaDividida(enqDiv) : {}),
                  ...((divisao && !compondo && estadoZoom(projeto, tempoAtual).z !== 1)
                    ? { transform: `${estiloPessoaDividida(enqDiv).transform || ""} ${estiloZoom(estadoZoom(projeto, tempoAtual)).transform || ""}` } : {}) }}
                className={`h-full w-full bg-black ${
                  modoDoQuadro(projeto?.video?.largura, projeto?.video?.altura,
                    baseL, baseA, compondo) === "contain"
                    ? "object-contain" : "object-cover"}
                  ${compondo && palcoPronto ? "opacity-0" : ""}`} />
              <Palco video={video} fundo={fundoPalco} cenas={cenas} camadasAtras={camadasAtras}
                divisao={divisao ? { ...divisao, ...enqDiv } : null}
                zoom={estadoZoom(projeto, tempoAtual)}
                tempoAtual={tempoAtual} largura={cx.l} altura={cx.a}
                ativo={compondo} aoEstado={aoEstadoRecorte}
                aoPrimeiroQuadro={setPalcoPronto} />
            </>
          ) : (
            <div className="grid h-full w-full place-items-center bg-zinc-900 text-[11px] text-zinc-600">
              {semVideo}
            </div>
          )}

          {grade && (
            <div className="pointer-events-none absolute inset-0">
              {[33.33, 66.66].map((p) => (
                <div key={"v" + p} className="absolute top-0 bottom-0 w-px bg-white/15"
                  style={{ left: `${p}%` }} />
              ))}
              {[33.33, 66.66].map((p) => (
                <div key={"h" + p} className="absolute left-0 right-0 h-px bg-white/15"
                  style={{ top: `${p}%` }} />
              ))}
            </div>
          )}
          {areaSegura && (
            <div className="pointer-events-none absolute inset-0">
              <div className="absolute border border-dashed border-amber-300/35"
                style={{ left: "6%", right: "6%", top: "8%", bottom: "15%" }} />
            </div>
          )}

          {/* legenda premium: a cópia DOM do componente Remotion, na caixa do
              palco (cx.l × cx.a), escala = cx.l / 720 como na composição */}
          {premiumAtivo && premium?.pid === pid && (
            <LegendasPremium blocos={premium.blocos} fps={premium.fps}
              tempo={tempoAtual} largura={cx.l} altura={cx.a} />
          )}

          {/* legenda ao vivo */}
          {!preset?.premium && bloco && preset && projeto?.legenda?.ativa !== false && (
            <div style={estilosDoPreset(presetTela, escala, baseL)}
              className={preset.animacao === "fade" ? "vox-fade" : ""}
              key={`${bloco.inicio}-${preset.id}`}>
              {bloco.palavras.map((w, i) => {
                const prog = i < ativo ? 1 : i > ativo ? 0
                  : (tempoAtual - w.start) / Math.max(0.01, w.end - w.start);
                return (
                  <span key={i}
                    style={estiloPalavra(preset, escala, {
                      ativa: i === ativo, chave: ehChave(w.text), manual: !!w.destaque, progresso: prog,
                      indice: i, futura: i > ativo,
                    })}>
                    {w.text}{i < bloco.palavras.length - 1 ? " " : ""}
                  </span>
                );
              })}
            </div>
          )}

          {/* Estilo escolhido mas sem transcricao: a legenda simplesmente nao
              aparecia e nada na area do video explicava. O aviso fica AQUI,
              sobre o preview, porque e aqui que a falta e percebida. */}
          {preset && projeto?.legenda?.ativa !== false && !palavras?.length && (
            <button onClick={aoTranscrever}
              className="absolute inset-x-6 bottom-[22%] rounded-lg border
                border-amber-400/50 bg-amber-950/85 px-3 py-2.5 text-center
                backdrop-blur transition hover:bg-amber-900/85">
              <span className="block text-[11px] font-semibold text-amber-200">
                Falta transcrever para a legenda aparecer
              </span>
              <span className="mt-0.5 block text-[11px] leading-relaxed text-amber-200/70">
                O estilo já está escolhido. Clique para reconhecer a fala.
              </span>
            </button>
          )}

          {/* caixa de selecao da legenda */}
          {/* sem transcricao nao ha legenda: a caixa vazia sobre o rosto,
              com o rotulo LEGENDA, parecia defeito da interface */}
          {preset && bloco && caixaLeg && projeto?.legenda?.ativa !== false && (
            <CaixaTransformacao rotulo="legenda" palco={cx} formato={formato}
              caixa={{ ...caixaLeg, rot: 0 }}
              selecionada={selecao === "legenda"} aoSelecionar={() => aoSelecionar("legenda")}
              podeGirar={false} travada={!!preset.travado}
              aoMudar={(pt) => {
                const patch = presetDaCaixa({ x: pt.x, y: pt.y, w: pt.w, h: pt.h }, preset, baseL, baseA,
                  Math.min(2, linhasLegenda));
                if (pt.travado != null) patch.travado = pt.travado;
                aoMudarPreset(patch);
              }}
              outras={outrasCaixas("legenda")}>
              <div style={{ width: "100%", height: "100%" }} />
            </CaixaTransformacao>
          )}

          {/* Motion graphics (Remotion): o proprio WebM com alfa, parado no
              quadro certo. O Chrome toca VP9 com alfa; e o mesmo arquivo que
              o ffmpeg compoe no render. */}
          {(motion || []).map((m) => {
            if (!m.url || tempoAtual < m.t0 || tempoAtual > m.t1) return null;
            // o WebM e do tamanho da tela; mover = deslocar pela diferenca
            // entre a posicao atual e a que foi renderizada (props.x/y)
            // props = o que esta GRAVADO no WebM; x/y/escala/rot no item = o
            // que a pessoa quer. A diferenca e aplicada em CSS (deslocar,
            // girar e escalar em torno do ponto renderizado) enquanto a fila
            // re-renderiza; quando o novo WebM chega, props = item e a
            // diferenca vira zero. E a mesma conta que o Remotion faz.
            const px = m.props?.x ?? 0.5, py = m.props?.y ?? 0.3;
            const pe = m.props?.escala ?? 1, pr = m.props?.rot ?? 0;
            const esc = m.escala ?? pe, rot = m.rot ?? pr;
            const dx = ((m.x ?? px) - px), dy = ((m.y ?? py) - py);
            const an = estadoAnim(normalizarAnim(m, "motion"), tempoAtual - m.t0, m.t1 - m.t0);
            const tam = tamDoMotion(m);
            const pendente = m.estado === "fila" || m.estado === "renderizando";
            // atras da pessoa: o canvas do Palco desenha; aqui fica so a caixa
            const atras = compondo && profundidadeDe(m) !== "frente";
            return (
              <div key={m.id}>
                {!atras && <div style={{ position: "absolute", inset: 0, pointerEvents: "none",
                  translate: `${(dx + an.dx) * 100}% ${(dy + an.dy) * 100}%`,
                  transform: `rotate(${rot - pr}deg) scale(${esc / pe})`,
                  transformOrigin: `${px * 100}% ${py * 100}%`,
                  ...semTransform(estiloCss(an, cx.l, cx.a, 0)) }}>
                  <VideoMotion url={m.url} t={tempoAtual - m.t0} tocando={tocando} />
                </div>}
                <CaixaTransformacao rotulo={(pendente ? m.tipo + " (renderizando)" : m.tipo) + (atras ? " · atrás" : "")} palco={cx}
                  caixa={{ x: m.x ?? px, y: m.y ?? py, w: tam[0] * esc, h: tam[1] * esc, rot }}
                  selecionada={selecao === "motion:" + m.id} anim={an}
                  aoSelecionar={() => aoSelecionar("motion:" + m.id)}
                  aoMudar={(pt) => aoMudarMotion?.(m.id, {
                    ...(pt.x != null ? { x: pt.x, y: pt.y } : {}),
                    ...(pt.w != null ? { escala: Math.max(0.2, Math.min(3, pt.w / tam[0])) } : {}),
                    ...(pt.rot != null ? { rot: pt.rot } : {}),
                    ...(pt.travado != null ? { travado: pt.travado } : {}) })}
                  travada={!!m.travado}
                  outras={outrasCaixas("motion:" + m.id)} formato={formato}>
                  <div style={{ width: "100%", height: "100%" }} />
                </CaixaTransformacao>
              </div>
            );
          })}

          {/* Selos da serie (PARTE n / Continua): o mesmo WebM que a exportacao compoe. So
              aparecem; nao se arrastam nem se selecionam (a posicao e automatica). */}
          {selosNaTela(selos, tempoAtual).map((s) => (
            <div key={s.id} data-selo-previa={s.id} style={{ position: "absolute", inset: 0, pointerEvents: "none" }}>
              <VideoMotion url={s.url} t={tempoNoSelo(s, tempoAtual, projeto?.cortes, projeto?.video?.duracao || 0)} tocando={tocando} />
            </div>
          ))}

          {/* Elementos 3D: o poster (quadro do `parado` com o texto na face),
              no lugar e no tamanho em que o ffmpeg compoe os .webm. */}
          {(elementos3d || []).map((el) => {
            if (tempoAtual < el.t0 || tempoAtual > el.t1) return null;
            const an = estadoAnim(normalizarAnim(el, "3d"), tempoAtual - el.t0, el.t1 - el.t0);
            const w = el.escala ?? 0.42, h = w * (baseL / baseA);
            return (
              <CaixaTransformacao key={el.id} rotulo="3D" palco={cx}
                caixa={{ x: el.x ?? 0.5, y: el.y ?? 0.32, w, h, rot: el.rot ?? 0 }}
                selecionada={selecao === "3d:" + el.id}
                aoSelecionar={() => aoSelecionar("3d:" + el.id)}
                aoMudar={(pt) => aoMudar3d?.(el.id, { ...(pt.x != null ? { x: pt.x, y: pt.y } : {}),
                  ...(pt.w != null ? { escala: pt.w } : {}), ...(pt.rot != null ? { rot: pt.rot } : {}),
                  ...(pt.travado != null ? { travado: pt.travado } : {}) })}
                travada={!!el.travado} outras={outrasCaixas("3d:" + el.id)} formato={formato} anim={an}>
                {compondo && profundidadeDe(el) !== "frente"
                  ? <div style={{ width: "100%", height: "100%" }} />
                  : <div style={{ width: "100%", height: "100%", ...estiloCss(an, cx.l, cx.a, 0),
                    transform: `scale(${an.escala})` }}>
                    <TresDAnimado el={el} t={tempoAtual - el.t0} tocando={tocando} cheio />
                  </div>}
              </CaixaTransformacao>
            );
          })}

          {/* Elementos graficos. O <img> vem de /api/elemento.png, o MESMO
              PNG que o ffmpeg compoe no render -- nao e um desenho parecido
              feito em CSS. Por isso cor, espessura e sombra batem. */}
          {(elementos || []).map((el) => {
            if (tempoAtual < el.t0 || tempoAtual > el.t1) return null;
            const deArquivo = !!el.arquivo;
            const an = estadoAnim(normalizarAnim(el, deArquivo ? "imagem" : "icone"),
              tempoAtual - el.t0, el.t1 - el.t0);
            const w = deArquivo ? (el.escala ?? 0.8) : (el.tamanho ?? 180) / baseL;
            const h = deArquivo ? w * (el.proporcao ?? 0.36) * (baseL / baseA) : (el.tamanho ?? 180) / baseA;
            const esp = elEspiado && elEspiado.id === el.id;
            const src = deArquivo
              ? `/api/projetos/${projeto.id}/arquivo/midia/${encodeURIComponent(el.arquivo)}`
              : `/api/elemento.png?icone=${encodeURIComponent(el.icone)}`
                + `&cor=${String(el.cor).replace("#", "")}&tamanho=${Math.round(el.tamanho)}`
                + `&espessura=${el.espessura ?? 2.2}&sombra=${el.sombra ?? 0.45}`;
            return (
              <CaixaTransformacao key={el.id} palco={cx}
                rotulo={(deArquivo ? "imagem" : el.icone) + (compondo && profundidadeDe(el) !== "frente" ? " · atrás" : "")}
                caixa={{ x: el.x, y: el.y, w, h, rot: el.rot ?? 0 }}
                selecionada={selecao === "elemento:" + el.id}
                aoSelecionar={() => aoSelecionar("elemento:" + el.id)}
                aoMudar={(pt) => aoMudarElemento?.(el.id, {
                  ...(pt.x != null ? { x: pt.x, y: pt.y } : {}),
                  ...(pt.w != null ? (deArquivo ? { escala: pt.w } : { tamanho: Math.round(pt.w * baseL) }) : {}),
                  ...(pt.rot != null ? { rot: pt.rot } : {}),
                  ...(pt.travado != null ? { travado: pt.travado } : {}),   // mexeu a mao: trava
                })}
                travada={!!el.travado} outras={outrasCaixas("elemento:" + el.id)} formato={formato} anim={an}>
                {compondo && profundidadeDe(el) !== "frente" ? <div style={{ width: "100%", height: "100%" }} /> :
                <ImagemSegura draggable={false} src={src}
                  style={{ width: "100%", height: "100%", objectFit: deArquivo ? "contain" : "fill",
                    opacity: (el.opacidade ?? 1) * an.opacidade,
                    transform: `scale(${an.escala})`,
                    filter: an.desfoque > 0 ? `blur(${(an.desfoque * cx.l / 1080).toFixed(2)}px)` : "none",
                    clipPath: an.revelado < 1 ? `inset(0 ${((1 - an.revelado) * 100).toFixed(2)}% 0 0)` : "none",
                    pointerEvents: "none", outline: esp ? "2px dashed #34d399" : "none" }} />}
              </CaixaTransformacao>
            );
          })}

          {/* Marca d'agua: o mesmo objeto que o render le, desenhado em
              CSS pelo espelho de watermark.py. Arrastar troca de canto. */}
          {marca?.ativa && (marca.arroba || marca.logoUrl) && marcaVisivel(marca, tempoAtual) && !divisao && (
            <CaixaMarca marca={marca} escala={escala} palco={cx} formato={formato}
              tempoAtual={tempoAtual} duracao={projeto?.video?.duracao || 0}
              selecionada={selecao === "marca"} aoSelecionar={() => aoSelecionar("marca")}
              aoMudarMarca={aoMudarMarca} outras={outrasCaixas("marca")}>
              <span style={estiloMarca(marca, escala)}>
                {marca.estilo === "selo" && (
                  <span style={{
                    width: `${marca.tamanho * 0.34 * escala}px`,
                    height: `${marca.tamanho * 0.34 * escala}px`,
                    borderRadius: "999px", background: "#E0533D",
                    display: "inline-block", flexShrink: 0,
                  }} />
                )}
                {marca.estilo === "logo" && marca.logoUrl && (
                  <img src={marca.logoUrl} alt="" draggable={false}
                    style={{ height: `${marca.tamanho * 1.35 * escala}px` }} />
                )}
                {marca.instagram && marca.estilo !== "logo" && (
                  // glifo simplificado de camera, desenho nosso -- as MESMAS
                  // proporcoes de desenhar_instagram() em motor/watermark.py
                  <svg viewBox="0 0 100 100" data-glifo="instagram" aria-hidden="true"
                    style={{ width: `${marca.tamanho * escala}px`, height: `${marca.tamanho * escala}px`,
                      marginRight: `${marca.tamanho * 0.32 * escala}px`, flexShrink: 0 }}>
                    <rect x="4.5" y="4.5" width="91" height="91" rx="28" fill="none" stroke="currentColor" strokeWidth="9" />
                    <circle cx="50" cy="50" r="23" fill="none" stroke="currentColor" strokeWidth="9" />
                    <circle cx="72" cy="28" r="7" fill="currentColor" />
                  </svg>
                )}
                <span style={{ display: "inline-flex", flexDirection: "column" }}>
                  <span>{marca.arroba}</span>
                  {marca.sublinha && (
                    <span style={{ fontSize: `${marca.tamanho * 0.52 * escala}px`,
                                   opacity: 0.75, marginTop: `${4 * escala}px` }}>
                      {marca.sublinha}
                    </span>
                  )}
                </span>
              </span>
            </CaixaMarca>
          )}
          {/* trilha de rosto, quando a pessoa quer ver onde o layout acha que
              o rosto esta (Configuracao > mostrar rosto) */}
          {mostrarRosto && rostoAgora && (
            <div className="pointer-events-none absolute border-2 border-dashed border-sky-400/70" data-caixa="rosto"
              style={{ left: `${rostoAgora[0] * 100}%`, top: `${rostoAgora[1] * 100}%`,
                width: `${rostoAgora[2] * 100}%`, height: `${rostoAgora[3] * 100}%` }}>
              <span className="absolute -top-4 left-0 text-[11px] text-sky-300">rosto</span>
            </div>
          )}
          {/* Apagar o que esta selecionado, sem precisar ir ate a lista do
              painel. O botao segue a selecao, seja legenda, marca ou
              elemento. */}
          {selecao && (
            <button onClick={(e) => { e.stopPropagation(); aoApagarSelecao?.(); }}
              title="Apagar o selecionado (Delete)"
              className="absolute right-2 top-2 grid h-7 w-7 place-items-center
                rounded-full border border-red-400/60 bg-red-950/90 text-red-200
                shadow-lg transition hover:bg-red-600 hover:text-white">
              <Ic.Lixeira t={13} />
            </button>
          )}
        </div>
      </div>

      {/* parte do vídeo que já toca enquanto a cópia de edição é preparada */}
      {parcial && dur > 0 && (
        <div data-faixa-pronta className="relative h-1 w-full shrink-0 bg-zinc-800"
          title="Parte do vídeo que já pode ser reproduzida">
          <div className="h-full bg-emerald-400/35 transition-all"
            style={{ width: `${Math.min(100, Math.max(0, (Number(prontoAte) || 0) / dur * 100))}%` }} />
          <div className="absolute top-0 h-full w-0.5 bg-emerald-300"
            style={{ left: `${Math.min(100, Math.max(0, tempoAtual / dur * 100))}%` }} />
        </div>
      )}
      {/* transporte + controles do player numa linha so: [exibicao] [transporte] [guias].
          Em janela estreita a linha quebra (os grupos das pontas descem), como antes. */}
      <div className="flex shrink-0 flex-wrap items-center justify-center gap-x-3 gap-y-1 border-t border-zinc-800 px-3 py-2"
        data-barra-player>
      <div className="order-1 mr-auto flex min-w-0 items-center gap-2" data-exibicao>
        {/* O formato de saida se escolhe na Midia e em Propriedades. Aqui havia
            um seletor com UMA opcao que nao fazia nada (controle falso). */}
        {/* "100%" era igual a "Ajustar" (as duas multiplicam o tamanho que cabe
            por 1): so ficam as opcoes que mudam o tamanho de verdade. */}
        <Selecao valor={zoom} aoMudar={setZoom}
          opcoes={[{ v: "auto", r: "Ajustar à tela" }, { v: "0.75", r: "75% do ajuste" },
          { v: "0.5", r: "50% do ajuste" }]} />
        {/* A copia de edicao e o que o player mostra -- o controle fica aqui,
            ao lado do video, para ficar claro que e isto que muda a imagem na
            tela, e nao a qualidade do arquivo exportado. */}
        <Selecao valor={qualidade || "alta"} aoMudar={aoMudarQualidade}
          opcoes={[{ v: "rapida", r: "Prévia: leve" },
          { v: "equilibrada", r: "Prévia: equilibrada" },
          { v: "alta", r: "Prévia: alta" }]} />
        <button onClick={aoMostrarRosto} title={rosto ? "mostrar/esconder a caixa do rosto detectado" : "trilha de rosto ainda não calculada"}
          className={`shrink-0 rounded px-1.5 py-0.5 text-[11px] ${mostrarRosto ? "bg-sky-500/30 text-sky-200" : "text-zinc-500 hover:text-zinc-300"}`}>
          rosto{rosto ? "" : " ?"}
        </button>
        {refazendo && (
          <span className="shrink-0 text-[11px] text-emerald-400">refazendo…</span>
        )}
        {infoProxy?.largura && !refazendo && (
          <span className="truncate font-mono text-[11px] text-zinc-600"
            title="Resolução da cópia de edição. A exportação usa o arquivo original.">
            {infoProxy.largura}×{infoProxy.altura}
          </span>
        )}
      </div>
      <div className="order-2 flex items-center justify-center gap-2" data-transporte>
        <IconeBotao icone={Ic.Inicio} dica="Início" onClick={() => aoMudarTempo(0)} />
        <IconeBotao icone={Ic.Antes} dica="Frame anterior (←)" onClick={() => passoFrame(-1)} />
        <button onClick={() => aoTocar(!tocando)} title="Reproduzir (Espaço)"
          className="grid h-10 w-10 place-items-center rounded-full bg-emerald-500
            text-zinc-950 transition hover:bg-emerald-400">
          {tocando ? <Ic.Pause t={18} /> : <Ic.Play t={18} />}
        </button>
        <IconeBotao icone={Ic.Depois} dica="Próximo frame (→)" onClick={() => passoFrame(1)} />
        <IconeBotao icone={Ic.Fim} dica="Fim"
          onClick={() => aoMudarTempo(T.ultimoQuadro(cortes, dur, fps))} />
        {/* Contador em tempo de SAIDA: e a duracao que o MP4 vai ter. Antes
            mostrava o tempo da fonte (35,10s) enquanto o arquivo saia com
            34,1s, e nao havia como saber qual dos dois era o certo. */}
        <span className="ml-3 font-mono text-[11px] tabular-nums text-zinc-400"
          title="tempo do vídeo final, já sem os trechos cortados">
          {tempo(T.fonteParaSaida(tempoAtual, cortes, dur) ?? 0, true, fps)}
          <span className="text-zinc-600">
            {" "}/ {tempo(T.duracaoSaida(cortes, dur), true, fps)}
          </span>
        </span>
      </div>
      <div className="order-3 ml-auto flex items-center gap-1" data-guias>
        <IconeBotao icone={Ic.Alvo} dica="Área segura" ativo={areaSegura}
          onClick={() => setAreaSegura((v) => !v)} />
        <IconeBotao icone={Ic.Grade} dica="Grade" ativo={grade}
          onClick={() => setGrade((v) => !v)} />
      </div>
      </div>
    </section>
  );
}


/** Um WebM transparente do Remotion sincronizado com o video principal.
 *
 *  Tocando: `play()` e deixa correr (o drift em 3-4 s e invisivel).
 *  Parado ou arrastando: `currentTime` segue o cabecote. Erro de carga vira
 *  aviso por `registrarAviso`, nao um quadro preto calado. */
function VideoMotion({ url, t, tocando }) {
  const ref = useRef(null);
  useEffect(() => {
    const v = ref.current;
    if (!v) return;
    if (tocando) {
      if (v.paused) { v.currentTime = Math.max(0, t); v.play().catch(() => {}); }
    } else {
      if (!v.paused) v.pause();
      if (Math.abs(v.currentTime - t) > 0.04) v.currentTime = Math.max(0, t);
    }
  }, [t, tocando]);
  return (
    <video ref={ref} src={url} muted playsInline preload="auto"
      onError={() => avisarGlobal("não consegui carregar o motion graphics " + url.split("/").pop(), "erro")}
      style={{ position: "absolute", inset: 0, width: "100%", height: "100%",
               objectFit: "fill", pointerEvents: "none" }} />
  );
}


/**
 * Elemento 3D ANIMADO no preview: os mesmos três .webm com alfa que o
 * ffmpeg compõe (entrada → parado em loop → saída), no lugar e no tamanho
 * do render, com o texto desenhado na face pela geometria do .json
 * (centro da face + seno do loop). Antes era um poster parado.
 *
 * Mapa de tempo (igual a tres_d.filtros): entrada [0, de], parado
 * [de, dur-ds] em loop, saída [dur-ds, dur]. Enquanto o .json não chega, o
 * poster segura o lugar.
 */
function TresDAnimado({ el, t, tocando, cheio = false }) {
  const [meta, setMeta] = useState(null);
  useEffect(() => {
    let vivo = true;
    fetch(el.urls.json).then((r) => r.json()).then((d) => { if (vivo) setMeta(d); })
      .catch(() => { if (vivo) avisarGlobal("não consegui ler o elemento 3D " + el.elemento, "erro"); });
    return () => { vivo = false; };
  }, [el.urls.json, el.elemento]);
  const refs = { entrada: useRef(null), parado: useRef(null), saida: useRef(null) };

  const dur = el.t1 - el.t0;
  const de = meta?.clipes?.entrada?.duracao ?? 1.5;
  const ds = meta?.clipes?.saida?.duracao ?? 0.8;
  const loop = meta?.clipes?.parado?.duracao ?? 2.0;
  const tp1 = Math.max(de, dur - ds);
  const fase = t < de ? "entrada" : t < tp1 ? "parado" : "saida";
  const tLocal = fase === "entrada" ? t : fase === "parado" ? ((t - de) % loop) : (t - tp1);

  // sincroniza o <video> da fase ativa; os outros ficam pausados e ocultos
  useEffect(() => {
    for (const [nome, ref] of Object.entries(refs)) {
      const v = ref.current;
      if (!v) continue;
      if (nome !== fase) { if (!v.paused) v.pause(); continue; }
      if (tocando) {
        if (v.paused) { v.currentTime = Math.max(0, tLocal); v.play().catch(() => {}); }
      } else {
        if (!v.paused) v.pause();
        if (Math.abs(v.currentTime - tLocal) > 0.04) v.currentTime = Math.max(0, tLocal);
      }
    }
    // tLocal muda a cada quadro de propósito: é o relógio do elemento
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [fase, tLocal, tocando]);

  const estilo = cheio
    ? { position: "absolute", inset: 0, pointerEvents: "none" }
    : { position: "absolute", left: `${(el.x ?? 0.5) * 100}%`, top: `${(el.y ?? 0.32) * 100}%`,
        width: `${(el.escala ?? 0.42) * 100}%`, aspectRatio: "1 / 1",
        transform: "translate(-50%, -50%)", pointerEvents: "none" };
  // texto na face, só durante o parado (como no render)
  const mov = meta?.clipes?.parado?.movimento;
  const larguraEl = meta?.largura || 1080;
  let texto = null;
  if (el.texto && mov && fase === "parado") {
    const cy = mov.cy_centro + mov.coef_px * Math.sin(2 * Math.PI * tLocal / mov.periodo_s);
    texto = (
      <div style={{
        position: "absolute", left: `${(mov.cx / larguraEl) * 100}%`, top: `${(cy / larguraEl) * 100}%`,
        transform: "translate(-50%, -50%)",
        // 0.62 * altura da face, em fração do lado do elemento (container query do próprio quadrado)
        fontSize: `${(0.62 * mov.alt / larguraEl) * 100}cqw`,
        fontFamily: "'Montserrat ExtraBold', sans-serif", color: "#141414", lineHeight: 1,
        whiteSpace: "nowrap",
      }}>{el.texto}</div>
    );
  }
  return (
    <div style={{ ...estilo, containerType: "inline-size" }}>
      {["entrada", "parado", "saida"].map((nome) => (
        <video key={nome} ref={refs[nome]} src={el.urls[nome]} muted playsInline preload="auto"
          loop={nome === "parado"}
          onError={() => avisarGlobal("não consegui carregar o clipe 3D " + nome, "erro")}
          style={{ position: "absolute", inset: 0, width: "100%", height: "100%",
                   display: fase === nome ? "block" : "none" }} />
      ))}
      {texto}
      {!meta && el.posterUrl && (
        <ImagemSegura src={el.posterUrl} draggable={false}
          style={{ position: "absolute", inset: 0, width: "100%", height: "100%" }} />
      )}
    </div>
  );
}


// (w, h) em fracao do quadro de cada tipo de motion -- os mesmos valores de
// backend/motion_lib.py (`tam`); `card` e o antigo, mantido para projetos gravados
export const TAM_MOTION = {
  titulo: [0.9, 0.18], card_noticia: [0.9, 0.26], lower_third: [0.6, 0.12], contador: [0.7, 0.2],
  card: [0.86, 0.22], checklist: [0.8, 0.32], destaque: [0.3, 0.07], juridico: [0.35, 0.2], transicao: [1, 1],
  grafico: [0.9, 0.3], comparacao: [0.92, 0.3], linha_tempo: [0.92, 0.3],
};

/** (w, h) do motion em fração do quadro: os painéis (gráfico, comparação, linha do tempo) trazem o tamanho
 *  nas props (`largura_frac` x `altura_frac`, o que o Remotion desenhou); os outros usam a tabela do tipo. */
export function tamDoMotion(m) {
  const lf = Number(m?.props?.largura_frac), af = Number(m?.props?.altura_frac);
  const [w, h] = TAM_MOTION[m?.tipo] || [0.6, 0.15];
  return [lf > 0 ? lf : w, af > 0 ? af : h];
}

function semTransform(css) {
  // para camadas que ja posicionam por `translate` (motion): so opacidade/filtro/clip
  const { transform, ...resto } = css; void transform; return resto;
}

function caixaRostoEm(trilha, t) {
  const cx = trilha?.caixas; if (!cx?.length) return null;
  const fps = Number(trilha.amostras_por_s || 5);
  const p = Math.max(0, t * fps), i = Math.floor(p);
  if (i >= cx.length - 1) return cx[cx.length - 1];
  const a = cx[i], b = cx[i + 1];
  if (!a || !b) return a || b || null;
  const f = p - i;
  return [0, 1, 2, 3].map((d) => a[d] + (b[d] - a[d]) * f);
}

/** O @ aparece o tempo todo ou so nos `trechos` [[t0,t1],...] do projeto. */
function marcaVisivel(marca, t) {
  const tr = marca.trechos;
  if (!Array.isArray(tr) || !tr.length) return true;
  return tr.some(([a, b]) => t >= Number(a) && t <= Number(b));
}

/** Caixa de transformacao do @: posicao livre, tamanho (largura => `tamanho`),
 *  rotacao e entrada/saida como as outras camadas. */
function CaixaMarca({ marca, escala, palco, formato, tempoAtual, duracao, selecionada, aoSelecionar,
  aoMudarMarca, outras, children }) {
  const ref = useRef(null);
  const [medida, setMedida] = useState({ w: 0.2, h: 0.05 });
  useEffect(() => {
    const el = ref.current; if (!el || !palco.l) return;
    const r = el.getBoundingClientRect();
    setMedida({ w: Math.max(0.03, r.width / palco.l), h: Math.max(0.02, r.height / palco.a) });
  }, [marca.arroba, marca.tamanho, marca.estilo, marca.sublinha, marca.instagram, palco.l, palco.a]);
  // posicao: livre quando x/y existem; senao o canto do preset vira x/y
  const canto = cantoPadrao(marca.pos, medida);
  const x = marca.x ?? canto.x, y = marca.y ?? canto.y;
  // janela de tempo para a animacao: o trecho em que estamos (ou o video inteiro)
  const tr = (marca.trechos || []).find(([a, b]) => tempoAtual >= a && tempoAtual <= b) || [0, duracao || 1e9];
  const an = estadoAnim(normalizarAnim(marca, "marca"), tempoAtual - tr[0], tr[1] - tr[0]);
  return (
    <CaixaTransformacao rotulo="@" palco={palco} formato={formato}
      caixa={{ x, y, w: medida.w, h: medida.h, rot: marca.rot ?? 0 }}
      selecionada={selecionada} aoSelecionar={aoSelecionar} podeRedimensionar
      aoMudar={(pt) => aoMudarMarca({
        ...marca,
        ...(pt.x != null ? { x: pt.x, y: pt.y } : {}),
        ...(pt.w != null ? { tamanho: Math.max(14, Math.round((marca.tamanho || 34) * pt.w / medida.w)) } : {}),
        ...(pt.rot != null ? { rot: pt.rot } : {}),
        ...(pt.travado != null ? { travado: pt.travado } : {}),
      })}
      travada={!!marca.travado} outras={outras} anim={an}>
      <div ref={ref} style={{ display: "inline-block", ...estiloCss(an, palco.l, palco.a, 0),
        transform: `scale(${an.escala})` }}>
        {children}
      </div>
    </CaixaTransformacao>
  );
}

function cantoPadrao(pos, medida) {
  const sup = String(pos || "sup-esq").startsWith("sup");
  const esq = String(pos || "sup-esq").endsWith("esq");
  return { x: esq ? 0.08 + medida.w / 2 : 0.92 - medida.w / 2, y: sup ? 0.12 : 0.80 };
}
