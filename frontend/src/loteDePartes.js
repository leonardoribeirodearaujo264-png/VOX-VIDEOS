// Exportar TODAS as partes de uma vez: uma exportação por parte, uma depois da outra
// (o servidor só roda uma tarefa pesada por projeto). Sem React: o App só liga as peças.

/** Segue a barra de progresso do lote inteiro: partes prontas + o que a atual já andou. */
export function comLote(tarefa, { atual, total, feitos }) {
  const andou = Math.max(0, Math.min(1, Number(tarefa?.progresso) || 0));
  return {
    ...tarefa,
    progresso: (feitos.length + andou) / total,
    lote: { atual, total, feitos: [...feitos] },
  };
}

/** A tarefa terminou porque a pessoa mandou parar? O servidor encerra a exportação cancelada como
 *  erro cujo texto começa com "Cancelado" (motor.Cancelado); `cancelada` vale se um dia ele separar. */
export function foiCancelada(tarefa) {
  return tarefa?.estado === "cancelada" || (tarefa?.estado === "erro" && /^\s*(\w+:\s*)?Cancelado\b/.test(String(tarefa?.erro || "")));
}

/** "Parte 2 de 3". */
export function rotuloDoLote(lote) {
  return lote ? `Parte ${lote.atual} de ${lote.total}` : "";
}

/**
 * Exporta cada parte em `numeros` (1, 2, ...) em sequência.
 *
 * `exportar(opcoes)` inicia a tarefa no servidor e devolve `{id}`; `acompanhar(id, aoAtualizar)`
 * espera o fim e devolve a tarefa final. Para na primeira que falhar (as já prontas continuam
 * em disco e aparecem em `lote.feitos`). Erros de rede sobem para quem chamou.
 *
 * `cancelado()` diz se a pessoa mandou parar: vale também ENTRE duas partes, quando não há tarefa
 * rodando para receber o pedido. A parte em andamento é parada pelo servidor; o lote não segue.
 */
export async function exportarPartes({ exportar, acompanhar, numeros, opcoes = {}, aoAtualizar = () => {}, cancelado = () => false }) {
  const feitos = [];
  const total = numeros.length;
  const cancelada = (n, extra = {}) => ({
    estado: "cancelada", progresso: 0, etapas: [], mensagem: `Cancelado na parte ${n} de ${total}`,
    lote: { atual: n, total, feitos: [...feitos] }, ...extra,
  });
  for (const n of numeros) {
    if (cancelado()) return cancelada(n);
    const inicio = await exportar({ ...opcoes, parte: n });
    const t = await acompanhar(inicio.id, (v) => aoAtualizar(comLote(v, { atual: n, total, feitos })));
    if (foiCancelada(t) || (t?.estado !== "ok" && cancelado())) return cancelada(n);
    if (t?.estado !== "ok") {
      return {
        ...(t || {}), estado: "erro", lote: { atual: n, total, feitos: [...feitos] },
        erro: `Parte ${n}: ${t?.erro || "a exportação não terminou"}`,
      };
    }
    feitos.push({ ...t.resultado, parte: n });
  }
  return { estado: "ok", progresso: 1, etapas: [], mensagem: "", resultado: { lote: feitos }, lote: { atual: total, total, feitos: [...feitos] } };
}
