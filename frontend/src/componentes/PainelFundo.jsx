import { useEffect, useRef, useState } from "react";
import * as Ic from "../icones.jsx";
import { Botao, Linha, Secao, Slider, SeletorCor } from "../ui.jsx";
import { modoDe } from "../layout.js";

const MODOS = [
  { v: "nenhum", r: "Original", d: "Mantém o fundo da gravação." },
  { v: "desfoque", r: "Desfocar", d: "Mantém o ambiente, só desfoca." },
  { v: "cor", r: "Cor", d: "Fundo sólido." },
  { v: "cenario", r: "Cenário", d: "Escritório, biblioteca, estúdio… da biblioteca ou um seu, atrás de você." },
  { v: "imagem", r: "Imagem", d: "Foto ou cenário." },
  { v: "video", r: "Vídeo", d: "Cenário em movimento." },
];

/** Contrato da rota que o backend expõe para a biblioteca de cenários:
 *    GET /api/cenarios -> { cenarios: [{ id, nome, licenca, autor, origem,
 *      tipo: "imagem"|"video", largura, altura, orientacao,
 *      miniatura: "/api/cenarios/<id>/miniatura", arquivo: "/api/cenarios/<id>/arquivo" }] }
 *  (backend/cenarios.py:listar() + miniatura()). Erro de rede ou de servidor
 *  aparece na própria aba, com o motivo. */
export const ROTA_CENARIOS = "/api/cenarios";

const ENCAIXES = [["contain", "Cabe inteira", "a mídia aparece inteira; sobra espaço nas bordas"],
                  ["cover", "Preenche", "a mídia cobre o quadro; o excedente é cortado"],
                  ["livre", "Livre", "você manda no tamanho pelo Zoom"]];

