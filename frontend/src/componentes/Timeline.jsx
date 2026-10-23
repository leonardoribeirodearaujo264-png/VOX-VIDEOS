import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import * as Ic from "../icones.jsx";
import { IconeBotao, tempo } from "../ui.jsx";
import { montarBlocos } from "../legenda.js";
import { trechos as fatiar } from "../cortes.js";
import { assinaturas, novidades } from "../aovivo.js";
import MenuAdicionar from "./MenuAdicionar.jsx";
import FaixaSerie from "./FaixaSerie.jsx";
import { modalAberto } from "../modalAberto.js";
import { partesDaSerie } from "../serie.js";
import * as AT from "../audio_trechos.js";
import * as T from "../tempo.js";
import {
  ZOOM_MIN, avisoDeMidia, direcaoDaTecla, fatorDaRoda, planoLegivel, proximoZoom, scrollAoZoomar,
  scrollParaAgulha, zoomPorFator,
} from "../timelineZoom.js";

// Trilhas mais altas: com 44/30/26 as tres ficavam espremidas num notebook
// e a de legenda encostava na borda da janela.
// CC com 44 px: o texto do bloco de legenda ocupa ate 2 linhas (antes uma so,
// cortada). V1 e A1 cederam 10 px para isso caber SEM aumentar a timeline: com
// zoom a barra de rolagem de 9 px aparece e come o fundo da area (medido: 12 px
// a menos que o necessario com CC = 46 e V1/A1 = 58/38).
const ALTURA = { V1: 52, A1: 34, CC: 44, EL: 34 };

const BOTAO_ZOOM = `rounded-r1 border border-zinc-700 bg-zinc-800/70 px-2 py-1 text-[11px] text-zinc-300
  transition hover:bg-zinc-700 focus-visible:outline focus-visible:outline-2 focus-visible:outline-emerald-400`;
const DESATIVADO = "cursor-not-allowed opacity-40 hover:bg-zinc-800/70";

// Quanto tempo o destaque fica aceso. Curto demais e a pessoa pisca e perde;
// longo demais e, numa rodada de IA com oito acoes, a timeline fica acesa de
// ponta a ponta e o destaque deixa de destacar.
const DESTAQUE_MS = 1600;
const NENHUM = new Set();

/**
 * Acende o que acabou de mudar e apaga sozinho.
 *
 * A dependencia e a assinatura SERIALIZADA, nao o objeto: as listas da
 * timeline sao remontadas a cada render (`fatiar` devolve array novo), entao
 * comparar identidade reacenderia tudo a cada render e o destaque ficaria
 * permanentemente ligado -- que e o mesmo que nao existir.
 */
function useDestaque(atual, ms = DESTAQUE_MS) {
  const chave = JSON.stringify(atual);
  const anterior = useRef(null);
  const [acesos, setAcesos] = useState(NENHUM);
  const relogio = useRef(null);

  useEffect(() => {
    const antes = anterior.current;
    anterior.current = chave;
    // Primeira carga (abrir o projeto) nao acende nada: ali tudo e "novo", e
    // a timeline inteira piscando ao abrir nao informa coisa alguma.
    if (antes === null || antes === chave) return;
    const novos = novidades(JSON.parse(antes), JSON.parse(chave));
    if (!novos.length) return;
    setAcesos(new Set(novos));
    clearTimeout(relogio.current);
    relogio.current = setTimeout(() => setAcesos(NENHUM), ms);
  }, [chave, ms]);

  useEffect(() => () => clearTimeout(relogio.current), []);
  return acesos;
}

// Anel grosso em amarelo: destoa do azul dos cortes, do roxo do audio, do
// ambar dos elementos e do verde da selecao, entao nao se confunde com "este
// esta selecionado".
const ACESO = "ring-2 ring-amber-300 ring-offset-1 ring-offset-[#0d0d10] z-10";

/** Miniaturas (tira) e onda do audio: carregadas uma vez por projeto e
 *  refeitas quando o proxy muda. A timeline continua funcionando com os clipes
 *  lisos, mas a falha NAO some calada: `erroTira` / `erroOnda` dizem por que
 *  (a barra mostra o aviso). */
function useTiraEOnda(api, pid, proxyPronto) {
  const [tira, setTira] = useState(null);
  const [onda, setOnda] = useState(null);
  const [erroTira, setErroTira] = useState(null);
  const [erroOnda, setErroOnda] = useState(null);
  useEffect(() => {
    if (!api || !pid || !proxyPronto) {
      setTira(null); setOnda(null); setErroTira(null); setErroOnda(null);
      return undefined;
    }
    let vivo = true;
    // o proxy mudou: o que estava na tela e da versao antiga, e uma falha nova
    // nao pode aparecer ao lado de uma onda/tira velha
    setTira(null);
    setOnda(null);
    setErroTira(null);
    setErroOnda(null);
    // A rota /tira GERA a tira na hora; `pronta: false` e falha de verdade
    // (fonte ausente ou ffmpeg que nao conseguiu), nao "ainda gerando". Antes
    // a tela repetia o pedido 20 vezes (cada uma rodando o ffmpeg de novo) e
    // depois desistia calada.
    api.tira(pid).then((t) => {
      if (!vivo) return;
      if (t?.pronta) setTira(t);
      else setErroTira(t?.erro || "o VOX não conseguiu gerar; detalhes no log");
    }).catch((e) => { if (vivo) setErroTira(e?.message || "falha ao gerar"); });
    api.onda(pid).then((o) => { if (vivo && o?.picos?.length) setOnda(o); })
      .catch((e) => { if (vivo) setErroOnda(e?.message || "falha ao ler o áudio"); });
    return () => { vivo = false; };
  }, [api, pid, proxyPronto]);
  return { tira, onda, erroTira, erroOnda };
}

/** Timeline com regua, playhead e quatro trilhas. Os blocos de legenda sao os
 *  mesmos que o render vai desenhar: vem do agrupamento do preset, nao de uma
 *  lista separada que poderia sair de sincronia. */
