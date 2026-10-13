/** Aviso enquanto a cópia leve de edição é preparada.
 *
 *  A pessoa já pode editar: o vídeo toca a parte pronta e vai crescendo.
 *  O texto técnico de um erro NUNCA aparece aqui (vai só para o console de
 *  quem chamou); na tela fica uma frase simples e o botão de tentar de novo.
 *
 *  Sem hooks de propósito: os testes chamam a função e acionam os botões
 *  direto na árvore devolvida. */
export default function AvisoPreparando({ estado = "preparando", progresso = 0, etaS = null,
  aoCancelar, aoTentarDeNovo }) {
  if (estado === "erro" || estado === "cancelado") {
    return (
      <div data-aviso-preparando={estado} role="status"
        className="pointer-events-auto flex items-center gap-3 rounded-r2 border border-zinc-700
          bg-zinc-900/95 px-4 py-2 shadow-2xl">
        <p className="text-[12px] text-zinc-200">
          {estado === "erro" ? "Não consegui preparar o vídeo." : "Preparo do vídeo cancelado."}
        </p>
        <button type="button" onClick={() => aoTentarDeNovo?.()} data-acao="tentar"
          className="rounded-md bg-emerald-500 px-2.5 py-1 text-[12px] font-medium text-zinc-950
            transition hover:bg-emerald-400">
          {estado === "erro" ? "Tentar de novo" : "Preparar de novo"}
        </button>
      </div>
    );
  }
  const pct = Math.max(0, Math.min(100, Math.round((Number(progresso) || 0) * 100)));
  const falta = textoFalta(etaS);
  return (
    <div data-aviso-preparando="preparando" role="status"
      className="pointer-events-auto rounded-r2 border border-zinc-700 bg-zinc-900/95 px-4 py-2 shadow-2xl">
      <div className="flex items-center gap-3">
        <p className="text-[12px] text-zinc-200">
          Preparando o vídeo para edição. Você já pode começar.
        </p>
        <button type="button" onClick={() => aoCancelar?.()} data-acao="cancelar"
          className="rounded-md px-2 py-0.5 text-[12px] text-zinc-400 transition hover:bg-zinc-800 hover:text-zinc-200">
          Cancelar
        </button>
      </div>
      <div className="mt-1.5 flex items-center gap-2">
        <div className="h-1 w-56 overflow-hidden rounded-full bg-zinc-800">
          <div className="h-full bg-emerald-400 transition-all" style={{ width: `${pct}%` }} />
        </div>
        <span className="font-mono text-[11px] tabular-nums text-zinc-400">{pct}%</span>
        {falta && <span className="text-[11px] text-zinc-500">{falta}</span>}
      </div>
    </div>
  );
}

/** "faltam ~N min" a partir dos segundos estimados; null enquanto não há
 *  estimativa (o aviso esconde a linha em vez de chutar). */
export function textoFalta(etaS) {
  if (etaS == null || etaS === "") return null;
  const s = Number(etaS);
  if (!Number.isFinite(s) || s < 0) return null;
  if (s < 60) return "falta menos de 1 min";
  return `faltam ~${Math.ceil(s / 60)} min`;
}

/** O vídeo em preparo é um arquivo que cresce. O navegador só conhece o
 *  pedaço que existia quando carregou (`carregadoAte`). Quando a reprodução
 *  chega a ~1 s desse fim e o servidor já tem mais pronto (`prontoAte`),
 *  é hora de recarregar e voltar ao mesmo instante. */
export function deveRecarregar(t, carregadoAte, prontoAte, margem = 1) {
  const c = Number(carregadoAte), p = Number(prontoAte), agora = Number(t);
  if (!(c > 0) || !(p > 0) || !Number.isFinite(agora)) return false;
  if (p <= c + 0.25) return false;          // nada novo de verdade ainda
  return agora >= c - margem;
}
