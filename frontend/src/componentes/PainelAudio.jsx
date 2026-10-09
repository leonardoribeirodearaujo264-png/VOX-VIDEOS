import { useState } from "react";
import * as Ic from "../icones.jsx";
import { Botao, Interruptor, Linha, Secao, Slider } from "../ui.jsx";

/** Uma opcao com interruptor e ajustes opcionais.
 *  Fica fora do componente de proposito: declarada dentro do render, seria
 *  recriada a cada tecla e os campos de dentro perderiam o foco. */
function Opcao({ ligado, aoLigar, nome, descricao, aberto, aoAbrir, children }) {
  return (
    <div className="rounded-lg border border-zinc-800 bg-zinc-900/40">
      <div className="flex items-center justify-between gap-2 px-3 py-2.5">
        <button onClick={() => children && aoAbrir()}
          className="flex min-w-0 flex-1 items-center gap-1.5 text-left">
          <span className="truncate text-[12px] text-zinc-200">{nome}</span>
          {children && <Ic.Engrenagem t={11}
            className={aberto ? "text-emerald-400" : "text-zinc-600"} />}
        </button>
        <Interruptor ligado={ligado} aoMudar={aoLigar} />
      </div>
      {descricao && (
        <p className="px-3 pb-2.5 text-[10px] leading-relaxed text-zinc-600">{descricao}</p>
      )}
      {children && aberto && (
        <div className="space-y-2.5 border-t border-zinc-800 px-3 py-2.5">{children}</div>
      )}
    </div>
  );
}

export default function PainelAudio({ auto, aoMudar, silencios, analisando,
  aoAnalisar, erro }) {
  const [aberto, setAberto] = useState(null);
  const m = (k) => (v) => aoMudar({ [k]: v });
  const prop = (k) => ({
    ligado: !!auto[k], aoLigar: m(k), aberto: aberto === k,
    aoAbrir: () => setAberto((a) => (a === k ? null : k)),
  });

  return (
    <div className="space-y-3 p-3 pb-6">
      <Secao titulo="Tratamento da voz">
        <Opcao {...prop("normalizar")} nome="Normalizar"
          descricao="Leva a voz para −14 LUFS, o alvo de Reels e TikTok." />
        <Opcao {...prop("reduzir_ruido")} nome="Reduzir ruído"
          descricao="Filtro afftdn: tira chiado de fundo constante." />
        <Opcao {...prop("melhorar_voz")} nome="Melhorar voz"
          descricao="Corta graves de sala e abre a faixa de presença da fala." />
      </Secao>

      <Secao titulo="Ritmo">
        <Opcao {...prop("remover_silencios")} nome="Remover silêncios"
          descricao="Corta os trechos sem fala e emenda vídeo e áudio juntos.">
          <Linha rotulo="Silêncio maior que">
            <Slider valor={auto.silencio_minimo} aoMudar={m("silencio_minimo")}
              min={0.2} max={3} passo={0.1} sufixo="s" />
          </Linha>
          <Linha rotulo="Manter margem">
            <Slider valor={auto.silencio_margem} aoMudar={m("silencio_margem")}
              min={0} max={0.6} passo={0.05} sufixo="s" />
          </Linha>
          <Linha rotulo="Limiar">
            <Slider valor={auto.silencio_limiar} aoMudar={m("silencio_limiar")}
              min={-60} max={-15} sufixo="dB" />
          </Linha>
          <Botao variante="normal" onClick={aoAnalisar} disabled={analisando}
            className="w-full justify-center">
            {analisando ? "medindo…" : "Medir neste vídeo"}
          </Botao>
          {erro && <p className="text-[10px] text-red-400">{erro}</p>}
          {silencios && (
            <p className="text-[10px] leading-relaxed text-zinc-400">
              {silencios.silencios.length} trechos · de{" "}
              <span className="font-mono">{silencios.duracao_atual}s</span> para{" "}
              <span className="font-mono text-emerald-400">{silencios.duracao_nova}s</span>
              {" "}(−{silencios.economia}s)
            </p>
          )}
        </Opcao>
      </Secao>
    </div>
  );
}
