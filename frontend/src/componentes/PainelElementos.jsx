import { useMemo, useState } from "react";
import ImagemSegura from "./ImagemSegura.jsx";
import * as Ic from "../icones.jsx";
import {
  Botao, Linha, Secao, Selecao, SeletorCor, Slider, Vazio,
} from "../ui.jsx";

const ENTRADAS = [
  ["pop", "Pop"], ["fade", "Fade"], ["subir", "Sobe"], ["nenhuma", "Nenhuma"],
];

/** "Icones simples": catalogo de icones chapados e as propriedades do
 *  selecionado. SO insercao manual -- a edicao automatica e os modelos nao
 *  os usam (decisao da cliente, 2026-10-11); graficos animados sao os motion
 *  graphics do Remotion.
 *
 *  O mesmo PNG que o preview mostra e o que o render usa: `/api/elemento.png`
 *  serve os dois, com cache em disco. Uma fonte, duas pontas -- a mesma regra
 *  da legenda e da marca.
 */
export default function PainelElementos({ catalogo, elementos, selecao,
  aoSelecionar, aoAdicionar, aoMudar, aoRemover, aoEspiar, urlIcone,
  tempoAtual, duracao }) {
  const [busca, setBusca] = useState("");
  const [aberta, setAberta] = useState(null);

  const filtrado = useMemo(() => {
    const t = busca.trim().toLowerCase();
    if (!t) return catalogo;
    return (catalogo || []).map((c) => ({
      ...c,
      itens: c.itens.filter((i) =>
        i.id.includes(t) || (i.busca || "").includes(t)),
    })).filter((c) => c.itens.length);
  }, [catalogo, busca]);

  const sel = (elementos || []).find((e) => e.id === selecao) || null;

  if (!catalogo?.length) return <Vazio>carregando o catálogo…</Vazio>;

  return (
    <div className="pb-4">
      <div className="border-b border-zinc-800 px-3 pb-2 pt-3">
        <h2 className="text-[12px] font-semibold text-zinc-200">Ícones simples</h2>
        <p className="mt-1 text-[11px] leading-relaxed text-zinc-500">
          Ícones chapados, só para inserção manual: a edição automática e os
          modelos não os usam. Gráficos animados ficam com os motion graphics.
        </p>
      </div>
      <div className="border-b border-zinc-800 p-3">
        <div className="relative">
          <Ic.Busca t={13} className="pointer-events-none absolute left-2 top-2 text-zinc-600" />
          <input value={busca} onChange={(e) => setBusca(e.target.value)}
            placeholder="buscar: fogo, prazo, justiça, seta…"
            className="w-full rounded-md border border-zinc-700 bg-zinc-900 py-1.5
              pl-7 pr-2 text-[11px] text-zinc-100 outline-none focus:border-emerald-500" />
        </div>
        <p className="mt-1.5 text-[11px] leading-relaxed text-zinc-600">
          Passe o mouse para ver no vídeo. Clique para colocar em{" "}
          <span className="font-mono text-zinc-400">{tempoAtual.toFixed(1)}s</span>.
        </p>
      </div>

      {filtrado.map((c) => {
        const expandida = busca.trim() || aberta === c.id;
        return (
          <div key={c.id} className="border-b border-zinc-800">
            <button onClick={() => setAberta(aberta === c.id ? null : c.id)}
              className="flex w-full items-center gap-1.5 px-3 py-2 text-left
                hover:bg-zinc-800/40">
              <Ic.Baixo t={12} className={`text-zinc-600 transition
                ${expandida ? "rotate-0" : "-rotate-90"}`} />
              <span className="text-[11px] font-semibold text-zinc-300">{c.nome}</span>
              <span className="text-[11px] text-zinc-600">{c.itens.length}</span>
            </button>
            {expandida && (
              <div className="px-3 pb-3">
                <p className="mb-2 text-[11px] leading-relaxed text-zinc-600">
                  {c.descricao}
                </p>
                <div className="grid grid-cols-5 gap-1.5">
                  {c.itens.map((i) => (
                    <button key={i.id} title={i.busca}
                      onMouseEnter={() => aoEspiar?.(i.id)}
                      onMouseLeave={() => aoEspiar?.(null)}
                      onClick={() => { aoEspiar?.(null); aoAdicionar(i.id); }}
                      className="grid aspect-square place-items-center rounded-md
                        border border-zinc-800 bg-zinc-900/60 p-1.5
                        transition hover:border-emerald-400 hover:bg-emerald-500/10">
                      <ImagemSegura src={urlIcone(i.id, "FFFFFF", 64)} alt={i.id}
                        className="h-full w-full object-contain" loading="lazy" />
                    </button>
                  ))}
                </div>
              </div>
            )}
          </div>
        );
      })}

      <Secao titulo={`No vídeo (${(elementos || []).length})`}>
        {!(elementos || []).length && (
          <p className="text-[11px] leading-relaxed text-zinc-600">
            Nenhum ainda. Clique num ícone acima para colocar.
          </p>
        )}
        {(elementos || []).map((e) => (
          <div key={e.id} className="flex items-center gap-1.5">
            <button onClick={() => aoSelecionar(e.id)}
              className={`flex min-w-0 flex-1 items-center gap-1.5 rounded border
                px-1.5 py-1 text-left transition
                ${selecao === e.id ? "border-emerald-400 bg-emerald-500/10"
                                   : "border-zinc-800 hover:border-zinc-600"}`}>
              <ImagemSegura src={urlIcone(e.icone, e.cor, 48)} className="h-4 w-4" />
              <span className="truncate text-[11px] text-zinc-300">{e.icone}</span>
              <span className="ml-auto shrink-0 font-mono text-[11px] text-zinc-600">
                {e.t0.toFixed(1)}–{e.t1.toFixed(1)}s
              </span>
            </button>
            <button onClick={() => aoRemover(e.id)} title="remover"
              className="rounded p-1 text-zinc-500 hover:bg-red-500/20 hover:text-red-300">
              <Ic.Lixeira t={12} />
            </button>
          </div>
        ))}
      </Secao>

      {sel && (
        <>
          <Secao titulo="Aparência">
            <Linha rotulo="Cor">
              <SeletorCor valor={sel.cor} aoMudar={(v) => aoMudar(sel.id, { cor: v })} />
            </Linha>
            <Linha rotulo="Tamanho">
              <Slider valor={sel.tamanho} aoMudar={(v) => aoMudar(sel.id, { tamanho: v })}
                min={60} max={520} sufixo="px" />
            </Linha>
            <Linha rotulo="Espessura">
              <Slider valor={sel.espessura ?? 2.2}
                aoMudar={(v) => aoMudar(sel.id, { espessura: v })}
                min={1} max={4} passo={0.1} />
            </Linha>
            <Linha rotulo="Opacidade">
              <Slider valor={sel.opacidade ?? 1}
                aoMudar={(v) => aoMudar(sel.id, { opacidade: v })}
                min={0.1} max={1} passo={0.05} />
            </Linha>
            <Linha rotulo="Sombra">
              <Slider valor={sel.sombra ?? 0.45}
                aoMudar={(v) => aoMudar(sel.id, { sombra: v })}
                min={0} max={1} passo={0.05} />
            </Linha>
          </Secao>

          <Secao titulo="Posição">
            <Linha rotulo="Horizontal">
              <Slider valor={sel.x} aoMudar={(v) => aoMudar(sel.id, { x: v })}
                min={0.05} max={0.95} passo={0.01} />
            </Linha>
            <Linha rotulo="Vertical">
              <Slider valor={sel.y} aoMudar={(v) => aoMudar(sel.id, { y: v })}
                min={0.05} max={0.95} passo={0.01} />
            </Linha>
            <p className="text-[11px] leading-relaxed text-zinc-600">
              Arraste o elemento direto no preview. A área tracejada é a zona
              segura do Reels — fora dela o app corta ou a interface cobre.
            </p>
          </Secao>

          <Secao titulo="Tempo">
            <Linha rotulo="Entra em">
              <Slider valor={sel.t0}
                aoMudar={(v) => aoMudar(sel.id, { t0: Math.min(v, sel.t1 - 0.2) })}
                min={0} max={Math.max(1, duracao)} passo={0.1} sufixo="s" />
            </Linha>
            <Linha rotulo="Sai em">
              <Slider valor={sel.t1}
                aoMudar={(v) => aoMudar(sel.id, { t1: Math.max(v, sel.t0 + 0.2) })}
                min={0} max={Math.max(1, duracao)} passo={0.1} sufixo="s" />
            </Linha>
            <Linha rotulo="Entrada">
              <Selecao valor={sel.entrada || "pop"}
                aoMudar={(v) => aoMudar(sel.id, { entrada: v })}
                opcoes={ENTRADAS.map(([v, r]) => ({ v, r }))} />
            </Linha>
            <Linha rotulo="Duração da entrada">
              <Slider valor={sel.transicao ?? 0.25}
                aoMudar={(v) => aoMudar(sel.id, { transicao: v })}
                min={0.05} max={1} passo={0.05} sufixo="s" />
            </Linha>
            <Botao variante="fantasma" icone={Ic.Alvo}
              onClick={() => aoMudar(sel.id, {
                t0: tempoAtual, t1: tempoAtual + (sel.t1 - sel.t0),
              })} className="w-full justify-center">
              Mover para o tempo atual
            </Botao>
          </Secao>
        </>
      )}
    </div>
  );
}
