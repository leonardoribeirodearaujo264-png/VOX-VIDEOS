import { formatarDuracao } from "../resumoProjeto.js";
import { rotuloDaParte } from "../serie.js";

/** Marcas da série na timeline: uma linha vertical em cada ponto de divisão e um
 *  chip "PARTE n" no começo de cada parte (dentro da faixa da régua, sem
 *  ocupar altura: a timeline não cresce). Só aparece quando há 2 partes ou mais.
 *  Clicar no chip leva o cursor ao começo da parte. `emX` é o mesmo da timeline
 *  (tempo da FONTE -> px), então as linhas ficam sobre os mesmos instantes. */
export default function FaixaSerie({ partes, formato = "parte", emX, aoIr }) {
  if (!partes || partes.length < 2) return null;
  const total = partes.length;
  return (
    <div className="pointer-events-none absolute inset-0 z-[25]" data-faixa-serie aria-label="Partes da série">
      {partes.slice(1).map((p) => (
        <div key={`linha-${p.n}`} data-ponto-serie className="absolute bottom-0 top-0 w-px bg-pink-400/70"
          style={{ left: emX(p.ini) }} />
      ))}
      {partes.map((p) => {
        const rotulo = rotuloDaParte(p.n, total, formato);
        return (
          <button key={`chip-${p.n}`} type="button" data-chip-parte={p.n}
            onMouseDown={(e) => e.stopPropagation()}
            onClick={() => aoIr(p.ini)}
            title={`${rotulo} · ${formatarDuracao(p.saida)} na saída · começa em ${p.ini.toFixed(2).replace(".", ",")} s do vídeo original`}
            aria-label={`${rotulo}, ${formatarDuracao(p.saida)} na saída. Ir para o começo desta parte.`}
            className="pointer-events-auto absolute top-[3px] rounded-full border border-pink-300/60 bg-pink-500/80 px-2 py-px
              text-[10px] font-bold leading-4 tracking-wide text-white shadow transition hover:bg-pink-400
              focus-visible:outline focus-visible:outline-2 focus-visible:outline-white"
            style={{ left: emX(p.ini) + 3 }}>
            {rotulo}
          </button>
        );
      })}
    </div>
  );
}
