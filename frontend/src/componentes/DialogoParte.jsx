import { useEffect, useMemo, useRef, useState } from "react";
import * as Ic from "../icones.jsx";
import { formatarDuracao } from "../resumoProjeto.js";
import { adicionarPonto, removerPonto, rotuloDaParte } from "../serie.js";
import { ALVOS, ALVO_PADRAO_ID, opcoesDoDialogo } from "../dialogoParte.js";

const seg = (t) => `${t.toFixed(1).replace(".", ",")} s`;

/** "Adicionar parte n": escolhe onde o vídeo se divide. Só mexe em `projeto.serie`
 *  (pontos na fonte); o vídeo e os cortes não mudam. `aoAplicar(serie)` grava. */
export default function DialogoParte({ projeto, palavras, tempoAtual: tempoAoAbrir, aoAplicar, aoFechar }) {
  // o cursor vale no instante em que o diálogo abriu: o que a pessoa lê é o que 'Dividir aqui' usa
  const [tempoAtual] = useState(tempoAoAbrir);
  const [alvoId, setAlvoId] = useState(ALVO_PADRAO_ID);
  const [aviso, setAviso] = useState("");
  const fechar = useRef(null);
  const raiz = useRef(null);
  useEffect(() => {
    const antes = document.activeElement;
    fechar.current?.focus();
    return () => antes?.focus?.();   // o foco volta ao botão que abriu o diálogo
  }, []);
  // Tab não sai do diálogo para a tela de baixo
  const prenderTab = (e) => {
    if (e.key !== "Tab" || !raiz.current) return;
    const f = [...raiz.current.querySelectorAll("button:not([disabled])")];
    if (!f.length) return;
    const primeiro = f[0], ultimo = f[f.length - 1];
    if (e.shiftKey && document.activeElement === primeiro) { e.preventDefault(); ultimo.focus(); }
    else if (!e.shiftKey && document.activeElement === ultimo) { e.preventDefault(); primeiro.focus(); }
  };

  const o = useMemo(
    () => opcoesDoDialogo({ projeto, palavras, tempoAtual, alvoId }),
    [projeto, palavras, tempoAtual, alvoId],
  );
  const dividir = (t) => { aoAplicar(adicionarPonto(projeto?.serie, t)); aoFechar(); };
  const juntar = (n) => { aoAplicar(removerPonto(projeto?.serie, n, projeto?.video?.duracao)); setAviso(`Partes ${n} e ${n + 1} voltaram a ser uma só.`); };

  return (
    <div className="fixed inset-0 z-50 grid place-items-center bg-black/70 p-4" data-dialogo-parte
      onClick={(e) => e.target === e.currentTarget && aoFechar()}>
      <div ref={raiz} onKeyDown={prenderTab} role="dialog" aria-modal="true" aria-labelledby="dialogo-parte-titulo"
        className="flex max-h-[90vh] w-[560px] max-w-full flex-col rounded-xl border border-zinc-700 bg-zinc-900 shadow-2xl">
        <header className="flex shrink-0 items-center gap-2 border-b border-zinc-800 px-4 py-3">
          <h2 id="dialogo-parte-titulo" className="min-w-0 flex-1 text-[14px] font-semibold text-zinc-100">
            Adicionar parte {o.n}
          </h2>
          <button ref={fechar} type="button" onClick={aoFechar} title="Fechar (Esc)" aria-label="Fechar"
            className="grid h-7 w-7 place-items-center rounded-r1 text-zinc-500 hover:bg-zinc-800 hover:text-zinc-100">
            <Ic.Fechar t={14} />
          </button>
        </header>

        <div className="min-h-0 flex-1 space-y-4 overflow-y-auto px-4 py-3 text-[12px]">
          <p className="text-zinc-400">
            O vídeo é dividido dentro de uma só edição. A parte {o.n - 1} termina onde você escolher e a parte {o.n} começa ali.
            Os cortes que você já fez continuam valendo.
          </p>

          {!o.cabe ? (
            <p data-sem-espaco className="rounded-r1 border border-amber-900/60 bg-amber-950/30 p-2 text-amber-200">
              A última parte tem só {seg(o.ultimaSaida)} no arquivo final. Para criar outra são necessários pelo menos 12 s.
            </p>
          ) : (
            <>
              <fieldset>
                <legend id="dialogo-parte-alvo" className="mb-1 text-zinc-500">Tamanho desejado para a parte {o.n - 1}</legend>
                <div role="radiogroup" aria-labelledby="dialogo-parte-alvo" className="flex gap-1.5">
                  {ALVOS.map((a) => (
                    <button key={a.id} type="button" role="radio" aria-checked={alvoId === a.id} onClick={() => { setAlvoId(a.id); setAviso(""); }}
                      className={`rounded-full border px-3 py-1 transition ${alvoId === a.id
                        ? "border-emerald-500 bg-emerald-500/15 text-emerald-200"
                        : "border-zinc-700 text-zinc-300 hover:bg-zinc-800"}`}>
                      {a.rotulo}
                    </button>
                  ))}
                </div>
              </fieldset>

              <section aria-label="Sugestões de divisão">
                <h3 className="mb-1 text-zinc-500">Sugestões (depois de um fim de frase)</h3>
                {o.semTranscricao ? (
                  <p className="text-zinc-500">Sem transcrição não há sugestão. Use o cursor abaixo.</p>
                ) : o.sugestoes.length === 0 ? (
                  <p className="text-zinc-500">Nenhum ponto bom neste tamanho. Tente outro ou use o cursor.</p>
                ) : (
                  <ul className="space-y-1.5">
                    {o.sugestoes.map((s) => (
                      <li key={s.t} data-sugestao className="flex items-center gap-2 rounded-r1 border border-zinc-800 bg-zinc-950/40 p-2">
                        <div className="min-w-0 flex-1">
                          <p className="truncate text-zinc-200" title={s.frase}>…{s.frase}</p>
                          <p className="text-zinc-500">
                            em {seg(s.t)} · parte {o.n - 1}: {formatarDuracao(s.saidaAntes)} · parte {o.n}: {formatarDuracao(s.saidaDepois)}
                          </p>
                        </div>
                        <button type="button" onClick={() => dividir(s.t)}
                          className="shrink-0 rounded-r1 bg-emerald-500 px-2.5 py-1 font-semibold text-zinc-950 hover:bg-emerald-400">
                          Dividir aqui
                        </button>
                      </li>
                    ))}
                  </ul>
                )}
              </section>

              <section aria-label="No cursor" data-no-cursor className="flex items-center gap-2 rounded-r1 border border-zinc-800 p-2">
                <div className="min-w-0 flex-1">
                  <p className="text-zinc-200">No cursor ({seg(tempoAtual)} do vídeo original)</p>
                  {o.cursor && !o.cursor.ok && <p className="text-amber-300">{o.cursor.motivo}</p>}
                </div>
                <button type="button" disabled={!o.cursor?.ok} onClick={() => dividir(o.cursor.t)}
                  className="shrink-0 rounded-r1 border border-zinc-600 px-2.5 py-1 text-zinc-100 hover:bg-zinc-800 disabled:opacity-40">
                  Dividir aqui
                </button>
              </section>
            </>
          )}

          {o.partes.length > 1 && (
            <section aria-label="Partes atuais">
              <h3 className="mb-1 text-zinc-500">Partes atuais</h3>
              <ul className="space-y-1">
                {o.partes.map((p) => (
                  <li key={p.n} data-parte-atual={p.n} className="flex items-center gap-2 text-zinc-300">
                    <span className="min-w-0 flex-1">
                      {rotuloDaParte(p.n, o.partes.length)} · {formatarDuracao(p.saida)} no arquivo final · começa em {seg(p.ini)}
                    </span>
                    {p.n < o.partes.length && (
                      <button type="button" onClick={() => juntar(p.n)}
                        title={`Junta a parte ${p.n} com a ${p.n + 1}`}
                        className="shrink-0 rounded-r1 border border-zinc-700 px-2 py-0.5 text-zinc-400 hover:bg-zinc-800">
                        Juntar com a seguinte
                      </button>
                    )}
                  </li>
                ))}
              </ul>
            </section>
          )}
          {aviso && <p role="status" className="text-emerald-300">{aviso}</p>}
        </div>
      </div>
    </div>
  );
}
