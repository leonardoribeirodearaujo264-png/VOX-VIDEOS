import { useEffect, useState } from "react";
import ImagemSegura from "./ImagemSegura.jsx";
import { api } from "../api.js";
import * as Ic from "../icones.jsx";
import { Botao, Vazio } from "../ui.jsx";
import {
  ehChave, estiloPalavra, estilosDoPreset, montarBlocos,
} from "../legenda.js";
import LegendasPremium from "./LegendasPremium.jsx";
import { TEMPO_AMOSTRA, blocoAmostra } from "../legendaPremium.js";

const L_CARD = 150;   // largura do card, em px

/** Galeria de estilos.
 *
 *  Cada card e o frame real do video com a legenda desenhada pelo MESMO codigo
 *  que desenha o preview grande. Quando o backend ja queimou os PNGs pelo
 *  libass, o frame de fundo vem do proprio render — entao o card e o motor
 *  final, nao um desenho parecido.
 */
export default function Galeria({ projeto, estilos, atual, aoEscolher, palavras,
  temFrame, aoGerarFrame, gerando, aoEspiar,
  presets, aoAplicarPreset, aoSalvarPreset, aoApagarPreset }) {
  const [hover, setHover] = useState(null);
  // o passo da animacao precisa ser estado: lido direto do relogio durante o
  // render, o numero mudaria sem ninguem pedir novo desenho e o card ficaria
  // parado
  const [passo, setPasso] = useState(0);
  const [nomePreset, setNomePreset] = useState("");
  useEffect(() => {
    if (!hover) return;
    setPasso(0);
    const t = setInterval(() => setPasso((n) => n + 1), 420);
    return () => clearInterval(t);
  }, [hover]);

  if (!estilos?.length) return <Vazio>carregando estilos…</Vazio>;

  const frase = (palavras || []).slice(0, 8);

  return (
    <div className="p-3">
      <div className="mb-2.5 flex items-center justify-between gap-2">
        <p className="min-w-0 text-[11px] leading-relaxed text-zinc-500">
          Passe o mouse para ver no vídeo. Clique para aplicar.
        </p>
        {!temFrame && (
          <Botao variante="fantasma" icone={Ic.Faisca} onClick={aoGerarFrame}
            disabled={gerando}
            dica="Escolhe o melhor quadro do vídeo (rosto visível e bem iluminado) e queima os estilos nele pelo mesmo motor do render.">
            {gerando ? "gerando…" : "Melhorar"}
          </Botao>
        )}
      </div>

      <div className="grid grid-cols-2 gap-2.5">
        {estilos.map((e) => {
          const p = e.params;
          const sel = atual === e.id;
          const ativo = hover === e.id;
          const bloco = frase.length
            ? montarBlocos(frase, p.max_palavras)[0]
            : { palavras: [{ text: "assim" }, { text: "fica" }, { text: "a" }, { text: "legenda" }] };
          const palavrasCard = bloco.palavras.slice(0, p.max_palavras);
          // no hover a palavra destacada anda, imitando a locucao
          const idx = ativo
            ? passo % palavrasCard.length
            : Math.min(1, palavrasCard.length - 1);
          const escala = L_CARD / 1080;
          // estilo premium: amostra estática pelo porte do componente Remotion,
          // num instante em que todas as entradas já terminaram
          const premium = e.premium || p?.premium;

          return (
            <button key={e.id} onClick={() => { aoEspiar?.(null); aoEscolher(e.id); }}
              onMouseEnter={() => { setHover(e.id); aoEspiar?.(e.id); }}
              onMouseLeave={() => { setHover(null); aoEspiar?.(null); }}
              className={`group overflow-hidden rounded-lg border text-left transition
                ${sel ? "border-emerald-400 ring-1 ring-emerald-400"
                     : "border-zinc-800 hover:border-zinc-600"}`}>
              <div className="relative bg-zinc-900"
                style={{ width: "100%", aspectRatio: "9/16" }}>
                <ImagemSegura draggable={false} loading="lazy" decoding="async"
                  src={api.cartao(projeto.id)}
                  className="absolute inset-0 h-full w-full bg-zinc-800 object-cover" />
                {premium ? (
                  <LegendasPremium blocos={[blocoAmostra(premium, frase)]} tempo={TEMPO_AMOSTRA}
                    largura={L_CARD} altura={L_CARD * 16 / 9} />
                ) : (
                <div style={{ ...estilosDoPreset(p, escala), fontSize: `${p.tamanho * escala}px` }}>
                  {palavrasCard.map((w, i) => (
                    <span key={i} style={estiloPalavra(p, escala, {
                      ativa: i === idx, chave: ehChave(w.text), manual: !!w.destaque, indice: i,
                      progresso: i < idx ? 1 : i > idx ? 0 : 0.5, futura: i > idx,
                    })}>{w.text}{i < palavrasCard.length - 1 ? " " : ""}</span>
                  ))}
                </div>
                )}
                {sel && (
                  <span className="absolute right-1.5 top-1.5 grid h-5 w-5 place-items-center
                    rounded-full bg-emerald-400 text-zinc-950"><Ic.Ok t={12} /></span>
                )}
              </div>
              <div className="px-2 py-1.5">
                <p className={`truncate text-[11px] font-semibold
                  ${sel ? "text-emerald-300" : "text-zinc-300"}`}>{e.nome}</p>
                <p className="mt-0.5 line-clamp-2 text-[11px] leading-tight text-zinc-600">
                  {e.descricao}
                </p>
              </div>
            </button>
          );
        })}
      </div>

      {/* Presets de PROJETO: guardam estilo, marca, fundo, audio e saida de
          uma vez. Ficam aqui porque e onde o usuario escolhe a aparencia. */}
      <div className="mt-4 space-y-2 border-t border-zinc-800 pt-3">
        <h3 className="text-[11px] font-semibold uppercase tracking-[.14em] text-zinc-500">
          Meus presets
        </h3>
        {(presets || []).length === 0 && (
          <p className="text-[11px] leading-relaxed text-zinc-600">
            Configure estilo, marca, fundo e áudio e salve tudo como um preset
            para reusar no próximo vídeo.
          </p>
        )}
        {(presets || []).map((pr) => (
          <div key={pr.id} className="flex items-center gap-1.5">
            <button onClick={() => aoAplicarPreset(pr.id)}
              className="flex-1 truncate rounded border border-zinc-700 bg-zinc-900
                px-2 py-1 text-left text-[11px] text-zinc-200 hover:border-emerald-500">
              {pr.nome}
            </button>
            <button onClick={() => aoApagarPreset(pr.id)} title="apagar"
              className="rounded p-1 text-zinc-500 hover:bg-red-500/20 hover:text-red-300">
              <Ic.Lixeira t={12} />
            </button>
          </div>
        ))}
        <div className="flex gap-1.5">
          <input value={nomePreset} onChange={(ev) => setNomePreset(ev.target.value)}
            placeholder="Nome do preset"
            className="flex-1 rounded border border-zinc-700 bg-zinc-900 px-2 py-1
              text-[11px] text-zinc-100 outline-none focus:border-emerald-500" />
          <Botao variante="normal" disabled={!nomePreset.trim()}
            onClick={() => { aoSalvarPreset(nomePreset.trim()); setNomePreset(""); }}>
            Salvar
          </Botao>
        </div>
      </div>
    </div>
  );
}