export default function PainelFundo({ fundo, aoMudar, aoEnviarArquivo,
  enviando, estadoRecorte, cenas, aoMudarCenas, tempoAtual, duracao }) {
  const entrada = useRef(null);
  const m = (k) => (v) => aoMudar({ [k]: v });
  const precisaArquivo = fundo.modo === "imagem" || fundo.modo === "video";
  const ehCenario = fundo.modo === "cenario";
  const recortando = fundo.modo !== "nenhum" && fundo.modo !== "desfoque";
  const tipoPadraoEncaixe = ehCenario ? "video" : fundo.modo;

  return (
    <div className="space-y-3 p-3 pb-6">
      <Secao titulo="Fundo">
        <div className="grid grid-cols-6 gap-1">
          {MODOS.map((o) => (
            <button key={o.v} title={o.d} onClick={() => aoMudar({ modo: o.v })}
              className={`rounded-md border px-1 py-2 text-[11px] transition
                ${fundo.modo === o.v
                  ? "border-emerald-400 bg-emerald-500/15 text-emerald-300"
                  : "border-zinc-800 text-zinc-400 hover:border-zinc-600"}`}>
              {o.r}
            </button>
          ))}
        </div>
        <p className="text-[11px] leading-relaxed text-zinc-600">
          {MODOS.find((o) => o.v === fundo.modo)?.d}
        </p>

        {estadoRecorte?.carregando && (
          <p className="flex items-center gap-1.5 text-[11px] text-emerald-400">
            <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-emerald-400" />
            carregando o modelo de recorte…
          </p>
        )}
        {estadoRecorte?.delegado === "CPU" && !estadoRecorte?.erro && (
          <p className="mt-1 rounded border border-amber-500/30
            bg-amber-950/40 px-2 py-1 text-[11px] leading-relaxed
            text-amber-300">
            Sua placa de vídeo não pôde ser usada, então o recorte está no
            modo lento. O preview fica mais pesado; o vídeo exportado não
            muda, porque a exportação recorta no servidor.
          </p>
        )}
        {estadoRecorte?.erro && (
          <p className="rounded-md border border-red-500/40 bg-red-950/50 p-2
            text-[11px] leading-relaxed text-red-300">{estadoRecorte.erro}</p>
        )}
      </Secao>

      {fundo.modo === "cor" && (
        <Secao titulo="Cor do fundo">
          <Linha rotulo="Cor"><SeletorCor valor={fundo.cor} aoMudar={m("cor")} /></Linha>
        </Secao>
      )}

      {fundo.modo === "desfoque" && (
        <Secao titulo="Desfoque">
          <Linha rotulo="Intensidade">
            <Slider valor={fundo.desfoque_real} aoMudar={m("desfoque_real")}
              min={4} max={60} sufixo="px" />
          </Linha>
        </Secao>
      )}

      {ehCenario && (
        <SecaoCenario fundo={fundo} aoMudar={aoMudar} enviando={enviando}
          aoEnviarArquivo={aoEnviarArquivo} />
      )}

      {(precisaArquivo || ehCenario) && (
        <Secao titulo={ehCenario ? "Enquadramento do cenário" : "Cenário"}>
          {precisaArquivo && (
            <>
              <Botao variante="normal" icone={Ic.Upload} disabled={enviando}
                onClick={() => entrada.current?.click()}
                className="w-full justify-center">
                {enviando ? "enviando…" : fundo.arquivo || "Escolher arquivo"}
              </Botao>
              <input ref={entrada} type="file" className="hidden"
                accept={fundo.modo === "video" ? "video/*" : "image/*"}
                onChange={(e) => {
                  const f = e.target.files?.[0];
                  if (f) aoEnviarArquivo(f, "fundo");
                  e.target.value = "";
                }} />
            </>
          )}
          {/* Encaixe. Padrao de imagem nova e "cabe inteira": uma manchete
              16:9 num quadro 9:16 entrava ampliada ate cobrir e perdia
              justamente o texto das bordas. Cenario cobre o quadro. */}
          <Linha rotulo="Encaixe" dica="como a mídia se ajusta ao quadro">
            <div className="flex gap-1">
              {ENCAIXES.map(([v, nome, dica]) => (
                <button key={v} onClick={() => m("encaixe")(v)} title={dica}
                  className={`flex-1 rounded-md border px-1.5 py-1 text-[11px]
                    transition ${modoDe(fundo, tipoPadraoEncaixe) === v
                      ? "border-emerald-600 bg-emerald-950/40 text-emerald-300"
                      : "border-zinc-700 text-zinc-400 hover:border-zinc-600"}`}>
                  {nome}
                </button>
              ))}
            </div>
          </Linha>
          <Linha rotulo="Zoom">
            <Slider valor={fundo.escala} aoMudar={m("escala")}
              min={0.6} max={2.5} passo={0.01} sufixo="x" />
          </Linha>
          <Linha rotulo="Posição X">
            <Slider valor={fundo.pos_x} aoMudar={m("pos_x")}
              min={-0.5} max={0.5} passo={0.01} />
          </Linha>
          <Linha rotulo="Posição Y">
            <Slider valor={fundo.pos_y} aoMudar={m("pos_y")}
              min={-0.5} max={0.5} passo={0.01} />
          </Linha>
          {ehCenario ? (
            <Linha rotulo="Desfoque"
              dica="Leve desfoque do cenário: simula distância e descola você do fundo (px da tela)">
              <Slider valor={fundo.desfoque ?? 4} aoMudar={m("desfoque")}
                min={0} max={30} passo={0.5} sufixo="px" />
            </Linha>
          ) : (
            <Linha rotulo="Profundidade"
              dica="Desfoque do cenário: simula distância e descola a pessoa do fundo">
              <Slider valor={fundo.profundidade} aoMudar={m("profundidade")}
                min={0} max={30} sufixo="px" />
            </Linha>
          )}
        </Secao>
      )}

      {recortando && (
        <Secao titulo="Realismo">
          <Linha rotulo="Ajuste de cor"
            dica="Puxa a luz e o tom da sua imagem na direção da luz do cenário (a luz vai até a metade do caminho, para não apagar quem fala)">
            <Slider valor={fundo.color_match} aoMudar={m("color_match")}
              min={0} max={1} passo={0.05} />
          </Linha>
          <Linha rotulo="Sombra de contato"
            dica="Sombra suave da sua silhueta no cenário, deslocada para a esquerda e para baixo">
            <Slider valor={fundo.sombra} aoMudar={m("sombra")}
              min={0} max={1} passo={0.05} />
          </Linha>
          <Linha rotulo="Suavizar borda" dica="Ajuda no cabelo">
            <Slider valor={fundo.borda} aoMudar={m("borda")}
              min={0} max={8} passo={0.5} sufixo="px" />
          </Linha>
          <Linha rotulo="Apertar recorte"
            dica="Morde a borda para dentro e tira a franja clara do cabelo">
            <Slider valor={fundo.contencao} aoMudar={m("contencao")}
              min={0.2} max={0.9} passo={0.05} />
          </Linha>
          <p className="text-[11px] leading-relaxed text-zinc-600">
            O preview usa um modelo leve, que roda a 30 quadros por segundo. A
            exportação usa um modelo melhor no cabelo, estabilizado entre
            quadros — a borda sai mais limpa no arquivo final do que aqui.
          </p>
        </Secao>
      )}

      <Secao titulo="Cenas e B-roll" acao={
        <Botao variante="fantasma" icone={Ic.Mais} onClick={() => {
          // com o playhead no fim do video, t0 = tempoAtual deixava a cena com
          // fim ANTES do inicio. Recua o comeco para caber a duracao minima.
          const dur = Math.max(1, duracao || 1);
          const alvo = Math.min(4, dur);
          const t0 = Math.max(0, Math.min(tempoAtual, dur - alvo));
          aoMudarCenas([...(cenas || []), {
            id: "s" + Date.now(), t0, t1: Math.min(dur, t0 + alvo),
            transicao: 0.4, arquivo: null, tipo: "video",
            escala: 1, pos_x: 0, pos_y: 0,
          }]);
        }}>Adicionar</Botao>
      }>
        {(!cenas || cenas.length === 0) && (
          <p className="text-[11px] leading-relaxed text-zinc-600">
            Entra atrás da pessoa só no trecho escolhido, com transição suave.
            Use o mesmo recorte do fundo.
          </p>
        )}
        {(cenas || []).map((c, i) => (
          <CartaoCena key={c.id} cena={c} duracao={duracao}
            aoMudar={(p) => aoMudarCenas(cenas.map((x, j) =>
              j === i ? { ...x, ...p } : x))}
            aoRemover={() => aoMudarCenas(cenas.filter((_, j) => j !== i))}
            aoEnviarArquivo={(f) => aoEnviarArquivo(f, "cena:" + c.id)} />
        ))}
      </Secao>
    </div>
  );
}

