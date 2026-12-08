/** Faixa acima do preview quando o projeto aberto é uma cópia antiga de uma
 *  edição à mão que hoje vive em outro projeto: diz isso em palavras simples
 *  e leva direto ao projeto original, já na versão certa. */
export function AvisoProjetoAntigo({ info, aoAbrir }) {
  if (!info?.projeto) return null;
  return (
    <div data-aviso-projeto-antigo
      className="flex items-center gap-3 border-b border-amber-500/30 bg-amber-500/10 px-3 py-2">
      <p className="min-w-0 flex-1 text-[12px] leading-snug text-amber-100">
        {info.texto || "Esta edição continua em outro projeto."}
      </p>
      <button type="button" onClick={() => aoAbrir?.(info)}
        className="shrink-0 rounded-md border border-amber-400/50 bg-amber-400/15 px-2.5 py-1
          text-[11px] font-semibold text-amber-100 hover:bg-amber-400/25">
        Abrir no projeto original
      </button>
    </div>
  );
}
