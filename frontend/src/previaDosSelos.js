// Selos da série (PARTE n / Continua) na prévia do player. Puro: sem React e sem rede.
// O servidor entrega cada selo com a janela em tempo da FONTE e o estado do WebM (o mesmo
// arquivo que a exportação compõe); aqui se decide quando perguntar de novo e o que desenhar.
import { fonteParaSaida } from "./tempo.js";

export const ESPERA_RENDER_MS = 2000;     // enquanto algum selo está na fila do Remotion
export const ESPERA_ROSTO_MS = 4000;      // a trilha de rosto ainda não existia: a posição pode mudar
export const MAX_ROSTO_TENTATIVAS = 3;

/** Em quantos ms perguntar de novo, ou null para parar. */
export function proximaConsulta(resposta, tentativasRosto = 0) {
  const selos = resposta?.selos || [];
  if (selos.some((s) => s.estado === "fila" || s.estado === "renderizando")) return ESPERA_RENDER_MS;
  if (resposta?.rosto_pendente && selos.length && tentativasRosto < MAX_ROSTO_TENTATIVAS) return ESPERA_ROSTO_MS;
  return null;
}

/** Os selos prontos que estão na tela no instante `tempo` (da fonte): começa em t0 e acaba ANTES de t1
 *  (na emenda entre partes o "Continua" cede o quadro ao "PARTE n"). */
export function selosNaTela(selos, tempo) {
  return (selos || []).filter((s) => s.estado === "ok" && s.arquivo && tempo >= s.t0 && tempo < s.t1);
}

/**
 * Quantos segundos do WebM já passaram no instante `tempo` da fonte. Na exportação o WebM
 * corre na SAÍDA (sem o que o corte tirou); o player pula os cortes, então a conta é a
 * diferença das duas posições na saída. Dentro de um corte (None), cai na diferença simples.
 */
export function tempoNoSelo(selo, tempo, cortes, dur) {
  const a = fonteParaSaida(selo.t0, cortes || [], dur);
  const b = fonteParaSaida(tempo, cortes || [], dur);
  const s = a != null && b != null ? b - a : tempo - selo.t0;
  return Math.max(0, s);
}

/** Aviso de uma linha para quem olha a prévia: só quando algum selo não pôde ser desenhado. */
export function avisoDosSelos(selos) {
  const lista = selos || [];
  const falhou = lista.filter((s) => s.estado === "falhou" || s.estado === "indisponivel");
  if (!falhou.length) return "";
  const motivo = falhou[0].estado === "indisponivel" ? "o Remotion não está instalado" : (falhou[0].erro || "o render falhou");
  return `Selo da série fora da prévia: ${motivo}`;
}
