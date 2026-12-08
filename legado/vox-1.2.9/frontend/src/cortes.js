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

// Menor trecho que vale a pena manter: o mesmo 0,1 s que o corte sempre usou.
// So vale para o pedaco que SOBRA de um trecho aparado; um trecho que ja existia
// curto (o `dividir` aceita 0,05 s) e que fica inteiro depois do cursor nao e tocado.
const MIN = 0.1;

/** Sem nenhum trecho ATIVO a saida teria duracao zero (`ativo === false` e
 *  fora da saida, ver tempo.js). */
const vazio = (lista) => !lista.some((c) => c.ativo !== false);

/** "Inicio aqui": tira o que vem ANTES de `t`, mantendo todos os cortes que
 *  ja existem depois dele. O trecho que contem `t` encolhe pelo comeco. Antes
 *  isto devolvia um trecho unico [t, fim] e ressuscitava os silencios que a
 *  pessoa ja tinha removido. `null` = nada sobraria (nao apaga o video). */
export function definirInicio(cortes, duracao, t) {
  const resto = [];
  for (const c of trechos(cortes, duracao)) {
    if (c.fim <= t) continue;                             // acaba antes de t
    if (c.inicio >= t) { resto.push(c); continue; }       // todo depois de t: nao se toca
    const aparado = { ...c, inicio: t };                  // contem t: encolhe pelo comeco
    if (aparado.fim - aparado.inicio >= MIN) resto.push(aparado);
  }
  return vazio(resto) ? null : resto;
}

/** "Fim aqui": tira o que vem DEPOIS de `t`, mantendo os cortes anteriores.
 *  O trecho que contem `t` encolhe pelo fim. `null` = nada sobraria. */
export function definirFim(cortes, duracao, t) {
  const resto = [];
  for (const c of trechos(cortes, duracao)) {
    if (c.inicio >= t) continue;                          // comeca depois de t
    if (c.fim <= t) { resto.push(c); continue; }          // todo antes de t: nao se toca
    const aparado = { ...c, fim: t };                     // contem t: encolhe pelo fim
    if (aparado.fim - aparado.inicio >= MIN) resto.push(aparado);
  }
  return vazio(resto) ? null : resto;
}