export default function Timeline({
  projeto, preset, palavras, tempoAtual, aoMudarTempo, cortes, aoMudarCortes,
  selecao, aoSelecionar, ops, menu, api, trilhas, aoMudarTrilhas, aoSoltar, aoMais,
  // aoMudarAudio({audio_trechos, trilhas}): patch da trilha A1 desvinculada
  aoMudarAudio,
  // abre o diálogo "Adicionar parte n" (sem a prop, o botão não aparece)
  aoAdicionarParte,
}) {
  const faixa = useRef(null);
  const [larg, setLarg] = useState(900);
  const [larguraMedida, setLarguraMedida] = useState(false);
  const [zoom, setZoom] = useState(1);
  const dur = projeto?.video?.duracao || 1;
  const tr = { V1: {}, A1: {}, EL: {}, CC: {}, ...(trilhas || {}) };
  const { tira, onda, erroTira, erroOnda } = useTiraEOnda(api, projeto?.id, !!projeto?.etapas?.proxy);
  const avisoMidia = avisoDeMidia({ erroTira, erroOnda });

  // ---- zoom: a escala muda, mas o instante sob o mouse (ou o centro da vista)
  // continua no mesmo lugar da tela; a rolagem nova e aplicada DEPOIS do render,
  // quando a largura do conteudo ja e a nova.
  const zoomRef = useRef(zoom);            // o zoom "de agora", atualizado NA HORA (nao so no commit)
  const rolagemPendente = useRef(null);
  const manual = useRef(false);            // a pessoa mexeu: o zoom automatico sai de cena
  const rolouAMao = useRef(0);             // quando (ms) a pessoa rolou com a roda: a agulha nao puxa de volta
  const raiz = useRef(null);
  useLayoutEffect(() => {
    if (rolagemPendente.current !== null && faixa.current) {
      faixa.current.scrollLeft = rolagemPendente.current;
    }
    rolagemPendente.current = null;
  }, [zoom]);
  const mudarZoom = useCallback((valor, ancoraX) => {
    const el = faixa.current;
    const z0 = zoomRef.current;
    const z1 = typeof valor === "function" ? valor(z0) : valor;
    if (z1 === z0) return;                 // nada mudou (ja no limite): nao conta como "a pessoa mexeu"
    manual.current = true;
    zoomRef.current = z1;                  // dois eventos antes do commit (roda, tecla repetida) leem o certo
    if (el) {
      rolagemPendente.current = scrollAoZoomar({
        scrollLeft: el.scrollLeft, ancoraX: ancoraX ?? el.clientWidth / 2,
        pxAntes: (larg * z0) / dur, pxDepois: (larg * z1) / dur,
      });
    }
    setZoom(z1);
  }, [larg, dur]);
  const mudarZoomRef = useRef(mudarZoom);
  useEffect(() => { mudarZoomRef.current = mudarZoom; }, [mudarZoom]);

  // + e - aproximam e afastam (a dica dos botoes ja prometia): sem Ctrl, que e
  // o zoom do navegador, e sem tirar a tecla de quem esta digitando
  useEffect(() => {
    const aoTeclar = (e) => {
      if (modalAberto()) return;
      const d = direcaoDaTecla(e);
      if (!d) return;
      e.preventDefault();
      mudarZoomRef.current((z) => proximoZoom(z, d));
    };
    window.addEventListener("keydown", aoTeclar);
    return () => window.removeEventListener("keydown", aoTeclar);
  }, []);

  // Roda do mouse (listener nativo na timeline inteira: o do React e passivo e
  // nao deixaria impedir o zoom da pagina):
  //  - Ctrl + roda: zoom contino ancorado no ponteiro (o pinch do touchpad chega
  //    assim, com deltaY pequeno). Vale na timeline toda, nao so sobre a faixa:
  //    fora dela o navegador dava zoom na PAGINA inteira.
  //  - roda vertical sobre a faixa: rola na horizontal (a faixa so rola assim, e
  //    agora o projeto abre com zoom).
  useEffect(() => {
    const el = raiz.current;
    if (!el) return undefined;
    const aoRodar = (e) => {
      const f = faixa.current;
      if (!f) return;
      if (e.ctrlKey) {
        e.preventDefault();
        const fator = fatorDaRoda(e);
        if (fator === 1) return;
        const ancora = Math.min(f.clientWidth, Math.max(0, e.clientX - f.getBoundingClientRect().left));
        mudarZoomRef.current((z) => zoomPorFator(z, fator), ancora);
        return;
      }
      if (f.contains(e.target) && !e.deltaX && e.deltaY && f.scrollWidth > f.clientWidth) {
        e.preventDefault();
        f.scrollLeft += e.deltaMode === 1 ? e.deltaY * 16 : e.deltaY;
        rolouAMao.current = Date.now();
      }
    };
    el.addEventListener("wheel", aoRodar, { passive: false });
    return () => el.removeEventListener("wheel", aoRodar);
  }, []);

  useLayoutEffect(() => {
    const el = faixa.current;
    if (!el) return;
    // contentRect do proprio evento, e nao clientWidth lido depois: quando a
    // faixa monta escondida ou com largura zero, o clientWidth lido fora do
    // callback devolve o valor velho e a timeline fica numa escala errada --
    // 35s inteiros comprimidos em 18px, com uma marca so na regua.
    const medir = (w) => { if (w > 0) { setLarg(w); setLarguraMedida(true); } };
    medir(el.clientWidth);
    const ro = new ResizeObserver((entradas) => {
      for (const e of entradas) medir(e.contentRect.width);
    });
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  const px = (larg * zoom) / dur;          // pixels por segundo
  const emX = (t) => t * px;
  const emT = (x) => Math.max(0, Math.min(dur, x / px));

  const arrastando = useRef(false);
  const mover = useCallback((e) => {
    const r = faixa.current?.getBoundingClientRect();
    if (!r) return;
    aoMudarTempo(emT(e.clientX - r.left + faixa.current.scrollLeft));
  }, [px, dur]);

  useEffect(() => {
    const m = (e) => { if (arrastando.current) mover(e); };
    const u = () => { arrastando.current = false; };
    window.addEventListener("mousemove", m);
    window.addEventListener("mouseup", u);
    return () => {
      window.removeEventListener("mousemove", m);
      window.removeEventListener("mouseup", u);
    };
  }, [mover]);

  // A vista acompanha a agulha: tocando, ou indo para outro ponto pelo
  // transporte, ela nao pode sair da tela. Enquanto a pessoa arrasta a agulha
  // com o mouse nao rola (ela ja esta olhando para onde esta).
  useEffect(() => {
    const el = faixa.current;
    // quem rolou com a roda ha pouco esta olhando outro trecho: nao puxa de volta
    if (!el || arrastando.current || Date.now() - rolouAMao.current < 3000) return;
    const n = scrollParaAgulha({
      scrollLeft: el.scrollLeft, visivel: el.clientWidth,
      xAgulha: (tempoAtual * larg * zoomRef.current) / dur,
    });
    if (n !== null) el.scrollLeft = n;
    // so o instante dispara: no zoom a ancora (mouse/centro) manda, e puxar de
    // volta para a agulha desfaria a posicao que a pessoa escolheu
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [tempoAtual]);

  // passo da regua: o maior intervalo "redondo" que ainda deixa >=60px
  const passo = [0.5, 1, 2, 5, 10, 15, 30, 60, 120].find((s) => s * px >= 60) || 300;
  const marcas = [];
  for (let t = 0; t <= dur + 0.001; t += passo) marcas.push(t);

  // memo: o componente re-renderiza a cada tick da agulha e a conta (agrupar
  // palavras, ordenar duracoes) nao precisa se repetir
  const blocos = useMemo(
    () => (palavras?.length && preset ? montarBlocos(palavras, preset.max_palavras) : []),
    [palavras, preset]);
  const planoZoom = useMemo(() => planoLegivel({ blocos, larg, dur }), [blocos, larg, dur]);

  const faixas = fatiar(cortes, dur);
  const partesSerie = useMemo(
    () => (projeto?.serie?.pontos?.length ? partesDaSerie({ serie: projeto.serie, cortes, dur }) : []),
    [projeto?.serie, cortes, dur],
  );
  // sem isto o botao ficava habilitado em t=0 e simplesmente nao fazia nada
  const podeDividir = !tr.V1.travada && faixas.some(
    (c) => tempoAtual > c.inicio + 0.05 && tempoAtual < c.fim - 0.05);
  const v1Travada = !!tr.V1.travada;
  const elTravada = !!tr.EL.travada;

  // O que acabou de mudar. Com a IA editando, isto acende ação por ação --
  // os cortes aparecendo, o elemento entrando, a trilha de legenda trocando.
  const aceso = useDestaque(assinaturas(projeto, faixas, blocos));

  // Zoom legivel ao abrir o projeto: com o video inteiro na largura os blocos de
  // legenda ficavam com ~30 px (medido: 42 de 42 com o texto cortado). Vale uma
  // vez por projeto, depois de medir a faixa e de haver legenda, e sai de cena
  // assim que a pessoa mexe no zoom ("Ajustar" volta a ver o video todo). So
  // aplica quando DA para ler (video curto/medio): em video longo o zoom ideal
  // passa do teto, o bloco continuaria ilegivel e se perderia a visao geral.
  // Projeto novo comeca ajustado, nunca herda o zoom do anterior.
  const projetoDoZoom = useRef(null);
  const zoomAutomatico = useRef(false);
  const idProjeto = projeto?.id;
  const duracaoReal = projeto?.video?.duracao;
  useEffect(() => {
    if (projetoDoZoom.current !== idProjeto) {
      projetoDoZoom.current = idProjeto;
      zoomAutomatico.current = false;
      manual.current = false;
      rolagemPendente.current = null;
      if (zoomRef.current !== ZOOM_MIN) { zoomRef.current = ZOOM_MIN; setZoom(ZOOM_MIN); }
    }
    if (!idProjeto || !duracaoReal || !larguraMedida || manual.current || zoomAutomatico.current || !blocos.length) return;
    zoomAutomatico.current = true;                    // uma tentativa por projeto, aplicada ou nao
    if (!planoZoom.alcancado) return;
    zoomRef.current = planoZoom.zoom;
    // se a agulha nao esta no comeco (a timeline remontou), a vista vai para ela
    rolagemPendente.current = scrollParaAgulha({
      scrollLeft: 0, visivel: faixa.current?.clientWidth ?? larg,
      xAgulha: (tempoAtual * larg * planoZoom.zoom) / dur,
    }) ?? 0;
    setZoom(planoZoom.zoom);
    // so o projeto, a medida e a chegada da legenda disparam (nao o tick da agulha)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [idProjeto, duracaoReal, larguraMedida, blocos.length, larg, dur]);

  // botoes de zoom: estados e textos (o "Legivel" explica por que esta parado)
  const noAjuste = zoom === ZOOM_MIN;
  const noLegivel = planoZoom.alcancado && Math.abs(zoom - planoZoom.zoom) < 0.05;
  const legivelDesativado = !planoZoom.alcancado || noLegivel;
  const tituloLegivel = !blocos.length ? "Transcreva para ter legendas na timeline"
    : !planoZoom.alcancado ? "Vídeo longo: nem no zoom máximo o texto das legendas fica legível. Aproxime só onde precisar (Ctrl + roda)."
      : noLegivel ? "Já está no zoom em que dá para ler as legendas"
        : "Zoom em que o texto das legendas dá para ler";

  const mudarTrilha = (nome, campo) => aoMudarTrilhas?.({ ...tr, [nome]: { ...tr[nome], [campo]: !tr[nome][campo] } });

  // ------------------------------------------- A1 desvinculada (contrato §4)
  // A timeline mostra o tempo da FONTE; os trechos de áudio vivem no tempo da
  // SAÍDA (`em`). As conversões passam por tempo.js, as mesmas do preview.
  const desvinculada = !!tr.A1.desvinculada;
  const audioTr = projeto?.audio_trechos || [];
  const durSaida = T.duracaoSaida(cortes, dur);
  const [selA, setSelA] = useState(null);           // id do trecho de áudio
  const [arrasteA, setArrasteA] = useState(null);   // {id, x0, em0, em}
  const trechoSel = audioTr.find((t) => t.id === selA) || null;
  const tSaidaCursor = T.fonteParaSaida(tempoAtual, cortes, dur);
  const podeCortarA = desvinculada && tSaidaCursor != null
    && !!AT.cortarEm(audioTr, tSaidaCursor);
  const mudarAudio = (lista, trilhasNovas = tr) =>
    aoMudarAudio?.({ audio_trechos: lista, trilhas: trilhasNovas });
  const alternarVinculo = () => {
    if (!desvinculada) {
      // nasce igual aos cortes da V1: nada muda no som até a pessoa mexer
      mudarAudio(AT.desvincular(cortes, dur), { ...tr, A1: { ...tr.A1, desvinculada: true } });
    } else {
      mudarAudio(audioTr, { ...tr, A1: { ...tr.A1, desvinculada: false } });
      setSelA(null);
    }
  };
  const cortarAudio = () => {
    if (!podeCortarA) return;
    mudarAudio(AT.cortarEm(audioTr, tSaidaCursor));
  };
  const apagarAudio = () => {
    if (!desvinculada || !trechoSel) return;
    mudarAudio(AT.apagar(audioTr, trechoSel.id));
    setSelA(null);
  };
  // ref com as ações atuais: o atalho de teclado não reinscreve a cada render
  const acoesA = useRef({});
  acoesA.current = { alternarVinculo, cortarAudio, apagarAudio, pronto: !!aoMudarAudio };
  useEffect(() => {
    // fase de CAPTURA: roda antes do atalho do App (S = dividir V1,
    // Delete = excluir corte) e o impede de agir junto
    const tecla = (e) => {
      if (modalAberto()) return;
      const alvo = e.target;
      if (alvo && (alvo.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(alvo.tagName))) return;
      if (e.ctrlKey || e.metaKey || e.altKey || !acoesA.current.pronto) return;
      const k = e.key.toLowerCase();
      let f = null;
      if (k === "u" && !e.shiftKey) f = acoesA.current.alternarVinculo;
      else if (k === "s" && e.shiftKey) f = acoesA.current.cortarAudio;
      else if ((k === "delete" || k === "backspace") && e.shiftKey) f = acoesA.current.apagarAudio;
      if (!f) return;
      e.preventDefault();
      e.stopImmediatePropagation();
      f();
    };
    window.addEventListener("keydown", tecla, true);
    return () => window.removeEventListener("keydown", tecla, true);
  }, []);

  // arrastar um trecho de áudio na horizontal (só grava ao soltar: um patch)
  useEffect(() => {
    if (!arrasteA) return;
    const m = (e) => {
      const em = arrasteA.em0 + (e.clientX - arrasteA.x0) / px;
      const l = AT.mover(audioTr, arrasteA.id, em, durSaida);
      setArrasteA((a) => a && { ...a, em: l.find((t) => t.id === a.id)?.em ?? a.em0 });
    };
    const u = () => {
      const a = arrasteA;
      setArrasteA(null);
      if (a && Math.abs(a.em - a.em0) > 1e-4) mudarAudio(AT.mover(audioTr, a.id, a.em, durSaida));
    };
    window.addEventListener("mousemove", m);
    window.addEventListener("mouseup", u);
    return () => {
      window.removeEventListener("mousemove", m);
      window.removeEventListener("mouseup", u);
    };
  }, [arrasteA, audioTr, px, durSaida]);

  /** Pedaços na régua da FONTE de um trecho de áudio: a saída [em, fim]
   *  atravessa os cortes da V1, então vira um pedaço por corte. Cada pedaço
   *  leva o tempo da FONTE DO ÁUDIO (para desenhar a onda certa). */
  const pedacosA = (t) => {
    const em = arrasteA?.id === t.id ? arrasteA.em : t.em;
    const fim = em + (t.t1 - t.t0);
    const out = [];
    let acc = 0;
    for (const [a, b] of T.trechos(cortes, dur)) {
      const s0 = Math.max(em, acc);
      const s1 = Math.min(fim, acc + (b - a));
      if (s1 - s0 > 1e-4) {
        out.push({ x0: a + (s0 - acc), x1: a + (s1 - acc),
                   f0: t.t0 + (s0 - em), f1: t.t0 + (s1 - em) });
      }
      acc += b - a;
    }
    return out;
  };

  // soltar um item da biblioteca: entra no instante do ponto onde caiu
  const soltar = (e) => {
    const bruto = e.dataTransfer?.getData("application/x-vox-item");
    if (!bruto) return;
    e.preventDefault();
    const r = faixa.current?.getBoundingClientRect();
    const t = r ? emT(e.clientX - r.left + faixa.current.scrollLeft) : tempoAtual;
    try { aoSoltar?.(JSON.parse(bruto), t); } catch { /* item invalido */ }
  };

  const fundoTira = (c) => {
    if (!tira?.pronta) return undefined;
    // a tira tem uma miniatura por segundo, lado a lado; o clipe mostra o
    // trecho dele: desloca a imagem pelo inicio e escala pela densidade
    const escala = (px * tira.passo) / tira.larg;          // px da tela por px da tira
    return {
      backgroundImage: `url("${tira.url}")`,
      backgroundRepeat: "repeat-x",
      backgroundSize: `${tira.n * tira.larg * escala}px ${ALTURA.V1 - 2}px`,
      backgroundPosition: `${-emX(c.inicio)}px 0`,
    };
  };

  return (
    <section ref={raiz} className="flex h-full flex-col bg-[#0d0d10]" data-timeline>
      <div className="flex shrink-0 items-center gap-1.5 border-b border-zinc-800 px-3 py-1.5">
        {menu && <MenuAdicionar {...menu} />}
        <span className="mx-1 text-[11px] font-semibold uppercase tracking-[.14em] text-zinc-500">
          Timeline
        </span>
        {/* Conta o que esta aceso agora. Numa rodada de IA isto pisca a cada
            acao, e e o que diz "algo mudou" para quem estava olhando o
            preview em vez da timeline. */}
        {aceso.size > 0 && (
          <span className="rounded-full border border-amber-400/50 bg-amber-500/15
            px-2 py-0.5 text-[11px] font-semibold uppercase tracking-wider text-amber-200">
            {aceso.size} mudança{aceso.size === 1 ? "" : "s"} agora
          </span>
        )}
        {/* grupos: [adicionar] | [cortar] | [audio] | cursor | [zoom] */}
        <span className="mx-1 h-5 w-px bg-zinc-800" aria-hidden="true" />
        <IconeBotao icone={Ic.Tesoura}
          dica={v1Travada ? "Trilha de vídeo travada: destrave para cortar"
            : podeDividir ? "Dividir no cursor (S)"
              : "Mova o cursor para dentro de um trecho para poder dividir (S)"}
          onClick={ops.dividir} disabled={!podeDividir} />
        <IconeBotao icone={Ic.Lixeira} dica="Excluir trecho selecionado (Delete)"
          onClick={ops.excluir} disabled={v1Travada || !selecao?.startsWith?.("corte:")} />
        <button onClick={ops.ripple} disabled={v1Travada || !selecao?.startsWith?.("corte:")}
          title="Remove o trecho e puxa o resto para trás (R)"
          className="rounded-r1 border border-zinc-700 bg-zinc-800/70 px-2 py-1
            text-[11px] text-zinc-300 transition hover:bg-zinc-700
            disabled:opacity-30">Ripple</button>
        <button onClick={ops.definirInicio} disabled={v1Travada || tempoAtual >= dur - 0.3}
          title="Define o início do vídeo no cursor (I)"
          className="rounded-r1 border border-zinc-700 bg-zinc-800/70 px-2 py-1
            text-[11px] text-zinc-300 transition hover:bg-zinc-700
            disabled:opacity-30">Início aqui</button>
        <button onClick={ops.definirFim} disabled={v1Travada || tempoAtual <= 0.3}
          title="Define o fim do vídeo no cursor (O)"
          className="rounded-r1 border border-zinc-700 bg-zinc-800/70 px-2 py-1
            text-[11px] text-zinc-300 transition hover:bg-zinc-700
            disabled:opacity-30">Fim aqui</button>
        {aoAdicionarParte && (
          <button onClick={aoAdicionarParte} data-adicionar-parte
            title="Divide o vídeo em partes (PARTE 1, PARTE 2...) dentro da mesma edição"
            className="rounded-r1 border border-pink-800/70 bg-pink-950/30 px-2 py-1
              text-[11px] text-pink-200 transition hover:bg-pink-900/40">
            + Parte {Math.max(partesSerie.length, 1) + 1}
          </button>
        )}
        {cortes.length > 0 && (
          <button onClick={() => { aoMudarCortes([]); aoSelecionar(null); }} disabled={v1Travada}
            title="Volta o vídeo inteiro, sem cortes"
            className="rounded-r1 border border-zinc-700 px-2 py-1 text-[11px]
              text-zinc-400 hover:bg-zinc-800 disabled:opacity-30">Limpar cortes</button>
        )}
        {/* A1: áudio solto da V1 (contrato §4) */}
        {projeto?.video?.tem_audio && aoMudarAudio && (
          <div className="ml-1 flex items-center gap-1 border-l border-zinc-800 pl-2" data-a1-barra>
            <button onClick={alternarVinculo}
              title={desvinculada
                ? "Volta o áudio a seguir os cortes do vídeo (U)"
                : "Solta o áudio do vídeo para cortar, mover e ajustar à parte (U)"}
              className={`rounded-r1 border px-2 py-1 text-[11px] transition
                ${desvinculada ? "border-violet-400/60 bg-violet-500/15 text-violet-200 hover:bg-violet-500/25"
                  : "border-zinc-700 bg-zinc-800/70 text-zinc-300 hover:bg-zinc-700"}`}>
              {desvinculada ? "Vincular áudio" : "Desvincular áudio"}
            </button>
            {desvinculada && (
              <>
                <button onClick={cortarAudio} disabled={!podeCortarA}
                  title={podeCortarA ? "Cortar áudio no cursor (Shift+S)"
                    : "Ponha o cursor dentro de um trecho de áudio para cortar (Shift+S)"}
                  className="rounded-r1 border border-zinc-700 bg-zinc-800/70 px-2 py-1
                    text-[11px] text-zinc-300 transition hover:bg-zinc-700 disabled:opacity-30">
                  Cortar áudio</button>
                <button onClick={apagarAudio} disabled={!trechoSel}
                  title={trechoSel ? "Apagar trecho de áudio: vira silêncio (Shift+Delete)"
                    : "Clique num trecho da trilha A1 para apagar (Shift+Delete)"}
                  className="rounded-r1 border border-zinc-700 bg-zinc-800/70 px-2 py-1
                    text-[11px] text-zinc-300 transition hover:bg-zinc-700 disabled:opacity-30">
                  Apagar áudio</button>
                {trechoSel && (
                  <>
                    <label className="flex items-center gap-1 text-[11px] text-zinc-400"
                      title="Volume do trecho selecionado (0% a 200%)">
                      Vol
                      <input type="range" min={0} max={2} step={0.05} value={trechoSel.volume ?? 1}
                        onChange={(e) => mudarAudio(AT.volume(audioTr, trechoSel.id, Number(e.target.value)))}
                        className="w-20 accent-violet-400" data-a1-volume />
                      <span className="w-9 font-mono">{Math.round((trechoSel.volume ?? 1) * 100)}%</span>
                    </label>
                    <label className="flex items-center gap-1 text-[11px] text-zinc-400"
                      title="Fade de entrada do trecho, em segundos">
                      Entrada
                      <input type="number" min={0} step={0.1} value={trechoSel.fade_in || 0}
                        onChange={(e) => mudarAudio(AT.fades(audioTr, trechoSel.id, Number(e.target.value), null))}
                        className="w-12 rounded border border-zinc-700 bg-zinc-900 px-1 text-zinc-200" data-a1-fade-in />
                    </label>
                    <label className="flex items-center gap-1 text-[11px] text-zinc-400"
                      title="Fade de saída do trecho, em segundos">
                      Saída
                      <input type="number" min={0} step={0.1} value={trechoSel.fade_out || 0}
                        onChange={(e) => mudarAudio(AT.fades(audioTr, trechoSel.id, null, Number(e.target.value)))}
                        className="w-12 rounded border border-zinc-700 bg-zinc-900 px-1 text-zinc-200" data-a1-fade-out />
                    </label>
                  </>
                )}
              </>
            )}
          </div>
        )}
        <span className="ml-1 border-l border-zinc-800 pl-2 font-mono text-[11px] text-zinc-500" data-cursor-fonte
          title="Posição do cursor no vídeo ORIGINAL (tempo da fonte). Os cortes e a régua usam esse tempo; o transporte do player mostra o tempo da saída, já sem os trechos cortados.">
          cursor (fonte) {tempoAtual.toFixed(2)}s
        </span>
        {avisoMidia && (
          <span role="alert" data-aviso-midia className="truncate text-[11px] text-amber-300" title={avisoMidia}>
            {avisoMidia}
          </span>
        )}
        <div className="flex-1" />
        {/* zoom: Ajustar mostra o video todo; Legivel poe o bloco de legenda
            mediano em ~70 px. Ctrl + roda tambem aproxima e afasta. */}
        <div className="flex items-center gap-1 border-l border-zinc-800 pl-2" data-zoom-barra
          role="group" aria-label="Zoom da timeline">
          {/* aria-disabled (e nao `disabled`): o botao clicado nao some do foco
              do teclado; o clique e ignorado e o titulo diz por que */}
          <button type="button" aria-disabled={noAjuste}
            onClick={() => { if (!noAjuste) mudarZoom(ZOOM_MIN); }}
            title={noAjuste ? "Já está mostrando o vídeo inteiro" : "Mostra o vídeo inteiro na largura da timeline"}
            className={`${BOTAO_ZOOM} ${noAjuste ? DESATIVADO : ""}`}>Ajustar</button>
          <button type="button" aria-disabled={legivelDesativado}
            onClick={() => { if (!legivelDesativado) mudarZoom(planoZoom.zoom); }}
            title={tituloLegivel}
            className={`${BOTAO_ZOOM} ${legivelDesativado ? DESATIVADO : ""}`}>Legível</button>
          <IconeBotao icone={Ic.Menos} dica="Menos zoom (-, ou Ctrl + roda)"
            onClick={() => mudarZoom((z) => proximoZoom(z, -1))} />
          <span className="w-10 text-center font-mono text-[11px] text-zinc-500"
            aria-label={`Zoom atual: ${zoom.toFixed(1)} vezes`}>
            {zoom.toFixed(1)}x
          </span>
          <IconeBotao icone={Ic.Mais} dica="Mais zoom (+, ou Ctrl + roda)"
            onClick={() => mudarZoom((z) => proximoZoom(z, 1))} />
        </div>
      </div>

      {/* Clicar em qualquer ponto move o playhead, nao so na regua de 24px.
          Antes era preciso acertar a tira fina de cima: clicar na trilha so
          selecionava, o playhead ficava em zero e "Dividir" nao tinha onde
          cortar -- parecia que o botao estava quebrado. */}
      <div className="flex min-h-0 flex-1">
        {/* Coluna de rotulos: fica FORA da area rolavel, senao ela empurraria
            os clipes para a direita e a regua deixaria de bater com eles. */}
        <div className="w-[104px] shrink-0 border-r border-zinc-800 bg-[#0d0d10]">
          <div className="h-6 border-b border-zinc-800" />
          <div className="space-y-1 py-1.5">
            <Rotulo rotulo="V1" icone={Ic.Filme} altura={ALTURA.V1}
              botoes={[["travada", tr.V1.travada, Ic.Cadeado, Ic.CadeadoAberto, "Travar a trilha de vídeo (sem cortar nem mover)"]]}
              aoMudar={(c) => mudarTrilha("V1", c)} />
            <Rotulo rotulo="A1" icone={Ic.Onda} altura={ALTURA.A1}
              botoes={[["muda", tr.A1.muda, Ic.Mudo, Ic.Audio, "Mudo: sem som no preview e no vídeo exportado"]]}
              aoMudar={(c) => mudarTrilha("A1", c)} />
            <Rotulo rotulo="EL" icone={Ic.Faisca} altura={ALTURA.EL}
              botoes={[["oculta", tr.EL.oculta, Ic.OlhoFechado, Ic.Olho, "Ocultar os elementos (preview e exportação)"],
                       ["travada", tr.EL.travada, Ic.Cadeado, Ic.CadeadoAberto, "Travar os elementos (ninguém move)"]]}
              aoMudar={(c) => mudarTrilha("EL", c)} />
            <Rotulo rotulo="CC" icone={Ic.Texto} altura={ALTURA.CC}
              botoes={[["oculta", tr.CC.oculta, Ic.OlhoFechado, Ic.Olho, "Ocultar a legenda (preview e exportação)"]]}
              aoMudar={(c) => mudarTrilha("CC", c)} />
          </div>
        </div>

      <div ref={faixa} className="relative min-h-0 flex-1 overflow-x-auto overflow-y-hidden"
        onMouseDown={(e) => { arrastando.current = true; mover(e); }}
        onDragOver={(e) => { if (e.dataTransfer?.types?.includes("application/x-vox-item")) { e.preventDefault(); e.dataTransfer.dropEffect = "copy"; } }}
        onDrop={soltar}>
        <div className="relative" style={{ width: Math.max(larg, dur * px), minHeight: "100%" }}>
          {/* regua */}
          <div className="sticky top-0 z-20 h-6 cursor-pointer border-b border-zinc-800 bg-[#0d0d10]">
            {marcas.map((t) => (
              <div key={t} className="absolute top-0 h-full border-l border-zinc-700/70 pl-1
                font-mono text-[11px] leading-6 text-zinc-500" style={{ left: emX(t) }}>
                {tempo(t)}
              </div>
            ))}
          </div>

          <div className="space-y-1 px-0 py-1.5">
            {/* V1: o clipe mostra as miniaturas do proprio video */}
            <Trilha altura={ALTURA.V1} className={v1Travada ? "opacity-80" : ""}>
              {faixas.map((c, i) => (
                <div key={c.id}>
                  <div onMouseDown={() => aoSelecionar("corte:" + c.id)}
                    className={`absolute top-0 flex h-full items-end overflow-hidden rounded
                      border bg-sky-950 px-2 transition-shadow duration-200
                      ${selecao === "corte:" + c.id
                        ? "border-emerald-400 ring-1 ring-emerald-400"
                        : "border-sky-400/40 hover:border-sky-300"}
                      ${aceso.has("corte:" + c.id) ? ACESO : ""}`}
                    style={{ left: emX(c.inicio), width: Math.max(2, emX(c.fim - c.inicio)), ...fundoTira(c) }}
                    data-clipe={c.id}>
                    <span className="mb-0.5 truncate rounded bg-black/55 px-1 text-[11px] text-sky-100">
                      {projeto?.video?.arquivo}
                    </span>
                  </div>
                  {/* "+" entre segmentos: abre a biblioteca no instante da emenda */}
                  {i < faixas.length - 1 && aoMais && (
                    <button title={`Acrescentar algo em ${c.fim.toFixed(1)}s`}
                      onMouseDown={(e) => e.stopPropagation()}
                      onClick={(e) => { e.stopPropagation(); aoMais(c.fim); }}
                      className="absolute z-20 grid h-5 w-5 -translate-x-1/2 place-items-center rounded-full
                        border border-zinc-600 bg-zinc-900 text-emerald-300 hover:border-emerald-400"
                      style={{ left: emX(c.fim), top: (ALTURA.V1 - 20) / 2 }} data-mais={c.id}>
                      <Ic.Mais t={11} />
                    </button>
                  )}
                </div>
              ))}
            </Trilha>

            {/* A1: a onda do audio da fonte, cortada como o video */}
            <Trilha altura={ALTURA.A1} className={tr.A1.muda ? "opacity-40" : ""}>
              {projeto?.video?.tem_audio && desvinculada ? audioTr.flatMap((t) =>
                pedacosA(t).map((pd, j) => (
                  <div key={t.id + ":" + j} data-a1-trecho={t.id}
                    title={`Áudio ${t.t0.toFixed(2)}s–${t.t1.toFixed(2)}s da fonte · arraste para mover`}
                    onMouseDown={(e) => {
                      e.stopPropagation();
                      setSelA(t.id);
                      if (e.button === 0) setArrasteA({ id: t.id, x0: e.clientX, em0: t.em, em: t.em });
                    }}
                    className={`absolute top-0 h-full cursor-grab overflow-hidden rounded border
                      bg-violet-950/60 active:cursor-grabbing
                      ${selA === t.id ? "border-emerald-400 ring-1 ring-emerald-400"
                        : "border-violet-300/70 hover:border-violet-200"}`}
                    style={{ left: emX(pd.x0), width: Math.max(2, emX(pd.x1 - pd.x0)),
                             opacity: 0.5 + 0.5 * Math.min(1, t.volume ?? 1) }}>
                    {/* a onda é da FONTE DO ÁUDIO (f0..f1), não da V1 */}
                    {onda && <Onda onda={onda} inicio={pd.f0} fim={pd.f1} px={px} altura={ALTURA.A1 - 2} />}
                  </div>
                ))) : projeto?.video?.tem_audio ? faixas.map((c) => (
                <div key={c.id} className="absolute top-0 h-full overflow-hidden rounded border
                  border-violet-400/40 bg-violet-950/60"
                  style={{ left: emX(c.inicio), width: Math.max(2, emX(c.fim - c.inicio)) }}>
                  {onda && <Onda onda={onda} inicio={c.inicio} fim={c.fim} px={px} altura={ALTURA.A1 - 2} />}
                </div>
              )) : (
                <span className="pl-2 text-[11px] leading-[30px] text-zinc-600">
                  sem faixa de áudio
                </span>
              )}
              {(projeto?.analise?.silencios || []).map(([a, b], i) => (
                <div key={i} title={`silêncio ${a.toFixed(2)}s–${b.toFixed(2)}s`}
                  className="absolute top-0 h-full bg-red-500/25"
                  style={{ left: emX(a), width: Math.max(1, emX(b - a)) }} />
              ))}
            </Trilha>

            {/* Elementos: estavam no projeto mas nao na timeline, entao nao
                dava para ver quando cada um entra sem abrir o painel. */}
            <Trilha altura={ALTURA.EL} className={tr.EL.oculta ? "opacity-40" : ""}>
              {(projeto?.elementos || []).length === 0 && (projeto?.motion || []).length === 0
                && (projeto?.elementos3d || []).length === 0 && (projeto?.cenas || []).length === 0 && (
                <span className="pl-2 text-[11px] leading-[34px] text-zinc-600">
                  arraste um item das bibliotecas para cá, ou use o +
                </span>
              )}
              {/* Tela dividida: faixa fina no pé da trilha, só para ver quando a pessoa muda de lugar (vem da
                  versão da IA ou do pedido no chat). Não captura o mouse: as camadas ficam clicáveis por cima. */}
              {(projeto?.divisoes || []).map((d) => (
                <div key={"dv" + d.id} data-testid="faixa-divisao" aria-label="tela dividida"
                  title={`tela dividida ${d.t0.toFixed(1)}–${d.t1.toFixed(1)} s · pessoa ${d.pessoa === "cima" ? "em cima" : "embaixo"} · faixa de ${Math.round((d.altura || 0) * 100)}%`}
                  className="pointer-events-none absolute bottom-0 z-0 h-[5px] rounded-sm bg-sky-400/70"
                  style={{ left: emX(d.t0), width: Math.max(4, emX(d.t1 - d.t0)) }} />
              ))}
              {(projeto?.elementos || []).map((el) => (
                <div key={el.id} title={el.icone || el.arquivo}
                  onMouseDown={(e) => { e.stopPropagation(); if (!elTravada) aoSelecionar("elemento:" + el.id); }}
                  className={`absolute top-0 flex h-full items-center gap-1
                    overflow-hidden rounded-sm border px-1.5
                    transition-shadow duration-200
                    ${selecao === "elemento:" + el.id
                      ? "border-emerald-400 bg-emerald-500/25"
                      : "border-amber-400/40 bg-amber-500/20 hover:bg-amber-500/30"}
                    ${aceso.has("el:" + el.id) ? ACESO : ""}`}
                  style={{ left: emX(el.t0), width: Math.max(8, emX(el.t1 - el.t0)) }}>
                  <span className="truncate text-[11px] text-amber-100">
                    {el.icone || (el.arquivo?.startsWith("manchete_") ? "manchete" : "imagem")}
                  </span>
                </div>
              ))}
              {(projeto?.motion || []).map((m) => (
                <div key={m.id}
                  onMouseDown={(e) => { e.stopPropagation(); if (!elTravada) aoSelecionar("motion:" + m.id); }}
                  title={m.estado === "falhou" ? `${m.tipo}: ${m.erro || "render falhou"}`
                    : m.estado === "ok" ? m.tipo : `${m.tipo}: renderizando…`}
                  className={`absolute top-0 h-full overflow-hidden rounded-sm border px-1.5
                    transition-shadow duration-200
                    ${selecao === "motion:" + m.id ? "border-emerald-400 bg-emerald-500/25"
                      : m.estado === "falhou" ? "border-red-400/50 bg-red-500/20"
                      : m.estado === "ok" ? "border-fuchsia-400/40 bg-fuchsia-500/20"
                        : "border-fuchsia-400/30 bg-fuchsia-500/10 border-dashed"}
                    ${aceso.has("motion:" + m.id) ? ACESO : ""}`}
                  style={{ left: emX(m.t0), width: Math.max(8, emX(m.t1 - m.t0)) }}>
                  {m.estado !== "ok" && m.estado !== "falhou" && (
                    <span className="absolute inset-y-0 left-0 bg-fuchsia-400/25"
                      style={{ width: `${Math.round((m.progresso || 0) * 100)}%` }} />
                  )}
                  <span className="relative truncate text-[11px] leading-[34px] text-fuchsia-100">
                    {m.tipo === "lower_third" ? "lower third" : m.tipo}
                    {m.estado === "fila" ? " · na fila" : m.estado === "renderizando"
                      ? ` · ${Math.round((m.progresso || 0) * 100)}%` : m.estado === "falhou" ? " · falhou" : ""}
                  </span>
                </div>
              ))}
              {(projeto?.elementos3d || []).map((e) => (
                <div key={e.id} title={`${e.elemento} ${e.texto || ""}`}
                  onMouseDown={(ev) => { ev.stopPropagation(); if (!elTravada) aoSelecionar("3d:" + e.id); }}
                  className={`absolute top-0 h-full overflow-hidden rounded-sm border
                    border-violet-400/40 bg-violet-500/20 px-1.5
                    transition-shadow duration-200
                    ${selecao === "3d:" + e.id ? "border-emerald-400 bg-emerald-500/25" : ""}
                    ${aceso.has("3d:" + e.id) ? ACESO : ""}`}
                  style={{ left: emX(e.t0), width: Math.max(8, emX(e.t1 - e.t0)) }}>
                  <span className="truncate text-[11px] leading-[34px] text-violet-100">
                    3D {e.texto || e.elemento}
                  </span>
                </div>
              ))}
              {(projeto?.cenas || []).filter((c) => c.arquivo).map((c) => (
                <div key={c.id} title={c.arquivo}
                  className={`absolute top-0 h-full overflow-hidden rounded-sm border
                    border-sky-400/40 bg-sky-500/20 px-1.5
                    transition-shadow duration-200
                    ${aceso.has("cena:" + c.id) ? ACESO : ""}`}
                  style={{ left: emX(c.t0), width: Math.max(8, emX(c.t1 - c.t0)) }}>
                  <span className="truncate text-[11px] leading-[34px] text-sky-100">
                    {c.modo === "cobrir" ? "B-roll" : "cena"}
                  </span>
                </div>
              ))}
            </Trilha>

            {/* CC. O destaque e da TRILHA, nao de cada bloco: trocar o estilo
                muda os quarenta de uma vez, e acender todos nao diria mais
                do que acender a faixa. */}
            <Trilha altura={ALTURA.CC}
              className={`${aceso.has("legenda") ? ACESO + " rounded" : ""} ${tr.CC.oculta ? "opacity-40" : ""}`}>
              {blocos.length === 0 && (
                <span className="pl-2 text-[11px] leading-[42px] text-zinc-600">
                  transcreva para ver os blocos de legenda
                </span>
              )}
              {blocos.map((b, i) => (
                <div key={i} title={b.palavras.map((w) => w.text).join(" ")} data-bloco-legenda
                  onMouseDown={(e) => { e.stopPropagation(); aoMudarTempo(b.inicio); aoSelecionar("legenda"); }}
                  className="absolute top-0 h-full overflow-hidden rounded-sm border
                    border-emerald-400/40 bg-emerald-500/25 px-1 hover:bg-emerald-500/40"
                  style={{ left: emX(b.inicio), width: Math.max(2, emX(b.fim - b.inicio)) }}>
                  {/* ate 2 linhas; so vira reticencias quando o texto nao cabe
                      (o `truncate` antigo nao funcionava num span: cortava seco) */}
                  <span className="line-clamp-2 break-words pt-[5px] text-[11px] leading-[17px] text-emerald-100">
                    {b.palavras.map((w) => w.text).join(" ")}
                  </span>
                </div>
              ))}
            </Trilha>
          </div>

          {/* partes da serie: linhas nos pontos + chips "PARTE n" (so com 2 partes ou mais) */}
          <FaixaSerie partes={partesSerie} formato={projeto?.serie?.selo?.formato} emX={emX} aoIr={aoMudarTempo} />

          {/* playhead */}
          <div className="pointer-events-none absolute top-0 bottom-0 z-30 w-px bg-emerald-400"
            style={{ left: emX(tempoAtual) }}>
            <div className="absolute -left-[5px] top-0 h-2.5 w-2.5 rotate-45 bg-emerald-400" />
          </div>
        </div>
      </div>
      </div>
    </section>
  );
}

/** A onda de um clipe: um polígono simétrico a partir dos picos (0..1) da
 *  fonte entre `inicio` e `fim`. Um ponto por pico, no mesmo passo do
 *  envelope (50 ms); em zoom baixo o navegador simplifica sozinho. */
function Onda({ onda, inicio, fim, px, altura }) {
  const i0 = Math.max(0, Math.floor(inicio / onda.passo));
  const i1 = Math.min(onda.picos.length, Math.ceil(fim / onda.passo));
  if (i1 <= i0) return null;
  const w = Math.max(1, (fim - inicio) * px);
  const meio = altura / 2;
  const pts = [];
  for (let i = i0; i < i1; i++) {
    const x = ((i * onda.passo) - inicio) * px;
    pts.push([Math.max(0, x), Math.max(1, onda.picos[i] * meio * 0.95)]);
  }
  const cima = pts.map(([x, h]) => `${x.toFixed(1)},${(meio - h).toFixed(1)}`).join(" ");
  const baixo = pts.slice().reverse().map(([x, h]) => `${x.toFixed(1)},${(meio + h).toFixed(1)}`).join(" ");
  return (
    <svg width={w} height={altura} className="absolute left-0 top-0" preserveAspectRatio="none" aria-hidden="true">
      <polygon points={`${cima} ${baixo}`} fill="rgba(196, 160, 255, 0.55)" />
    </svg>
  );
}

/**
 * Faixa de conteudo de uma trilha. NAO desenha o rotulo.
 *
 * O rotulo saiu daqui de proposito. Antes ele era um irmao dentro da area
 * rolavel, entao os clipes comecavam deslocados enquanto a regua, o playhead
 * e o clique usavam a origem do container. Agora os rotulos ficam numa
 * coluna FORA da rolagem e tudo que mede tempo compartilha a mesma origem X.
 */
function Trilha({ altura, children, className = "" }) {
  return (
    <div className={`relative transition-shadow duration-200 ${className}`}
      style={{ height: altura }}>{children}</div>
  );
}

/** Rotulo fixo, na coluna de fora, com os botoes da trilha (travar, ocultar,
 *  mudo). A altura casa com a faixa correspondente. */
function Rotulo({ rotulo, icone: Ico, altura, botoes = [], aoMudar }) {
  return (
    <div className="flex items-center gap-1 px-2 text-[11px] font-semibold text-zinc-500" style={{ height: altura }}>
      <Ico t={11} /><span className="w-5">{rotulo}</span>
      <span className="flex-1" />
      {botoes.map(([campo, ligado, IcoOn, IcoOff, dica]) => {
        const I = ligado ? IcoOn : IcoOff;
        return (
          <button key={campo} title={dica} aria-pressed={!!ligado} onClick={() => aoMudar(campo)}
            data-trilha={`${rotulo}:${campo}`}
            className={`grid h-6 w-6 place-items-center rounded transition ${ligado ? "bg-amber-500/20 text-amber-300" : "text-zinc-500 hover:bg-zinc-800 hover:text-zinc-200"}`}>
            <I t={12} />
          </button>
        );
      })}
    </div>
  );
}
