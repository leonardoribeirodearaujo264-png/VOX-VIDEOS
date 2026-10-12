import * as Ic from "../icones.jsx";
import EditarComIA from "./EditarComIA.jsx";

/** A gaveta da IA, à direita do vídeo: nunca cobre o preview. Uma conversa
 *  só: o agente do "Editar com IA" (o chat Rápido saiu em 12/10/2026 — as
 *  ferramentas do app ficam para a edição à mão). Esc e o X fecham. */
export default function GavetaIA({ aoFechar, projeto, api, aoConfigurar, pedidoInicial, versaoAtual, aoVersoes }) {
  return (
    <aside className="flex w-[420px] shrink-0 flex-col border-l border-zinc-800 bg-zinc-900" data-gaveta-ia>
      <div className="flex shrink-0 items-center gap-1 border-b border-zinc-800 px-2 py-1.5">
        <span className="px-1.5 text-[12px] text-emerald-300">Editar com IA</span>
        <span className="flex-1" />
        <button onClick={aoFechar} title="Fechar (Esc)" aria-label="Fechar a gaveta da IA"
          className="grid h-7 w-7 place-items-center rounded-r1 text-zinc-500 hover:bg-zinc-800 hover:text-zinc-100">
          <Ic.Fechar t={14} />
        </button>
      </div>
      <div className="min-h-0 flex-1">
        <EditarComIA projeto={projeto} api={api} aoConfigurar={aoConfigurar} pedidoInicial={pedidoInicial}
          versaoAtual={versaoAtual} aoVersoes={aoVersoes} />
      </div>
    </aside>
  );
}