/** Biblioteca de cenários (GET /api/cenarios) + envio do seu próprio. */
function SecaoCenario({ fundo, aoMudar, enviando, aoEnviarArquivo }) {
  const [lista, setLista] = useState(null);
  const [erro, setErro] = useState(null);
  const entrada = useRef(null);

  useEffect(() => {
    let vivo = true;
    fetch(ROTA_CENARIOS)
      .then(async (r) => {
        if (!r.ok) throw new Error(`o servidor respondeu ${r.status} em ${ROTA_CENARIOS}`);
        return r.json();
      })
      .then((d) => { if (vivo) setLista(Array.isArray(d?.cenarios) ? d.cenarios : []); })
      .catch((e) => {
        if (!vivo) return;
        setLista([]);
        setErro("não consegui carregar a biblioteca de cenários: " + (e?.message || e)
          + ". Você ainda pode enviar uma imagem ou vídeo seu.");
      });
    return () => { vivo = false; };
  }, []);

  const escolhido = (lista || []).find((c) => c.id === fundo.cenario_id);
  return (
    <Secao titulo="Cenário">
      {lista === null && !erro && (
        <p className="text-[11px] text-zinc-500">carregando a biblioteca…</p>
      )}
      {erro && (
        <p className="rounded-md border border-red-500/40 bg-red-950/50 p-2
          text-[11px] leading-relaxed text-red-300">{erro}</p>
      )}
      {lista && lista.length > 0 && (
        <div className="grid grid-cols-3 gap-1.5">
          {lista.map((c) => {
            const sel = fundo.cenario_id === c.id;
            return (
              <button key={c.id} title={`${c.nome} — ${c.autor} (${c.licenca})`}
                onClick={() => aoMudar({ cenario_id: c.id, arquivo: null, tipo: c.tipo,
                  encaixe: fundo.encaixe || "cover" })}
                className={`overflow-hidden rounded-md border text-left transition
                  ${sel ? "border-emerald-400 ring-1 ring-emerald-400/60"
                        : "border-zinc-800 hover:border-zinc-600"}`}>
                <div className="aspect-[9/16] w-full bg-zinc-900">
                  <img src={c.miniatura} alt={c.nome} loading="lazy"
                    className="h-full w-full object-cover" />
                </div>
                <div className="truncate px-1 py-0.5 text-[11px] text-zinc-300">{c.nome}</div>
              </button>
            );
          })}
        </div>
      )}
      {escolhido && (
        <p className="text-[11px] leading-relaxed text-zinc-600">
          {escolhido.titulo || escolhido.nome} — {escolhido.autor}, {escolhido.licenca}
          {escolhido.tipo === "video" ? " · vídeo em loop" : ""}
        </p>
      )}
      <Botao variante="normal" icone={Ic.Upload} disabled={enviando}
        onClick={() => entrada.current?.click()} className="w-full justify-center">
        {enviando ? "enviando…" : fundo.cenario_id ? "Usar uma imagem ou vídeo meu"
          : fundo.arquivo || "Enviar imagem ou vídeo"}
      </Botao>
      <input ref={entrada} type="file" className="hidden" accept="image/*,video/*"
        onChange={(e) => {
          const f = e.target.files?.[0];
          if (f) {
            // o arquivo proprio substitui o da biblioteca; o tipo decide o
            // loop no render (video) e o <video> no preview
            aoMudar({ cenario_id: null,
              tipo: f.type.startsWith("video/") ? "video" : "imagem",
              encaixe: fundo.encaixe || "cover" });
            aoEnviarArquivo(f, "fundo");
          }
          e.target.value = "";
        }} />
      {!fundo.cenario_id && fundo.arquivo && (
        <p className="text-[11px] text-zinc-600">seu arquivo: {fundo.arquivo}
          {fundo.tipo === "video" ? " (vídeo em loop)" : ""}</p>
      )}
      {!fundo.cenario_id && !fundo.arquivo && lista && (
        <p className="text-[11px] leading-relaxed text-amber-300/80">
          Escolha um cenário da biblioteca ou envie o seu: sem isso o fundo fica preto.
        </p>
      )}
    </Secao>
  );
}

