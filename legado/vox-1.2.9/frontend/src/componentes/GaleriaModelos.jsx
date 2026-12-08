import { useEffect, useState } from "react";
import * as Ic from "../icones.jsx";
import { Botao, Vazio } from "../ui.jsx";
import { ehChave, estiloPalavra, estilosDoPreset } from "../legenda.js";

const L_CARD = 150;   // largura do card, em px (a mesma da galeria de estilos)
const PALAVRAS_PADRAO = ["assim", "fica", "a", "legenda"];

/** O pedido que o clique num card manda ao Editar com IA: quem aplica o
 *  visual agora é o agente (ele lê o modelo/estilo e entrega uma versão). */
export function pedidoDoCard(tipo, nome) {
  return tipo === "meu" ? `aplica o estilo ${nome}` : `usa o modelo ${nome}`;
}

/** Galeria de modelos em duas seções: "Prontos" (os modelos do VOX, com
 *  miniatura ANIMADA: fundo do tema, título no estilo do motion padrão, a
 *  legenda desenhada pelo MESMO código do preview, o @ e um elemento
 *  pulsando) e "Meus estilos" (o visual de uma versão que a pessoa guardou,
 *  com a capa da versão). Clicar em qualquer um abre o Editar com IA e já
 *  envia o pedido de aplicar.
 */
