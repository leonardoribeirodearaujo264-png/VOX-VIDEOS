/** Há um diálogo modal aberto (aria-modal)? Os atalhos de edição que escutam a janela
 *  toda (Timeline, caixa de transformação) não devem agir por baixo dele. */
export function modalAberto(doc = typeof document !== "undefined" ? document : null) {
  return !!doc?.querySelector?.('[aria-modal="true"]');
}
