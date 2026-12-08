// Dados do diálogo "Adicionar parte n". Puro: o componente só desenha o que sai daqui.
import { ALVO_PADRAO_S, MINIMO_SAIDA_S, partesDaSerie, sugerirPontos, validarPonto } from "./serie.js";

export const ALVOS = [
  { id: "30", rotulo: "30 s" },
  { id: "60", rotulo: "60 s" },
  { id: "90", rotulo: "90 s" },
  { id: "metade", rotulo: "Metade" },
];
export const ALVO_PADRAO_ID = String(ALVO_PADRAO_S);

/** Segundos de SAÍDA que a parte nova tenta ter. "metade" = metade do que resta na última parte. */
export function alvoEmSegundos(id, saidaDaUltimaParte) {
  if (id === "metade") return Math.max(0, saidaDaUltimaParte / 2);
  const n = Number(id);
  return Number.isFinite(n) && n > 0 ? n : ALVO_PADRAO_S;
}

/**
 * Tudo que o diálogo mostra. `n` é a parte que vai nascer. A divisão sempre acontece dentro
 * da ÚLTIMA parte atual (a anterior termina no ponto novo).
 */
export function opcoesDoDialogo({ projeto, palavras, tempoAtual, alvoId = ALVO_PADRAO_ID, max = 5 }) {
  const dur = Number(projeto?.video?.duracao) || 0;
  const fps = Number(projeto?.video?.fps) || 30;
  const cortes = projeto?.cortes || [];
  const serie = projeto?.serie;
  const partes = dur > 0 ? partesDaSerie({ serie, cortes, dur }) : [];
  const ultima = partes[partes.length - 1];
  const pontos = serie?.pontos || [];
  const base = { n: partes.length + 1, partes, alvoId };
  if (!ultima) return { ...base, ultimaSaida: 0, sugestoes: [], cursor: null, cabe: false, semTranscricao: true };

  const alvo = alvoEmSegundos(alvoId, ultima.saida);
  const comTexto = (palavras || []).some((w) => (w.type ?? "word") === "word");
  const sugestoes = sugerirPontos({ palavras, cortes, dur, fps, alvoSaida: alvo, pontos, max })
    .map((s) => ({ t: s.t, frase: s.fraseAntes, saidaAntes: s.saidaPrimeira, saidaDepois: s.saidaResto }));
  const ultimoPonto = pontos.length ? Math.max(...pontos) : 0;
  const cursor = tempoAtual <= ultimoPonto + 1e-3
    ? { ok: false, motivo: `O cursor está dentro de uma parte anterior. Leve-o para depois de ${ultimoPonto.toFixed(1).replace(".", ",")} s ou junte as partes.` }
    : validarPonto({ palavras, cortes, dur, fps, pontos, t: tempoAtual });
  return {
    ...base,
    ultimaSaida: ultima.saida,
    // cabe outra parte só se sobrar tempo para duas partes de pelo menos o mínimo
    cabe: ultima.saida >= 2 * MINIMO_SAIDA_S,
    semTranscricao: !comTexto,
    sugestoes,
    cursor: cursor.ok ? { ok: true, t: cursor.ponto } : { ok: false, motivo: cursor.motivo },
  };
}
