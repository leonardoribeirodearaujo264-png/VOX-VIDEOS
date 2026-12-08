import { useEffect, useRef, useState } from "react";
import * as Ic from "../icones.jsx";
import { Botao, Vazio, tempo } from "../ui.jsx";
import { montarBlocos } from "../legenda.js";

/** Transcricao editavel.
 *
 *  O texto e do usuario; os tempos continuam sendo os do Whisper. Editar uma
 *  palavra muda a legenda na hora, porque e a mesma lista que alimenta o
 *  preview e o render — nao ha copia paralela.
 */
export default function Transcricao({
  palavras, aoMudar, preset, tempoAtual, aoMudarTempo, aoTranscrever,
  transcrevendo, salvando,
}) {
  const [edit, setEdit] = useState(null);
  const ativo = useRef(null);

  const blocos = palavras?.length
    ? montarBlocos(palavras, preset?.max_palavras || 5) : [];

  useEffect(() => {
    ativo.current?.scrollIntoView({ block: "nearest", behavior: "smooth" });
  }, [Math.floor(tempoAtual * 2)]);

  if (!palavras?.length) {
    return (
      <div className="p-4">
        <Vazio>
          Ainda não há transcrição deste vídeo.<br />
          O reconhecimento roda nesta máquina, sem enviar nada para fora.
        </Vazio>
        <Botao variante="forte" icone={Ic.Faisca} onClick={aoTranscrever}
          disabled={transcrevendo} className="mt-3 w-full justify-center">
          {transcrevendo ? "transcrevendo…" : "Transcrever agora"}
        </Botao>
      </div>
    );
  }

  const trocar = (indiceGlobal, texto) => {
    const novo = palavras.map((w, i) => i === indiceGlobal ? { ...w, text: texto } : w);
    aoMudar(novo);
  };
  const apagar = (indiceGlobal) => aoMudar(palavras.filter((_, i) => i !== indiceGlobal));

  let n = -1;
  return (
    <div className="p-2">
      <div className="mb-2 flex items-center justify-between px-1">
        <span className="text-[11px] text-zinc-500">
          {palavras.length} palavras · {blocos.length} blocos
        </span>
        <span className="text-[11px] text-zinc-600">
          {salvando ? "salvando…" : "clique para editar"}
        </span>
      </div>

      {blocos.map((b, bi) => {
        const atual = tempoAtual >= b.inicio - 0.06 && tempoAtual <= b.fim + 0.08;
        return (
          <div key={bi} ref={atual ? ativo : null}
            className={`mb-1 rounded-md border px-2 py-1.5 transition
              ${atual ? "border-emerald-400/50 bg-emerald-500/10"
                      : "border-transparent hover:bg-zinc-800/50"}`}>
            <button onClick={() => aoMudarTempo(b.inicio)}
              className="mb-0.5 font-mono text-[11px] text-zinc-500 hover:text-emerald-400">
              {tempo(b.inicio)}.{String(Math.floor((b.inicio % 1) * 100)).padStart(2, "0")}
            </button>
            <div className="flex flex-wrap gap-x-1 gap-y-0.5">
              {b.palavras.map((w) => {
                n += 1;
                const idx = n;
                const falando = tempoAtual >= w.start && tempoAtual <= w.end;
                if (edit === idx) {
                  return (
                    <input key={idx} autoFocus defaultValue={w.text}
                      onBlur={(e) => { trocar(idx, e.target.value); setEdit(null); }}
                      onKeyDown={(e) => {
                        if (e.key === "Enter") e.currentTarget.blur();
                        if (e.key === "Escape") setEdit(null);
                      }}
                      className="w-20 rounded border border-emerald-500 bg-zinc-950
                        px-1 text-[12px] text-zinc-100 outline-none" />
                  );
                }
                return (
                  <span key={idx} className="group/p relative">
                    <button onClick={() => setEdit(idx)}
                      onDoubleClick={() => aoMudarTempo(w.start)}
                      className={`rounded px-0.5 text-[12px] transition
                        ${falando ? "bg-emerald-400 text-zinc-950"
                                  : "text-zinc-300 hover:bg-zinc-700"}`}>
                      {w.text}
                    </button>
                    <button onClick={() => apagar(idx)} title="remover palavra"
                      className="absolute -right-1 -top-1 hidden h-3 w-3 place-items-center
                        rounded-full bg-red-500 text-[11px] text-white group-hover/p:grid">×</button>
                  </span>
                );
              })}
            </div>
          </div>
        );
      })}

      <Botao variante="fantasma" icone={Ic.Faisca} onClick={aoTranscrever}
        disabled={transcrevendo} className="mt-2 w-full justify-center">
        {transcrevendo ? "transcrevendo…" : "Transcrever de novo"}
      </Botao>
    </div>
  );
}