function CartaoCena({ cena, duracao, aoMudar, aoRemover, aoEnviarArquivo }) {
  const entrada = useRef(null);
  return (
    <div className="space-y-2 rounded-lg border border-zinc-800 bg-zinc-900/40 p-2.5">
      <div className="flex items-center gap-1.5">
        {/* Os dois tipos vivem na mesma lista e se comportam muito
            diferente: "na tela" cobre o quadro inteiro, "atrás" passa pelo
            recorte da pessoa. Sem a etiqueta nao havia como saber qual era
            qual depois de criado. */}
        <span className={`shrink-0 rounded px-1.5 py-0.5 text-[11px] font-semibold
          ${cena.modo === "cobrir"
            ? "bg-sky-500/20 text-sky-300" : "bg-emerald-500/20 text-emerald-300"}`}>
          {cena.modo === "cobrir" ? "na tela" : "atrás"}
        </span>
        <button onClick={() => entrada.current?.click()}
          className="flex-1 truncate rounded border border-zinc-700 bg-zinc-900
            px-2 py-1 text-left text-[11px] text-zinc-300 hover:border-emerald-500">
          {cena.arquivo || "escolher vídeo ou imagem"}
        </button>
        <button onClick={aoRemover} title="remover cena"
          className="rounded p-1 text-zinc-500 hover:bg-red-500/20 hover:text-red-300">
          <Ic.Lixeira t={12} />
        </button>
      </div>
      <input ref={entrada} type="file" accept="video/*,image/*" className="hidden"
        onChange={(e) => {
          const f = e.target.files?.[0];
          if (f) aoEnviarArquivo(f);
          e.target.value = "";
        }} />
      <Linha rotulo="Entra em">
        <Slider valor={cena.t0} aoMudar={(v) => aoMudar({ t0: Math.min(v, cena.t1 - 0.3) })}
          min={0} max={Math.max(1, duracao)} passo={0.1} sufixo="s" />
      </Linha>
      <Linha rotulo="Sai em">
        <Slider valor={cena.t1} aoMudar={(v) => aoMudar({ t1: Math.max(v, cena.t0 + 0.3) })}
          min={0} max={Math.max(1, duracao)} passo={0.1} sufixo="s" />
      </Linha>
      <Linha rotulo="Transição">
        <Slider valor={cena.transicao} aoMudar={(v) => aoMudar({ transicao: v })}
          min={0.1} max={1.5} passo={0.05} sufixo="s" />
      </Linha>
      {/* Encaixe. Padrao de imagem nova e "cabe inteira": uma manchete
          16:9 num quadro 9:16 entrava ampliada ate cobrir e perdia
          justamente o texto das bordas. */}
      <Linha rotulo="Encaixe" dica="como a mídia se ajusta ao quadro">
        <div className="flex gap-1">
          {ENCAIXES.map(([v, nome, dica]) => (
            <button key={v} onClick={() => aoMudar({ encaixe: v })} title={dica}
              className={`flex-1 rounded-md border px-1.5 py-1 text-[11px]
                transition ${modoDe(cena, "cena") === v
                  ? "border-emerald-600 bg-emerald-950/40 text-emerald-300"
                  : "border-zinc-700 text-zinc-400 hover:border-zinc-600"}`}>
              {nome}
            </button>
          ))}
        </div>
      </Linha>
      <Linha rotulo="Zoom">
        <Slider valor={cena.escala ?? 1} aoMudar={(v) => aoMudar({ escala: v })}
          min={0.6} max={2.5} passo={0.01} sufixo="x" />
      </Linha>
    </div>
  );
}
