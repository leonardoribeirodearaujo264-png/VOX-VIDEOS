import { useState } from "react";
import * as Ic from "../icones.jsx";
import { Selecao, Botao, Interruptor, Linha, Secao, Slider } from "../ui.jsx";
import { INTENSIDADES } from "../emendas.js";
import BloqueioRemotion from "./BloqueioRemotion.jsx";

/** Painel de edicao assistida.
 *
 *  Tudo aqui roda local, com FFmpeg e faster-whisper. Nenhuma opcao chama
 *  servico externo nem consome credito. As que este computador nao consegue
 *  fazer de forma honesta nao estao na lista: nao ha botao que nao funcione.
 *
 *  "Editar automaticamente" exige o Remotion (motion graphics): com
 *  `remotion.pronto === false` o botao fica desabilitado e o BloqueioRemotion
 *  diz o que falta e oferece instalar (`aoInstalarRemotion` abre o modal).
 *  Sem a prop `remotion` (tela sem o estado ainda) nada e bloqueado: o
 *  backend tem a mesma trava e devolve o motivo.
 */
/** Fica fora do componente de proposito: declarada dentro do render, ela
 *  seria recriada a cada mudanca e os campos de dentro perderiam o foco a
 *  cada tecla digitada. */
function Opcao({ ligado, aoLigar, nome, descricao, aberto, aoAbrir, children }) {
  return (
    <div className="rounded-md border border-zinc-800 bg-zinc-900/40">
      <div className="flex items-center justify-between gap-2 px-2.5 py-2">
        <button onClick={() => children && aoAbrir()}
          className="flex min-w-0 flex-1 items-center gap-1.5 text-left">
          <span className="truncate text-[11px] text-zinc-200">{nome}</span>
          {children && <Ic.Engrenagem t={11}
            className={aberto ? "text-emerald-400" : "text-zinc-600"} />}
        </button>
        <Interruptor ligado={ligado} aoMudar={aoLigar} />
      </div>
      {descricao && (
        <p className="px-2.5 pb-2 text-[11px] leading-relaxed text-zinc-600">{descricao}</p>
      )}
      {children && aberto && (
        <div className="space-y-2 border-t border-zinc-800 px-2.5 py-2">{children}</div>
      )}
    </div>
  );
}

export default function EdicaoIA({ auto, aoMudar, silencios, analisando,
  aoAnalisar, aoAuto, rodandoAuto, somenteImagem, remotion, aoInstalarRemotion }) {
  const [aberto, setAberto] = useState(null);
  const m = (k) => (v) => aoMudar({ [k]: v });
  const prop = (k) => ({
    ligado: !!auto[k], aoLigar: m(k), aberto: aberto === k,
    aoAbrir: () => setAberto((a) => (a === k ? null : k)),
  });
  const bloqueado = !!remotion && remotion.pronto === false;

  return (
    <div className="pb-4">
      <div className="px-3 pt-3">
        {bloqueado && (
          <BloqueioRemotion estado={remotion} aoInstalar={aoInstalarRemotion} className="mb-2" />
        )}
        <Botao variante="forte" icone={Ic.Faisca} onClick={aoAuto}
          disabled={rodandoAuto || bloqueado} className="w-full justify-center py-2"
          dica={bloqueado ? "Instale o motion graphics (Remotion) para editar automaticamente" : undefined}>
          {rodandoAuto ? "analisando…" : "EDITAR AUTOMATICAMENTE"}
        </Botao>
        <p className="mt-1.5 text-[11px] leading-relaxed text-zinc-600">
          Analisa o áudio, transcreve, monta os blocos e aplica o estilo —
          tudo antes de renderizar, para você revisar.
        </p>
      </div>

      {!somenteImagem && (
        <>
      <Secao titulo="Áudio">
        <Opcao {...prop("remover_silencios")} nome="Remover silêncios"
          descricao="Corta os trechos sem fala e emenda vídeo e áudio juntos. A emenda cai entre palavras, com folga; o respiro dentro da frase fica.">
          <Linha rotulo="Intensidade" dica="Leve: só pausas longas (1,2 s). Normal: pausas de 0,8 s, respiro de até 1 s dentro da frase fica. Agressiva: a partir de 0,45 s, tira as respiradas longas. Cada emenda cai entre palavras, com folga.">
            <Selecao valor={auto.corte_intensidade || "normal"}
              aoMudar={(v) => aoMudar({ corte_intensidade: v, ...INTENSIDADES[v] })}
              opcoes={[{ v: "leve", r: "Leve" }, { v: "normal", r: "Normal" }, { v: "agressiva", r: "Agressiva" }]} />
          </Linha>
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
          {silencios && (
            <p className="text-[11px] leading-relaxed text-zinc-400">
              {silencios.silencios.length} trechos · de{" "}
              <span className="font-mono">{silencios.duracao_atual}s</span> para{" "}
              <span className="font-mono text-emerald-400">{silencios.duracao_nova}s</span>
              {" "}(−{silencios.economia}s)
            </p>
          )}
        </Opcao>

        <Opcao {...prop("normalizar")} nome="Normalizar áudio"
          descricao="Leva a voz para −14 LUFS, o alvo de Reels e TikTok." />
        <Opcao {...prop("reduzir_ruido")} nome="Reduzir ruído"
          descricao="Filtro afftdn: tira chiado de fundo constante." />
        <Opcao {...prop("melhorar_voz")} nome="Melhorar voz"
          descricao="Corta graves de sala e abre a faixa de presença da fala." />
      </Secao>

        </>
      )}

      <Secao titulo="Imagem">
        <Opcao {...prop("zoom_alternado")} nome="Zoom alternado nos cortes"
          descricao="A cada emenda o enquadramento troca de leve: o corte deixa de aparecer como um pulo.">
          <Linha rotulo="Intensidade">
            <Slider valor={auto.zoom_alternado_intensidade ?? 1.07} aoMudar={m("zoom_alternado_intensidade")}
              min={1.02} max={1.15} passo={0.01} sufixo="x" />
          </Linha>
        </Opcao>
        <Opcao {...prop("zoom_dinamico")} nome="Zoom dinâmico"
          descricao="Aproximação lenta e contínua, para o plano não ficar parado.">
          <Linha rotulo="Intensidade">
            <Slider valor={auto.zoom_intensidade} aoMudar={m("zoom_intensidade")}
              min={1.01} max={1.25} passo={0.01} sufixo="x" />
          </Linha>
        </Opcao>
      </Secao>

      <div className="px-3">
        <p className="rounded-md border border-amber-500/25 bg-amber-500/5 p-2.5
          text-[11px] leading-relaxed text-amber-200/80">
          <strong className="text-amber-200">Fora da lista.</strong> Reenquadramento
          automático por rosto, detecção de melhores momentos e destaque automático
          de palavras importantes não estão aqui porque ainda não entregam
          resultado confiável neste vídeo — preferi não colocar botão que não
          funciona. O rastreio de rosto já existe e é usado para conferir se a
          legenda cobre o rosto.
        </p>
      </div>
    </div>
  );
}