export default function GaleriaModelos({ modelos, estilos, meusEstilos, atual, aoPedir, aoSalvar, aoApagar,
  aoApagarEstilo, miniaturaEstilo, ocupado }) {
  const [passo, setPasso] = useState(0);
  const [nome, setNome] = useState("");
  useEffect(() => {
    const t = setInterval(() => setPasso((n) => n + 1), 650);
    return () => clearInterval(t);
  }, []);
  if (!modelos) return <Vazio>carregando modelos…</Vazio>;

  return (
    <div className="p-3" data-galeria="modelos">
      <p className="mb-2.5 text-[11px] leading-relaxed text-zinc-500">
        Um modelo troca só o visual: legenda, @, cores, fonte, zoom e animações.
        Cortes e textos ficam. Clique e o Editar com IA aplica.
      </p>
      <h3 className="mb-1.5 text-[11px] font-semibold uppercase tracking-wide text-zinc-400" data-secao="prontos">Prontos</h3>
      <div className="grid grid-cols-2 gap-2.5">
        {modelos.map((m) => (
          <CartaoModelo key={m.id} modelo={m} preset={(estilos || []).find((e) => e.id === m.legenda)?.params}
            passo={passo} selecionado={atual === m.id} ocupado={ocupado}
            aoAplicar={() => aoPedir(pedidoDoCard("pronto", m.nome))}
            aoApagar={m.origem === "meu" ? () => aoApagar(m) : null} />
        ))}
      </div>
      <div className="mt-3 flex items-center gap-1.5 border-t border-zinc-800 pt-3">
        <input value={nome} onChange={(e) => setNome(e.target.value)} placeholder="nome do meu modelo"
          data-campo="nome-modelo"
          className="min-w-0 flex-1 rounded border border-zinc-700 bg-zinc-900 px-2 py-1 text-[11px] text-zinc-100 outline-none focus:border-emerald-500" />
        <Botao variante="fantasma" icone={Ic.Camada} disabled={!nome.trim() || !!ocupado}
          onClick={() => { aoSalvar(nome.trim()); setNome(""); }}
          dica="Guarda a edição atual (legenda, @, tema, fundo, zoom, animações) como um modelo seu">
          Salvar como meu modelo
        </Botao>
      </div>
      <h3 className="mb-1.5 mt-4 text-[11px] font-semibold uppercase tracking-wide text-zinc-400" data-secao="meus-estilos">
        Meus estilos
      </h3>
      {!meusEstilos?.length ? (
        <p className="text-[11px] leading-relaxed text-zinc-500" data-meus-estilos-vazio>
          Nenhum estilo salvo ainda. Escolha uma versão na barra de versões e clique em “Salvar como meu estilo”.
        </p>
      ) : (
        <div className="grid grid-cols-2 gap-2.5">
          {meusEstilos.map((e) => (
            <div key={e.id} data-meu-estilo={e.id}
              className="overflow-hidden rounded-lg border border-zinc-800 text-left transition hover:border-zinc-600">
              <button onClick={() => aoPedir(pedidoDoCard("meu", e.nome))} className="block w-full text-left"
                title={`Pede ao Editar com IA: ${pedidoDoCard("meu", e.nome)}`}>
                <div className="relative bg-zinc-900" style={{ width: "100%", aspectRatio: "9/16" }}>
                  {e.miniatura && miniaturaEstilo ? (
                    <img src={miniaturaEstilo(e.id)} alt="" className="h-full w-full object-cover" />
                  ) : (
                    <span className="absolute inset-0 grid place-items-center text-[11px] text-zinc-500">sem capa</span>
                  )}
                </div>
                <div className="px-2 py-1.5">
                  <span className="block truncate text-[11px] font-semibold text-zinc-100">{e.nome}</span>
                </div>
              </button>
              {aoApagarEstilo && (
                <button onClick={() => aoApagarEstilo(e)}
                  className="w-full border-t border-zinc-800 py-1 text-[11px] text-red-300 hover:bg-red-950"
                  title="apagar este estilo">apagar</button>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

function hexCss(c, padrao = "#ffffff") {
  const h = String(c || "").replace("#", "");
  return /^[0-9a-fA-F]{6}$/.test(h) ? "#" + h : padrao;
}

function escuro(c) {
  const h = String(c || "000000").replace("#", "");
  const n = parseInt(h, 16);
  const lum = 0.2126 * ((n >> 16) & 255) + 0.7152 * ((n >> 8) & 255) + 0.0722 * (n & 255);
  return lum < 128;
}

export function CartaoModelo({ modelo, preset, passo, selecionado, ocupado, aoAplicar, aoApagar }) {
  const mini = modelo.miniatura || {};
  const tema = modelo.tema || {};
  const fundo = hexCss(mini.fundo, escuro(tema.cor || "FFFFFF") ? "#f2ede4" : "#15131a");
  const destaque = hexCss(tema.cor_destaque, "#ffe600");
  const palavras = (mini.palavras && mini.palavras.length ? mini.palavras : PALAVRAS_PADRAO)
    .map((t) => ({ text: t }));
  const n = Math.min(palavras.length, preset?.max_palavras || 4);
  const idx = passo % n;
  const escala = L_CARD / 1080;
  const marca = modelo.marca || {};
  const titulo = (modelo.motion_padrao || {}).titulo || {};
  const pulso = passo % 2 === 0;
  return (
    <div data-modelo={modelo.id}
      className={`group overflow-hidden rounded-lg border text-left transition
        ${selecionado ? "border-emerald-400 ring-1 ring-emerald-400" : "border-zinc-800 hover:border-zinc-600"}`}>
      <button onClick={aoAplicar} disabled={!!ocupado} className="block w-full text-left">
        <div className="relative" style={{ width: "100%", aspectRatio: "9/16", background: fundo }}>
          {/* "pessoa": uma silhueta neutra para a legenda e os elementos terem referencia */}
          <div className="absolute left-1/2 -translate-x-1/2 rounded-full"
            style={{ top: "22%", width: "30%", aspectRatio: "1", background: "rgba(128,128,128,.28)" }} />
          <div className="absolute left-1/2 -translate-x-1/2 rounded-t-[40%]"
            style={{ top: "40%", width: "62%", height: "60%", background: "rgba(128,128,128,.2)" }} />
          {/* titulo no estilo do motion padrao */}
          {mini.titulo !== "" && (
            <div className="absolute left-0 right-0 text-center"
              style={{ top: "6%", fontFamily: `'${titulo.fonte || tema.fonte || "Montserrat ExtraBold"}', sans-serif`,
                fontSize: `${(titulo.fonte === "Bebas Neue" || titulo.fonte === "Anton" ? 150 : 96) * escala}px`,
                lineHeight: 1, color: pulso ? destaque : hexCss(tema.cor, "#fff"),
                fontStyle: titulo.fonte === "Instrument Serif" ? "italic" : "normal",
                textShadow: "0 2px 8px rgba(0,0,0,.45)", transition: "color .4s" }}>
              {mini.titulo || "TÍTULO"}
            </div>
          )}
          {/* elemento pulsando na cor de destaque */}
          {(modelo.cadencia?.max_simultaneos ?? 1) > 0 && (
            <div className="absolute rounded-md transition-transform duration-500"
              style={{ right: "10%", top: "30%", width: "16%", aspectRatio: "1", background: destaque,
                transform: `scale(${pulso ? 1 : 0.82})`, opacity: 0.95 }} />
          )}
          {/* legenda desenhada pelo motor do preview */}
          {preset && (
            <div style={{ ...estilosDoPreset(preset, escala), fontSize: `${preset.tamanho * escala}px` }}>
              {palavras.slice(0, n).map((w, i) => (
                <span key={i} style={estiloPalavra(preset, escala, {
                  ativa: i === idx, chave: ehChave(w.text), manual: false, indice: i,
                  progresso: i < idx ? 1 : i > idx ? 0 : 0.5, futura: i > idx,
                })}>{w.text}{i < n - 1 ? " " : ""}</span>
              ))}
            </div>
          )}
          {/* @ no estilo do modelo */}
          <div className="absolute left-1/2 -translate-x-1/2 whitespace-nowrap rounded-full px-1.5 text-[11px] font-bold"
            style={{ bottom: "12%", color: hexCss(marca.cor, "#fff"),
              background: ["pilula", "caixa", "barra", "selo"].includes(marca.estilo)
                ? hexCss(marca.cor_fundo, "#000") + "cc" : "transparent",
              borderRadius: marca.estilo === "caixa" || marca.estilo === "barra" ? 2 : 999,
              opacity: marca.opacidade ?? 0.8 }}>
            @seu.perfil
          </div>
        </div>
        <div className="px-2 py-1.5">
          <div className="flex items-center gap-1">
            <span className="truncate text-[11px] font-semibold text-zinc-100">{modelo.nome}</span>
            {modelo.origem === "meu" && <span className="rounded bg-zinc-800 px-1 text-[11px] text-zinc-400">meu</span>}
            {modelo.referencia && <span className="rounded bg-zinc-800 px-1 text-[11px] text-zinc-400">{modelo.referencia}</span>}
          </div>
          <p className="mt-0.5 line-clamp-2 text-[11px] leading-snug text-zinc-500">{modelo.descricao}</p>
        </div>
      </button>
      {aoApagar && (
        <button onClick={aoApagar} className="w-full border-t border-zinc-800 py-1 text-[11px] text-red-300 hover:bg-red-950"
          title="apagar este modelo">apagar</button>
      )}
    </div>
  );
}
