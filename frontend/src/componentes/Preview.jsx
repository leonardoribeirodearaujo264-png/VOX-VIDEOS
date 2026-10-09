import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import * as Ic from "../icones.jsx";
import ImagemSegura from "./ImagemSegura.jsx";
import * as T from "../tempo.js";
import { modoDoQuadro } from "../layout.js";
import { IconeBotao, Selecao, tempo } from "../ui.jsx";
import {
  LARG, ALT, blocoEm, caixaMarca, ehChave, estiloPalavra, estilosDoPreset,
  indiceAtivo, montarBlocos,
} from "../legenda.js";
import Palco from "./Palco.jsx";
import { cantoMarca, estiloMarca } from "../marca.js";

const FORMATOS = { "9:16": 9 / 16, "16:9": 16 / 9, "1:1": 1 };

/** Palco do editor: video + legenda ao vivo + marca d'agua, tudo na mesma
 *  escala do render final (1080x1920 reduzido por um fator unico). */
export default function Preview({
  projeto, preset, palavras, urlVideo, aoMudarPreset, aoMudarMarca,
  selecao, aoSelecionar, tempoAtual, aoMudarTempo, tocando, aoTocar,
  fundo, cenas, marca, aoEstadoRecorte, aoTranscrever,
  elementos, elEspiado, aoMudarElemento, aoApagarSelecao,
  qualidade, aoMudarQualidade, refazendo, infoProxy,
}) {
  const video = useRef(null);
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
  const arraste = useRef(null);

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
      const { width, height } = el.getBoundingClientRect();
      if (!width || !height) return;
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

  // relogio: o video manda, a interface so acompanha
  useEffect(() => {
    const v = elVideo;
    if (!v) return;
    const t = () => aoMudarTempo(v.currentTime);
    const p = () => aoTocar(true);
    const s = () => aoTocar(false);
    v.addEventListener("timeupdate", t);
    v.addEventListener("play", p);
    v.addEventListener("pause", s);
    v.addEventListener("ended", s);
    return () => {
      v.removeEventListener("timeupdate", t);
      v.removeEventListener("play", p);
      v.removeEventListener("pause", s);
      v.removeEventListener("ended", s);
    };
  }, [elVideo, aoMudarTempo, aoTocar]);

  // quem comanda o play e o estado do app (atalho de teclado, botao, timeline)
  useEffect(() => {
    const v = elVideo;
    if (!v) return;
    if (tocando && v.paused) v.play().catch(() => aoTocar(false));
    if (!tocando && !v.paused) v.pause();
  }, [elVideo, tocando, aoTocar]);

  useEffect(() => {
    const v = elVideo;
    if (v && Math.abs(v.currentTime - tempoAtual) > 0.25) v.currentTime = tempoAtual;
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

  const blocos = palavras?.length && preset
    ? montarBlocos(palavras, preset.max_palavras) : [];
  const bloco = blocoEm(blocos, tempoAtual);
  const ativo = indiceAtivo(bloco, tempoAtual);
  // o canvas so entra quando ha algo para compor: sem isso o <video> aparece
  // direto e nao se paga nada pela segmentacao
  const compondo = (fundo?.modo && fundo.modo !== "nenhum")
    || (cenas || []).some((c) => c.url);

  // ---- arrastar legenda e marca ----
  const comecarArraste = useCallback((alvo, e, alvoEl) => {
    e.preventDefault();
    e.stopPropagation();
    aoSelecionar(alvo);
    const r = palco.current.getBoundingClientRect();
    arraste.current = {
      alvo, x0: e.clientX, y0: e.clientY, r,
      yPct: preset?.y_pct ?? 73, dxPct: preset?.desloc_x_pct ?? 0,
      ex: alvoEl?.x ?? 0.5, ey: alvoEl?.y ?? 0.3,
      mx: marca?.x ?? 0.5, my: marca?.y ?? 0.12,
    };
  }, [aoSelecionar, preset]);

  useEffect(() => {
    const mover = (e) => {
      const a = arraste.current;
      if (!a) return;
      const dyPct = ((e.clientY - a.y0) / cx.a) * 100;
      const dxPct = ((e.clientX - a.x0) / cx.l) * 100;
      if (a.alvo === "legenda") {
        // o deslocamento lateral so e linear ate a margem lateral do preset:
        // alem disso o ASS zera a margem oposta e o texto para de andar
        const limite = preset?.margem_lateral_pct ?? 6.3;
        // y_pct conta a partir do TOPO (MarginV = H - y_pct*H/100), entao
        // arrastar para baixo aumenta o valor: somar, nao subtrair
        aoMudarPreset({
          y_pct: Math.max(8, Math.min(92, a.yPct + dyPct)),
          desloc_x_pct: Math.max(-limite, Math.min(limite, a.dxPct + dxPct)),
        });
      } else if (a.alvo?.startsWith?.("elemento:")) {
        const id = a.alvo.slice(9);
        aoMudarElemento?.(id, {
          x: Math.max(0.03, Math.min(0.97, a.ex + dxPct / 100)),
          y: Math.max(0.03, Math.min(0.97, a.ey + dyPct / 100)),
        });
      } else if (a.alvo === "marca") {
        // antes a marca so pulava entre os quatro cantos; agora vai para
        // onde o usuario soltar, dentro da area util do Reels
        aoMudarMarca({
          x: Math.max(0.08, Math.min(0.92, a.mx + dxPct / 100)),
          y: Math.max(0.09, Math.min(0.80, a.my + dyPct / 100)),
        });
      }
    };
    const soltar = () => { arraste.current = null; };
    window.addEventListener("mousemove", mover);
    window.addEventListener("mouseup", soltar);
    return () => {
      window.removeEventListener("mousemove", mover);
      window.removeEventListener("mouseup", soltar);
    };
  }, [cx, aoMudarPreset, aoMudarMarca, aoMudarElemento, preset, marca]);

  const passoFrame = (d) => aoMudarTempo(Math.max(0, Math.min(dur, tempoAtual + d / fps)));

  return (
    <section className="flex min-h-0 min-w-0 flex-1 flex-col bg-[#0b0b0d]">
      {/* barra superior */}
      <div className="flex shrink-0 items-center gap-2 border-b border-zinc-800 px-3 py-1.5">
        <Selecao valor={formato} aoMudar={() => { }} opcoes={[{ v: formato, r: formato }]} />
        <Selecao valor={zoom} aoMudar={setZoom}
          opcoes={[{ v: "auto", r: "Ajustar" }, { v: "0.5", r: "50%" },
          { v: "0.75", r: "75%" }, { v: "1", r: "100%" }]} />
        {/* A copia de edicao e o que o player mostra -- o controle fica aqui,
            ao lado do video, para ficar claro que e isto que muda a imagem na
            tela, e nao a qualidade do arquivo exportado. */}
        <Selecao valor={qualidade || "alta"} aoMudar={aoMudarQualidade}
          opcoes={[{ v: "rapida", r: "Prévia: leve" },
          { v: "equilibrada", r: "Prévia: equilibrada" },
          { v: "alta", r: "Prévia: alta" }]} />
        {refazendo && (
          <span className="text-[10px] text-emerald-400">refazendo…</span>
        )}
        {infoProxy?.largura && !refazendo && (
          <span className="font-mono text-[10px] text-zinc-600"
            title="Resolução da cópia de edição. A exportação usa o arquivo original.">
            {infoProxy.largura}×{infoProxy.altura}
          </span>
        )}
        <div className="flex-1" />
        <IconeBotao icone={Ic.Alvo} dica="Área segura" ativo={areaSegura}
          onClick={() => setAreaSegura((v) => !v)} />
        <IconeBotao icone={Ic.Grade} dica="Grade" ativo={grade}
          onClick={() => setGrade((v) => !v)} />
      </div>

      {/* palco */}
      <div ref={palco} className="relative grid min-h-0 flex-1 place-items-center overflow-hidden p-3"
        onMouseDown={() => aoSelecionar(null)}>
        <div className="relative shadow-[0_0_0_1px_rgba(255,255,255,.07),0_18px_60px_rgba(0,0,0,.6)]"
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
              <video ref={guardarVideo} src={urlVideo} playsInline preload="auto"
                className={`h-full w-full bg-black ${
                  modoDoQuadro(projeto?.video?.largura, projeto?.video?.altura,
                    baseL, baseA, compondo) === "contain"
                    ? "object-contain" : "object-cover"}
                  ${compondo && palcoPronto ? "opacity-0" : ""}`} />
              <Palco video={video} fundo={fundo} cenas={cenas}
                tempoAtual={tempoAtual} largura={cx.l} altura={cx.a}
                ativo={compondo} aoEstado={aoEstadoRecorte}
                aoPrimeiroQuadro={setPalcoPronto} />
            </>
          ) : (
            <div className="grid h-full w-full place-items-center bg-zinc-900 text-[11px] text-zinc-600">
              gerando pré-visualização…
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

          {/* legenda ao vivo */}
          {bloco && preset && projeto?.legenda?.ativa !== false && (
            <div style={estilosDoPreset(preset, escala, baseL)}
              className={preset.animacao === "fade" ? "vox-fade" : ""}
              key={`${bloco.inicio}-${preset.id}`}>
              {bloco.palavras.map((w, i) => {
                const prog = i < ativo ? 1 : i > ativo ? 0
                  : (tempoAtual - w.start) / Math.max(0.01, w.end - w.start);
                return (
                  <span key={i}
                    style={estiloPalavra(preset, escala, {
                      ativa: i === ativo, chave: ehChave(w.text), manual: !!w.destaque, progresso: prog,
                      indice: i,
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
              <span className="mt-0.5 block text-[10px] leading-relaxed text-amber-200/70">
                O estilo já está escolhido. Clique para reconhecer a fala.
              </span>
            </button>
          )}

          {/* caixa de selecao da legenda */}
          {/* sem transcricao nao ha legenda: a caixa vazia sobre o rosto,
              com o rotulo LEGENDA, parecia defeito da interface */}
          {preset && bloco && projeto?.legenda?.ativa !== false && (
            <div onMouseDown={(e) => comecarArraste("legenda", e)}
              className={`absolute cursor-move rounded-sm transition-colors
                ${selecao === "legenda"
                  ? "border-2 border-emerald-400 bg-emerald-400/5"
                  : "border border-transparent hover:border-emerald-400/40"}`}
              style={{
                left: `${preset.margem_lateral_pct}%`,
                right: `${preset.margem_lateral_pct}%`,
                bottom: `${100 - preset.y_pct}%`,
                height: `${(preset.tamanho * 1.45 / baseA) * 100}%`,
                transform: `translateX(${(preset.desloc_x_pct || 0) * (baseL / 100) * escala}px)`,
              }}>
              {selecao === "legenda" && (
                <>
                  {["-top-1 -left-1", "-top-1 -right-1", "-bottom-1 -left-1", "-bottom-1 -right-1"]
                    .map((p) => (
                      <span key={p} className={`absolute h-2 w-2 rounded-sm bg-emerald-400 ${p}`} />
                    ))}
                  <span className="absolute -top-6 left-0 rounded bg-emerald-400 px-1.5 py-0.5
                    text-[9px] font-semibold text-zinc-950">LEGENDA</span>
                </>
              )}
            </div>
          )}

          {/* Elementos graficos. O <img> vem de /api/elemento.png, o MESMO
              PNG que o ffmpeg compoe no render -- nao e um desenho parecido
              feito em CSS. Por isso cor, espessura e sombra batem. */}
          {(elementos || []).map((el) => {
            const visivel = tempoAtual >= el.t0 - (el.transicao ?? 0.25)
              && tempoAtual <= el.t1 + (el.transicao ?? 0.25);
            if (!visivel) return null;
            const dentro = tempoAtual >= el.t0 && tempoAtual <= el.t1;
            const d = Math.max(0.05, el.transicao ?? 0.25);
            const op = (el.opacidade ?? 1) * (dentro ? 1
              : Math.max(0, 1 - Math.abs(tempoAtual - (tempoAtual < el.t0 ? el.t0 : el.t1)) / d));
            const lado = el.tamanho * escala;
            return (
              <ImagemSegura key={el.id} draggable={false}
                src={`/api/elemento.png?icone=${encodeURIComponent(el.icone)}`
                  + `&cor=${String(el.cor).replace("#", "")}&tamanho=${Math.round(el.tamanho)}`
                  + `&espessura=${el.espessura ?? 2.2}&sombra=${el.sombra ?? 0.45}`}
                onMouseDown={(e) => comecarArraste("elemento:" + el.id, e, el)}
                style={{
                  position: "absolute",
                  left: `${el.x * 100}%`, top: `${el.y * 100}%`,
                  width: lado, height: lado,
                  transform: "translate(-50%, -50%)",
                  opacity: op, cursor: "move",
                  outline: selecao === "elemento:" + el.id
                    ? "2px solid #34d399" : "none",
                }} />
            );
          })}

          {/* icone espiado no catalogo, sem entrar no projeto */}
          {elEspiado && (
            <ImagemSegura draggable={false}
              src={`/api/elemento.png?icone=${encodeURIComponent(elEspiado)}&cor=FFE600&tamanho=180`}
              className="pointer-events-none absolute"
              style={{
                left: "50%", top: "28%", width: 180 * escala, height: 180 * escala,
                transform: "translate(-50%, -50%)", opacity: 0.9,
              }} />
          )}

          {/* Marca d'agua: o mesmo objeto que o render le, desenhado em
              CSS pelo espelho de watermark.py. Arrastar troca de canto. */}
          {marca?.ativa && (marca.arroba || marca.logoUrl) && (
            <div onMouseDown={(e) => comecarArraste("marca", e)}
              style={cantoMarca(marca.pos, marca.x, marca.y)}
              className={`cursor-move rounded-full
                ${selecao === "marca" ? "ring-2 ring-emerald-400" : "hover:ring-1 hover:ring-emerald-400/50"}`}>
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

      {/* transporte */}
      <div className="flex shrink-0 items-center justify-center gap-2 border-t border-zinc-800 px-3 py-2">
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
    </section>
  );
}
