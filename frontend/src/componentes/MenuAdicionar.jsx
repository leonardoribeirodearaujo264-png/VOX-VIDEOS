import { useEffect, useRef, useState } from "react";
import * as Ic from "../icones.jsx";

/** Botao "+" da timeline.
 *
 *  Junta num lugar so as coisas que davam para acrescentar ao video mas
 *  estavam espalhadas em abas diferentes -- era preciso saber de antemao que
 *  "cena" morava em Fundo e "icone" em Elementos. Aqui a pergunta e a do
 *  usuario ("o que eu quero acrescentar?"), nao a da arquitetura.
 */
export default function MenuAdicionar({ aoAdicionarCena, aoAdicionarElemento,
  aoTranscrever, aoImportar, temTranscricao, ocupado }) {
  const [aberto, setAberto] = useState(false);
  const caixa = useRef(null);
  const entrada = useRef(null);

  useEffect(() => {
    if (!aberto) return;
    const fora = (e) => { if (!caixa.current?.contains(e.target)) setAberto(false); };
    document.addEventListener("mousedown", fora);
    return () => document.removeEventListener("mousedown", fora);
  }, [aberto]);

  const itens = [
    {
      icone: Ic.Filme, nome: "Vídeo ou imagem na tela",
      dica: "Cobre o vídeo no trecho escolhido, como um corte de B-roll.",
      fn: () => aoAdicionarCena("cobrir"),
    },
    {
      icone: Ic.Camada, nome: "Cena atrás da pessoa",
      dica: "Entra no fundo, com a pessoa recortada na frente.",
      fn: () => aoAdicionarCena("atras"),
    },
    {
      icone: Ic.Faisca, nome: "Elemento gráfico",
      dica: "Ícone com cor, tamanho e tempo próprios.",
      fn: aoAdicionarElemento,
    },
    {
      icone: Ic.Texto, nome: temTranscricao ? "Legendas (já transcrito)" : "Legendas",
      dica: temTranscricao ? "Ajuste o estilo na aba Legendas."
        : "Reconhece a fala para gerar os blocos de legenda.",
      fn: temTranscricao ? null : aoTranscrever,
    },
    {
      icone: Ic.Upload, nome: "Outro vídeo (novo projeto)",
      dica: "Importa um arquivo e abre como projeto separado.",
      fn: () => entrada.current?.click(),
    },
  ];

  return (
    <div className="relative" ref={caixa}>
      <button onClick={() => setAberto((v) => !v)} disabled={ocupado}
        title="Adicionar ao vídeo"
        className="grid h-8 w-8 place-items-center rounded-md bg-emerald-500
          text-zinc-950 transition hover:bg-emerald-400 disabled:opacity-40">
        <Ic.Mais t={16} />
      </button>

      <input ref={entrada} type="file" accept="video/*" className="hidden"
        onChange={(e) => {
          const f = e.target.files?.[0];
          if (f) aoImportar(f);
          e.target.value = "";
          setAberto(false);
        }} />

      {aberto && (
        <div className="absolute bottom-full left-0 z-50 mb-1.5 w-[270px]
          overflow-hidden rounded-lg border border-zinc-700 bg-zinc-900 shadow-2xl">
          {itens.map((i) => (
            <button key={i.nome} disabled={!i.fn}
              onClick={() => { i.fn?.(); setAberto(false); }}
              className="flex w-full items-start gap-2.5 px-3 py-2.5 text-left
                transition hover:bg-zinc-800 disabled:opacity-40
                disabled:hover:bg-transparent">
              <i.icone t={15} className="mt-0.5 shrink-0 text-emerald-400" />
              <span className="min-w-0">
                <span className="block text-[11px] text-zinc-100">{i.nome}</span>
                <span className="mt-0.5 block text-[10px] leading-relaxed text-zinc-500">
                  {i.dica}
                </span>
              </span>
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
