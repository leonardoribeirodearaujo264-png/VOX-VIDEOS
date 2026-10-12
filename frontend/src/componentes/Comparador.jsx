import { useCallback, useEffect, useRef, useState } from "react";
import * as Ic from "../icones.jsx";
import { Botao, IconeBotao } from "../ui.jsx";

/** Comparacao das tres edicoes, ocupando a area central.
 *
 *  Ficava na coluna da direita, com ~300 px de largura: tres videos 9:16
 *  empilhados ali sao pequenos demais para alguem decidir. Comparar e a
 *  tarefa principal enquanto dura, entao toma o espaco principal.
 *
 *  Os tres tocam em sincronia e em laco, para a diferenca de ritmo (corte de
 *  silencio) aparecer lado a lado em vez de depender da memoria.
 */
export default function Comparador({ versoes, previas, urlPrevia, atual,
  aoEscolher, aoFechar, ocupado }) {
  const refs = useRef({});
  const [tocando, setTocando] = useState(true);
  // estado REAL dos elementos: o navegador pode recusar o autoplay, e um
  // rotulo dizendo "tocando" sobre tres quadros parados parece defeito
  const [rodando, setRodando] = useState(false);

  const itens = (versoes || []).filter((v) => previas?.[v.id]);

  /** Toca ou pausa os tres de uma vez.
   *
   *  Precisa ser uma funcao, e nao so um efeito sobre `tocando`: o botao de
   *  play no meio do video chamava setTocando(true) quando o estado JA era
   *  true, o React nao re-renderizava e o efeito nunca rodava de novo -- o
   *  botao simplesmente nao fazia nada. */
  const comandar = useCallback(async (ligar) => {
    const vs = Object.values(refs.current).filter(Boolean);
    if (!ligar) {
      vs.forEach((v) => v.pause());
      setRodando(false);
      return;
    }
    const r = await Promise.all(vs.map((v) =>
      v.play().then(() => true).catch(() => false)));
    setRodando(r.some(Boolean));
  }, []);

  useEffect(() => { comandar(tocando); }, [tocando, itens.length, comandar]);

  const reiniciar = () => {
    Object.values(refs.current).forEach((v) => { if (v) v.currentTime = 0; });
    comandar(true);
    setTocando(true);
  };

  if (!itens.length) return null;

  return (
    <section className="flex min-h-0 min-w-0 flex-1 flex-col bg-[#0b0b0d]">
      <div className="flex shrink-0 items-center gap-2 border-b border-zinc-800 px-3 py-2">
        <Ic.Camada t={14} className="text-emerald-400" />
        <span className="text-[12px] font-semibold text-zinc-100">
          Três edições do mesmo vídeo
        </span>
        <span className="text-[11px] text-zinc-500">
          {rodando ? "tocando em sincronia" : "pausado"} · escolha uma para aplicar
        </span>
        <div className="flex-1" />
        <IconeBotao icone={tocando ? Ic.Pause : Ic.Play}
          dica={tocando ? "Pausar as três" : "Tocar as três"}
          onClick={() => setTocando((v) => !v)} />
        <IconeBotao icone={Ic.Inicio} dica="Voltar ao começo" onClick={reiniciar} />
        <IconeBotao icone={Ic.Fechar} dica="Voltar ao editor" onClick={aoFechar} />
      </div>

      <div className="grid min-h-0 flex-1 grid-cols-3 gap-3 p-3">
        {itens.map((v) => {
          const sel = atual === v.id;
          return (
            <div key={v.id} className="flex min-h-0 flex-col">
              <div className={`relative min-h-0 flex-1 overflow-hidden rounded-xl border
                ${sel ? "border-emerald-400 ring-1 ring-emerald-400"
                      : "border-zinc-800"}`}>
                <video ref={(el) => { refs.current[v.id] = el; }}
                  src={urlPrevia(previas[v.id])} muted loop playsInline
                  className="h-full w-full bg-black object-contain" />
                {!rodando && (
                  <button onClick={() => { setTocando(true); comandar(true); }}
                    className="absolute inset-0 grid place-items-center bg-black/35
                      transition hover:bg-black/20">
                    <span className="grid h-12 w-12 place-items-center rounded-full
                      bg-emerald-500 text-zinc-950 shadow-lg">
                      <Ic.Play t={20} />
                    </span>
                  </button>
                )}
                <span className={`absolute left-2 top-2 rounded px-2 py-0.5 text-[11px]
                  font-semibold ${sel ? "bg-emerald-400 text-zinc-950"
                                      : "bg-black/70 text-zinc-100"}`}>
                  {v.nome}
                </span>
              </div>
              <p className="mt-2 line-clamp-3 text-[11px] leading-relaxed text-zinc-500">
                {v.descricao}
              </p>
              <Botao variante={sel ? "normal" : "forte"} icone={sel ? Ic.Ok : Ic.Camada}
                onClick={() => aoEscolher(v.id)} disabled={ocupado}
                className="mt-2 w-full justify-center">
                {sel ? "Aplicada" : "Usar esta"}
              </Botao>
            </div>
          );
        })}
      </div>
    </section>
  );
}
