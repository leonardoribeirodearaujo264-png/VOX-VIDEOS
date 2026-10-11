import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import * as Ic from "../icones.jsx";
import { IconeBotao, tempo } from "../ui.jsx";
import { montarBlocos } from "../legenda.js";
import { trechos as fatiar } from "../cortes.js";
import { assinaturas, novidades } from "../aovivo.js";
import MenuAdicionar from "./MenuAdicionar.jsx";

// Trilhas mais altas: com 44/30/26 as tres ficavam espremidas num notebook
// e a de legenda encostava na borda da janela.
const ALTURA = { V1: 58, A1: 38, CC: 34, EL: 34 };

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

// Anel grosso em amarelo: destoa do azul dos cortes, do violeta do audio, do
// ambar dos elementos e do verde da selecao, entao nao se confunde com "este
// esta selecionado".
const ACESO = "ring-2 ring-amber-300 ring-offset-1 ring-offset-[#0d0d10] z-10";

/** Timeline com regua, playhead e tres trilhas. Os blocos de legenda sao os
 *  mesmos que o render vai desenhar: vem do agrupamento do preset, nao de uma
 *  lista separada que poderia sair de sincronia. */
export default function Timeline({
  projeto, preset, palavras, tempoAtual, aoMudarTempo, cortes, aoMudarCortes,
  selecao, aoSelecionar, ops, menu,
}) {
  const faixa = useRef(null);
  const [larg, setLarg] = useState(900);
  const [zoom, setZoom] = useState(1);
  const dur = projeto?.video?.duracao || 1;

  useLayoutEffect(() => {
    const el = faixa.current;
    if (!el) return;
    // contentRect do proprio evento, e nao clientWidth lido depois: quando a
    // faixa monta escondida ou com largura zero, o clientWidth lido fora do
    // callback devolve o valor velho e a timeline fica numa escala errada --
    // 35s inteiros comprimidos em 18px, com uma marca so na regua.
    const medir = (w) => { if (w > 0) setLarg(w); };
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

  // passo da regua: o maior intervalo "redondo" que ainda deixa >=60px
  const passo = [0.5, 1, 2, 5, 10, 15, 30, 60, 120].find((s) => s * px >= 60) || 300;
  const marcas = [];
  for (let t = 0; t <= dur + 0.001; t += passo) marcas.push(t);

  const blocos = palavras?.length && preset
    ? montarBlocos(palavras, preset.max_palavras) : [];

  const faixas = fatiar(cortes, dur);
  // sem isto o botao ficava habilitado em t=0 e simplesmente nao fazia nada
  const podeDividir = faixas.some(
    (c) => tempoAtual > c.inicio + 0.05 && tempoAtual < c.fim - 0.05);

  // O que acabou de mudar. Com a IA editando, isto acende ação por ação --
  // os cortes aparecendo, o elemento entrando, a trilha de legenda trocando.
  const aceso = useDestaque(assinaturas(projeto, faixas, blocos));

  return (
    <section className="flex h-full flex-col bg-[#0d0d10]">
      <div className="flex shrink-0 items-center gap-1.5 border-b border-zinc-800 px-3 py-1.5">
        {menu && <MenuAdicionar {...menu} />}
        <span className="mx-1 text-[10px] font-semibold uppercase tracking-[.14em] text-zinc-500">
          Timeline
        </span>
        {/* Conta o que esta aceso agora. Numa rodada de IA isto pisca a cada
            acao, e e o que diz "algo mudou" para quem estava olhando o
            preview em vez da timeline. */}
        {aceso.size > 0 && (
          <span className="rounded-full border border-amber-400/50 bg-amber-500/15
            px-2 py-0.5 text-[9px] font-semibold uppercase tracking-wider text-amber-200">
            {aceso.size} mudança{aceso.size === 1 ? "" : "s"} agora
          </span>
        )}
        <IconeBotao icone={Ic.Tesoura}
          dica={podeDividir ? "Dividir no playhead (S)"
            : "Mova o playhead para dentro de um trecho para poder dividir"}
          onClick={ops.dividir} disabled={!podeDividir} />
        <IconeBotao icone={Ic.Lixeira} dica="Excluir trecho selecionado (Delete)"
          onClick={ops.excluir} disabled={!selecao?.startsWith?.("corte:")} />
        <button onClick={ops.ripple} disabled={!selecao?.startsWith?.("corte:")}
          title="Remove o trecho e puxa o resto para trás"
          className="rounded-md border border-zinc-700 bg-zinc-800/70 px-2 py-1
            text-[10px] text-zinc-300 transition hover:bg-zinc-700
            disabled:opacity-30">Ripple</button>
        <button onClick={ops.definirInicio} disabled={tempoAtual >= dur - 0.3}
          title="Define o início do vídeo no playhead"
          className="rounded-md border border-zinc-700 bg-zinc-800/70 px-2 py-1
            text-[10px] text-zinc-300 transition hover:bg-zinc-700
            disabled:opacity-30">Início aqui</button>
        <button onClick={ops.definirFim} disabled={tempoAtual <= 0.3}
          title="Define o fim do vídeo no playhead"
          className="rounded-md border border-zinc-700 bg-zinc-800/70 px-2 py-1
            text-[10px] text-zinc-300 transition hover:bg-zinc-700
            disabled:opacity-30">Fim aqui</button>
        {cortes.length > 0 && (
          <button onClick={() => { aoMudarCortes([]); aoSelecionar(null); }}
            className="rounded-md border border-zinc-700 px-2 py-1 text-[10px]
              text-zinc-400 hover:bg-zinc-800">Limpar cortes</button>
        )}
        <span className="font-mono text-[10px] text-zinc-500">
          corte em {tempoAtual.toFixed(2)}s
        </span>
        <div className="flex-1" />
        <IconeBotao icone={Ic.Menos} dica="Menos zoom"
          onClick={() => setZoom((z) => Math.max(1, z / 1.6))} />
        <span className="w-10 text-center font-mono text-[10px] text-zinc-500">
          {zoom.toFixed(1)}x
        </span>
        <IconeBotao icone={Ic.Mais} dica="Mais zoom"
          onClick={() => setZoom((z) => Math.min(40, z * 1.6))} />
      </div>

      {/* Clicar em qualquer ponto move o playhead, nao so na regua de 24px.
          Antes era preciso acertar a tira fina de cima: clicar na trilha so
          selecionava, o playhead ficava em zero e "Dividir" nao tinha onde
          cortar -- parecia que o botao estava quebrado. */}
      <div className="flex min-h-0 flex-1">
        {/* Coluna de rotulos: fica FORA da area rolavel, senao ela empurraria
            os clipes 52px para a direita e a regua deixaria de bater com eles. */}
        <div className="w-[52px] shrink-0 border-r border-zinc-800 bg-[#0d0d10]">
          <div className="h-6 border-b border-zinc-800" />
          <div className="space-y-1 py-1.5">
            <Rotulo rotulo="V1" icone={Ic.Filme} altura={ALTURA.V1} />
            <Rotulo rotulo="A1" icone={Ic.Onda} altura={ALTURA.A1} />
            <Rotulo rotulo="EL" icone={Ic.Faisca} altura={ALTURA.EL} />
            <Rotulo rotulo="CC" icone={Ic.Texto} altura={ALTURA.CC} />
          </div>
        </div>

      <div ref={faixa} className="relative min-h-0 flex-1 overflow-x-auto overflow-y-hidden"
        onMouseDown={(e) => { arrastando.current = true; mover(e); }}>
        <div className="relative" style={{ width: Math.max(larg, dur * px), minHeight: "100%" }}>
          {/* regua */}
          <div className="sticky top-0 z-20 h-6 cursor-pointer border-b border-zinc-800 bg-[#0d0d10]">
            {marcas.map((t) => (
              <div key={t} className="absolute top-0 h-full border-l border-zinc-700/70 pl-1
                font-mono text-[9px] leading-6 text-zinc-500" style={{ left: emX(t) }}>
                {tempo(t)}
              </div>
            ))}
          </div>

          <div className="space-y-1 px-0 py-1.5">
            {/* V1 */}
            <Trilha altura={ALTURA.V1}>
              {faixas.map((c) => (
                <div key={c.id} onMouseDown={() => aoSelecionar("corte:" + c.id)}
                  className={`absolute top-0 flex h-full items-center overflow-hidden rounded
                    border bg-gradient-to-b from-sky-500/35 to-sky-600/25 px-2
                    transition-shadow duration-200
                    ${selecao === "corte:" + c.id
                      ? "border-emerald-400 ring-1 ring-emerald-400"
                      : "border-sky-400/40 hover:border-sky-300"}
                    ${aceso.has("corte:" + c.id) ? ACESO : ""}`}
                  style={{ left: emX(c.inicio), width: Math.max(2, emX(c.fim - c.inicio)) }}>
                  <span className="truncate text-[10px] text-sky-100">
                    {projeto?.video?.arquivo}
                  </span>
                </div>
              ))}
            </Trilha>

            {/* A1 */}
            <Trilha altura={ALTURA.A1}>
              {projeto?.video?.tem_audio ? faixas.map((c) => (
                <div key={c.id} className="absolute top-0 h-full rounded border
                  border-violet-400/40 bg-gradient-to-b from-violet-500/30 to-violet-600/20"
                  style={{ left: emX(c.inicio), width: Math.max(2, emX(c.fim - c.inicio)) }} />
              )) : (
                <span className="pl-2 text-[10px] leading-[30px] text-zinc-600">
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
            <Trilha altura={ALTURA.EL}>
              {(projeto?.elementos || []).length === 0 && (
                <span className="pl-2 text-[10px] leading-[34px] text-zinc-600">
                  use o + para acrescentar ícones, cenas e B-roll
                </span>
              )}
              {(projeto?.elementos || []).map((el) => (
                <div key={el.id} title={el.icone || el.arquivo}
                  onMouseDown={(e) => { e.stopPropagation(); aoSelecionar("elemento:" + el.id); }}
                  className={`absolute top-0 flex h-full items-center gap-1
                    overflow-hidden rounded-sm border px-1.5
                    transition-shadow duration-200
                    ${selecao === "elemento:" + el.id
                      ? "border-emerald-400 bg-emerald-500/25"
                      : "border-amber-400/40 bg-amber-500/20 hover:bg-amber-500/30"}
                    ${aceso.has("el:" + el.id) ? ACESO : ""}`}
                  style={{ left: emX(el.t0), width: Math.max(8, emX(el.t1 - el.t0)) }}>
                  <span className="truncate text-[9px] text-amber-100">
                    {el.icone || (el.arquivo?.startsWith("manchete_") ? "manchete" : "imagem")}
                  </span>
                </div>
              ))}
              {(projeto?.motion || []).map((m) => (
                <div key={m.id}
                  title={m.estado === "falhou" ? `${m.tipo}: ${m.erro || "render falhou"}`
                    : m.estado === "ok" ? m.tipo : `${m.tipo}: renderizando…`}
                  className={`absolute top-0 h-full overflow-hidden rounded-sm border px-1.5
                    transition-shadow duration-200
                    ${m.estado === "falhou" ? "border-red-400/50 bg-red-500/20"
                      : m.estado === "ok" ? "border-fuchsia-400/40 bg-fuchsia-500/20"
                        : "border-fuchsia-400/30 bg-fuchsia-500/10 border-dashed"}
                    ${aceso.has("motion:" + m.id) ? ACESO : ""}`}
                  style={{ left: emX(m.t0), width: Math.max(8, emX(m.t1 - m.t0)) }}>
                  {m.estado !== "ok" && m.estado !== "falhou" && (
                    <span className="absolute inset-y-0 left-0 bg-fuchsia-400/25"
                      style={{ width: `${Math.round((m.progresso || 0) * 100)}%` }} />
                  )}
                  <span className="relative truncate text-[9px] leading-[34px] text-fuchsia-100">
                    {m.tipo === "lower_third" ? "lower third" : m.tipo}
                    {m.estado === "fila" ? " · na fila" : m.estado === "renderizando"
                      ? ` · ${Math.round((m.progresso || 0) * 100)}%` : m.estado === "falhou" ? " · falhou" : ""}
                  </span>
                </div>
              ))}
              {(projeto?.elementos3d || []).map((e) => (
                <div key={e.id} title={`${e.elemento} ${e.texto || ""}`}
                  className={`absolute top-0 h-full overflow-hidden rounded-sm border
                    border-violet-400/40 bg-violet-500/20 px-1.5
                    transition-shadow duration-200
                    ${aceso.has("3d:" + e.id) ? ACESO : ""}`}
                  style={{ left: emX(e.t0), width: Math.max(8, emX(e.t1 - e.t0)) }}>
                  <span className="truncate text-[9px] leading-[34px] text-violet-100">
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
                  <span className="truncate text-[9px] leading-[34px] text-sky-100">
                    {c.modo === "cobrir" ? "B-roll" : "cena"}
                  </span>
                </div>
              ))}
            </Trilha>

            {/* CC. O destaque e da TRILHA, nao de cada bloco: trocar o estilo
                muda os quarenta de uma vez, e acender todos nao diria mais
                do que acender a faixa. */}
            <Trilha altura={ALTURA.CC}
              className={aceso.has("legenda") ? ACESO + " rounded" : ""}>
              {blocos.length === 0 && (
                <span className="pl-2 text-[10px] leading-[26px] text-zinc-600">
                  transcreva para ver os blocos de legenda
                </span>
              )}
              {blocos.map((b, i) => (
                <div key={i} title={b.palavras.map((w) => w.text).join(" ")}
                  onMouseDown={(e) => { e.stopPropagation(); aoMudarTempo(b.inicio); }}
                  className="absolute top-0 h-full overflow-hidden rounded-sm border
                    border-emerald-400/40 bg-emerald-500/25 px-1 hover:bg-emerald-500/40"
                  style={{ left: emX(b.inicio), width: Math.max(2, emX(b.fim - b.inicio)) }}>
                  <span className="truncate text-[9px] leading-[24px] text-emerald-100">
                    {b.palavras.map((w) => w.text).join(" ")}
                  </span>
                </div>
              ))}
            </Trilha>
          </div>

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

/**
 * Faixa de conteudo de uma trilha. NAO desenha o rotulo.
 *
 * O rotulo saiu daqui de proposito. Antes ele era um irmao de 52px dentro da
 * area rolavel, entao os clipes comecavam 52px a direita enquanto a regua, o
 * playhead e o clique usavam a origem do container. Eram dois sistemas de
 * coordenadas: um item em t=0 aparecia sob a marca de 1,5s (em zoom 1x), e o
 * erro em segundos mudava com o zoom. Agora os rotulos ficam numa coluna
 * FORA da rolagem e tudo que mede tempo compartilha a mesma origem X.
 */
function Trilha({ altura, children, className = "" }) {
  return (
    <div className={`relative transition-shadow duration-200 ${className}`}
      style={{ height: altura }}>{children}</div>
  );
}

/** Rotulo fixo, na coluna de fora. A altura casa com a faixa correspondente. */
function Rotulo({ rotulo, icone: Ico, altura }) {
  return (
    <div className="flex items-center gap-1 px-2 text-[10px] font-semibold
      text-zinc-500" style={{ height: altura }}>
      <Ico t={11} />{rotulo}
    </div>
  );
}
