// Operacoes de corte, fora dos componentes.
//
// Ficam aqui porque dois caminhos precisam delas: os botoes da timeline e os
// atalhos de teclado, que vivem no App. Duplicar a logica nos dois lugares e
// como os dois param de concordar.

/** A lista de cortes vazia significa "o video inteiro". Materializa isso num
 *  trecho unico para poder operar. */
export function trechos(cortes, duracao) {
  return cortes?.length
    ? cortes
    : [{ id: "c0", inicio: 0, fim: duracao, ativo: true }];
}

export function dividir(cortes, duracao, t) {
  const lista = [...trechos(cortes, duracao)];
  const i = lista.findIndex((c) => t > c.inicio + 0.05 && t < c.fim - 0.05);
  if (i < 0) return null;            // nada a dividir neste ponto
  const c = lista[i];
  lista.splice(i, 1,
    { ...c, id: c.id + "a", fim: t },
    { ...c, id: c.id + "b", inicio: t });
  return lista;
}

export function excluir(cortes, duracao, id) {
  const lista = trechos(cortes, duracao);
  if (lista.length <= 1) return null; // sobraria um video de duracao zero
  return lista.filter((c) => c.id !== id);
}

/** Remove o trecho e puxa tudo que vem depois para tras, fechando o buraco. */
export function ripple(cortes, duracao, id) {
  const lista = trechos(cortes, duracao);
  const alvo = lista.find((c) => c.id === id);
  if (!alvo || lista.length <= 1) return null;
  const dt = alvo.fim - alvo.inicio;
  return lista.filter((c) => c.id !== id)
    .map((c) => (c.inicio > alvo.inicio
      ? { ...c, inicio: c.inicio - dt, fim: c.fim - dt } : c));
}

export function definirInicio(cortes, duracao, t) {
  const lista = trechos(cortes, duracao);
  return [{ ...lista[lista.length - 1], id: "c" + Date.now(), inicio: t,
            fim: Math.max(t + 0.1, lista[lista.length - 1].fim) }];
}

export function definirFim(cortes, duracao, t) {
  const lista = trechos(cortes, duracao);
  return [{ ...lista[0], id: "c" + Date.now(), inicio: lista[0].inicio,
            fim: Math.max(lista[0].inicio + 0.1, t) }];
}
