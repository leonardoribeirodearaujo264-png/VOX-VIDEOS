// Quem manda no relogio do preview: o <video>.
//
// O app guarda `tempoAtual` em estado React. Enquanto o video toca, esse
// estado chega ao Preview ATRASADO: o React ainda esta pintando o quadro
// anterior (canvas, recorte, legenda) quando o `timeupdate` seguinte ja
// disparou. A regra antiga -- "se |currentTime - tempoAtual| > 0,25 s,
// busca" -- nao distinguia um tempo que a propria pessoa pediu (timeline,
// seta, chat) de um tempo velho que o proprio video tinha reportado. Com
// cenario ligado, o atraso passava de 0,25 s e o video era mandado DE
// VOLTA a cada render. Medido em 12/10/2026: 11 saltos para tras em 6 s de
// reproducao; o video andava 2,4 s em 5,7 s de relogio. Era o "preview
// trava".
//
// A separacao e simples: o Preview anota os ultimos tempos que o video
// reportou. Um `tempoAtual` que esta nessa lista veio do video, e o video
// nunca precisa ser levado aonde ele mesmo ja esteve. O que nao esta na
// lista veio de fora: ai sim e uma busca.

/** Quantos tempos reportados ficam na memoria. Uma reproducao a 30 fps
 *  reporta ~4 vezes por segundo; 16 cobre uns 4 s de atraso, muito alem
 *  do que um render lento consegue acumular. */
export const MEMORIA = 16;

/** Guarda um tempo que o video reportou. Devolve a lista nova (sem mutar). */
export function anotar(reportados, t) {
  const lista = [...(reportados || []), t];
  return lista.length > MEMORIA ? lista.slice(lista.length - MEMORIA) : lista;
}

/** O <video> deve ser levado para `pedido`?
 *
 *  Nao, quando `pedido` e um valor que o proprio video reportou (esta em
 *  `reportados`): e o estado atrasado voltando. Nao, quando ja esta la
 *  (diferenca abaixo de meio quadro). Sim, no resto: alguem pediu outro
 *  tempo de verdade. */
export function precisaBuscar(pedido, atual, reportados) {
  if (pedido == null || !Number.isFinite(pedido)) return false;
  for (const r of reportados || []) {
    if (r === pedido) return false;
  }
  return Math.abs((atual ?? 0) - pedido) > 0.016;
}
