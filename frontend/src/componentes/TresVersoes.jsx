import * as Ic from "../icones.jsx";
import { Botao } from "../ui.jsx";

/** Tres edicoes completas do mesmo video, para comparar e escolher.
 *
 *  Cada cartao e um conjunto de ajustes (estilo, ritmo, zoom, audio, marca),
 *  nao um video renderizado: clicar aplica na hora e o preview ja mostra.
 *  Renderizar as tres seria jogar fora o tempo de duas.
 */
export default function TresVersoes({ versoes, atual, aoEscolher, ocupado,
  previas, aoGerarPrevias, gerando }) {
  if (!versoes?.length) return null;
  const temPrevias = !!(previas && Object.keys(previas).length);
  return (
    <div className="border-b border-zinc-800 p-3">
      <div className="mb-2 flex items-center gap-1.5">
        <Ic.Camada t={12} className="text-zinc-500" />
        <h3 className="text-[10px] font-semibold uppercase tracking-[.14em] text-zinc-500">
          Três edições
        </h3>
      </div>
      <div className="mb-2">
        <Botao variante="forte" icone={Ic.Filme} onClick={aoGerarPrevias}
          disabled={gerando || ocupado} className="w-full justify-center"
          dica="Renderiza um trecho curto de cada edição, com a legenda queimada, para você assistir e comparar.">
          {gerando ? "montando as três…"
            : temPrevias ? "Comparar as três" : "Ver as três em vídeo"}
        </Botao>
      </div>

      <div className="space-y-1.5">
        {versoes.map((v) => {
          const sel = atual === v.id;
          return (
            <button key={v.id} disabled={ocupado}
              onClick={() => aoEscolher(v.id)}
              className={`w-full rounded-lg border p-2.5 text-left transition
                disabled:opacity-50
                ${sel ? "border-emerald-400 bg-emerald-500/10"
                      : "border-zinc-800 hover:border-zinc-600 hover:bg-zinc-800/40"}`}>
              <div className="flex items-center gap-1.5">
                <span className={`grid h-4 w-4 shrink-0 place-items-center rounded-full
                  ${sel ? "bg-emerald-500 text-zinc-950" : "bg-zinc-800 text-zinc-600"}`}>
                  {sel ? <Ic.Ok t={10} /> : <span className="h-1 w-1 rounded-full bg-current" />}
                </span>
                <span className={`text-[11px] font-semibold
                  ${sel ? "text-emerald-300" : "text-zinc-200"}`}>{v.nome}</span>
              </div>
              <p className="mt-1 text-[10px] leading-relaxed text-zinc-500">
                {v.descricao}
              </p>

            </button>
          );
        })}
      </div>
      <p className="mt-2 text-[10px] leading-relaxed text-zinc-600">
        {temPrevias
          ? "As três já estão prontas — compare lado a lado no centro da tela."
          : "Clique para aplicar direto. Ou gere as três em vídeo para comparar antes."}
      </p>
    </div>
  );
}
