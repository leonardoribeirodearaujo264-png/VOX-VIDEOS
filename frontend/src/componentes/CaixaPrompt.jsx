import { useState } from "react";
import * as Ic from "../icones.jsx";
import { Botao } from "../ui.jsx";

const EXEMPLOS = [
  "corta os silêncios e deixa a legenda amarela maior",
  "estilo hormozi com zoom",
  "legenda menor, mais embaixo, em minúsculas",
  "desfoca o fundo e põe a marca @seuperfil",
];

/** Pedido em texto que vira ajustes no projeto.
 *
 *  Mostra o que entendeu ANTES de aplicar. Isso existe porque o
 *  interpretador e por regras, nao um modelo de linguagem: ele acerta os
 *  pedidos concretos e erra os abertos, e o usuario precisa ver a diferenca
 *  em vez de descobrir depois no video.
 */
export default function CaixaPrompt({ aoInterpretar, aoAplicar, resultado,
  ocupado, aoLimpar }) {
  const [texto, setTexto] = useState("");

  const enviar = () => {
    const t = texto.trim();
    if (t) aoInterpretar(t);
  };

  return (
    <div className="space-y-2 border-b border-zinc-800 p-3">
      <div className="flex items-center gap-1.5">
        <Ic.Faisca t={12} className="text-emerald-400" />
        <h3 className="text-[10px] font-semibold uppercase tracking-[.14em] text-zinc-500">
          Editar escrevendo
        </h3>
      </div>

      <textarea value={texto} onChange={(e) => setTexto(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) enviar();
        }}
        rows={3} placeholder="ex.: corta os silêncios e deixa a legenda amarela maior"
        className="w-full resize-none rounded-md border border-zinc-700 bg-zinc-900
          px-2 py-1.5 text-[11px] leading-relaxed text-zinc-100 outline-none
          focus:border-emerald-500" />

      <div className="flex gap-1.5">
        <Botao variante="forte" icone={Ic.Faisca} onClick={enviar}
          disabled={ocupado || !texto.trim()} className="flex-1 justify-center">
          {ocupado ? "lendo…" : "Interpretar"}
        </Botao>
        {resultado && (
          <Botao variante="fantasma" onClick={() => { aoLimpar(); setTexto(""); }}>
            Limpar
          </Botao>
        )}
      </div>

      {resultado && resultado.entendido?.length > 0 && (
        <div className="rounded-md border border-emerald-500/40 bg-emerald-950/40 p-2.5">
          <p className="mb-1.5 text-[10px] font-semibold text-emerald-300">
            Entendi isto — confira antes de aplicar:
          </p>
          <ul className="space-y-0.5">
            {resultado.entendido.map((x, i) => (
              <li key={i} className="flex gap-1.5 text-[10px] text-zinc-300">
                <Ic.Ok t={10} className="mt-0.5 shrink-0 text-emerald-400" />
                {x}
              </li>
            ))}
          </ul>
          <Botao variante="forte" onClick={aoAplicar} disabled={ocupado}
            className="mt-2 w-full justify-center">Aplicar no vídeo</Botao>
        </div>
      )}

      {resultado && resultado.entendido?.length === 0 && (
        <div className="rounded-md border border-amber-500/40 bg-amber-950/40 p-2.5">
          <p className="text-[10px] leading-relaxed text-amber-200">
            Não reconheci nenhum ajuste nessa frase.
          </p>
          <p className="mt-1 text-[10px] leading-relaxed text-amber-200/70">
            Isto aqui não é um modelo de linguagem: ele procura pedidos
            concretos (estilo, cor, tamanho, posição, silêncio, zoom, ruído,
            fundo, marca). Pedidos abertos como "deixa mais emocionante" ele
            não resolve.
          </p>
        </div>
      )}

      {!resultado && (
        <div className="space-y-1">
          {EXEMPLOS.map((ex) => (
            <button key={ex} onClick={() => setTexto(ex)}
              className="block w-full truncate rounded px-1.5 py-1 text-left
                text-[10px] text-zinc-600 transition hover:bg-zinc-800 hover:text-zinc-400">
              {ex}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
