import { useEffect, useState } from "react";
import { Estado } from "../ui.jsx";

/** Catalogo da biblioteca premium (Remotion), para as bibliotecas Motion,
 *  Cards e Texto do trilho. Cada item entra no instante atual com um clique
 *  ou e arrastado para o preview (instante atual) / timeline (instante do
 *  ponto onde cair). O item carrega `application/x-vox-item` com o pedido
 *  que `adicionar_motion` entende. */
const GRUPOS = {
  motion: ["contador", "checklist", "destaque", "juridico", "transicao"],
  cards: ["card_noticia"],
  texto: ["titulo", "lower_third"],
};

const EXEMPLOS = {
  titulo: { texto: "*Título* forte", entrada: "pop" },
  lower_third: { nome: "Seu nome", cargo: "Advogada" },
  contador: { de: 0, ate: 3000, sufixo: " presos" },
  checklist: { itens: ["Primeiro ponto", "Segundo ponto", "Terceiro"] },
  destaque: { forma: "sublinhado" },
  juridico: { icone: "balanca" },
  transicao: { efeito: "wipe" },
  card_noticia: { titulo: "Manchete da notícia", veiculo: "Veículo", data: "2026-10-12", variante: "manchete" },
};

const VARIANTES_CARD = [
  ["manchete", "Manchete", "Título grande, veículo e data. Vidro premium."],
  ["print", "Print com moldura", "O print da notícia dentro do card."],
  ["urgente", "Urgente", "Faixa vermelha e palavra gigante."],
  ["lateral", "Lateral", "Ao lado do rosto, metade da largura."],
  ["tela_cheia", "Tela cheia", "Cobre o vídeo por alguns segundos."],
];

export function pedidoDoItem(tipo, extra = {}, tempoAtual = 0, duracao = 0) {
  const dur = tipo === "transicao" ? 0.6 : 3.5;
  const t0 = Math.max(0, Math.min(tempoAtual, Math.max(0, (duracao || 1e9) - dur)));
  return { tipo, t0: +t0.toFixed(2), t1: +Math.min(t0 + dur, duracao || t0 + dur).toFixed(2), ...(EXEMPLOS[tipo] || {}), ...extra };
}

export default function BibliotecaMotion({ grupo, tempoAtual, duracao, aoAdicionar, ocupado, bloqueio, aoInstalar,
  aoPesquisarNoticia, aoPrint, catalogo, carregando, erro, aoTentarDeNovo }) {
  const tipos = (catalogo || []).filter((t) => (GRUPOS[grupo] || []).includes(t.tipo));
  const arrastar = (e, pedido) => {
    e.dataTransfer.setData("application/x-vox-item", JSON.stringify(pedido));
    e.dataTransfer.effectAllowed = "copy";
  };
  return (
    <div className="space-y-3 p-3" data-biblioteca={grupo}>
      {bloqueio && (
        <Estado tipo="erro" titulo="Motion graphics não instalado" acao="Instalar agora" aoAcao={aoInstalar}>
          {bloqueio}
        </Estado>
      )}
      {carregando && <Estado tipo="carregando" titulo="Carregando a biblioteca…" />}
      {erro && <Estado tipo="erro" titulo="Não consegui carregar a biblioteca" acao="Tentar de novo" aoAcao={aoTentarDeNovo}>{erro}</Estado>}

      {grupo === "cards" && (
        <>
          <button onClick={aoPesquisarNoticia} data-acao="pesquisar-noticia"
            className="w-full rounded-r1 bg-emerald-500 px-3 py-2 text-[12px] font-semibold text-zinc-950 hover:bg-emerald-400">
            + Pesquisar notícia com a IA
          </button>
          <p className="text-[11px] text-zinc-500">A IA pesquisa, mostra os resultados com link e põe a manchete no instante em que você fala do assunto. Ou arraste um card abaixo para o vídeo.</p>
          <div className="grid grid-cols-2 gap-2">
            {VARIANTES_CARD.map(([v, nome, desc]) => (
              <div key={v} draggable onDragStart={(e) => arrastar(e, pedidoDoItem("card_noticia", { variante: v }, tempoAtual, duracao))}
                className="cursor-grab overflow-hidden rounded-r2 border border-zinc-800 bg-zinc-900 transition hover:border-zinc-600" data-item={`card:${v}`}>
                <div className={`flex h-[72px] items-end p-2 ${v === "urgente" ? "bg-gradient-to-br from-red-950 to-red-900" : "bg-gradient-to-br from-zinc-800 to-zinc-700"}`}>
                  <span className="rounded bg-black/40 px-1.5 py-0.5 text-[11px] font-semibold text-white">{nome}</span>
                </div>
                <p className="px-2 py-1.5 text-[11px] text-zinc-400">{desc}</p>
                <button disabled={!!ocupado || !!bloqueio} onClick={() => aoAdicionar(pedidoDoItem("card_noticia", { variante: v }, tempoAtual, duracao))}
                  className="w-full border-t border-zinc-800 py-1 text-[11px] text-emerald-300 hover:bg-zinc-800 disabled:opacity-40">
                  colocar em {tempoAtual.toFixed(1)}s
                </button>
              </div>
            ))}
          </div>
        </>
      )}

      {grupo !== "cards" && !carregando && !erro && !tipos.length && (
        <Estado tipo="vazio" titulo="Nada aqui ainda">A biblioteca não devolveu itens deste grupo.</Estado>
      )}

      {grupo !== "cards" && tipos.map((t) => (
        <div key={t.tipo} draggable onDragStart={(e) => arrastar(e, pedidoDoItem(t.tipo, {}, tempoAtual, duracao))}
          className="cursor-grab rounded-r2 border border-zinc-800 bg-zinc-900 p-3 transition hover:border-zinc-600" data-item={t.tipo}>
          <div className="flex items-start gap-2">
            <div className="min-w-0 flex-1">
              <p className="text-[12px] font-semibold text-zinc-100">{NOMES[t.tipo] || t.tipo}</p>
              <p className="mt-0.5 text-[11px] leading-relaxed text-zinc-400">{t.descricao}</p>
            </div>
            <button disabled={!!ocupado || !!bloqueio} onClick={() => aoAdicionar(pedidoDoItem(t.tipo, {}, tempoAtual, duracao))}
              title={`colocar em ${tempoAtual.toFixed(1)}s (ou arraste para o vídeo)`}
              className="shrink-0 rounded-r1 border border-zinc-700 px-2 py-1 text-[11px] text-emerald-300 hover:border-emerald-600 disabled:opacity-40">
              + {tempoAtual.toFixed(1)}s
            </button>
          </div>
        </div>
      ))}

      {grupo === "cards" && aoPrint && (
        <p className="text-[11px] text-zinc-500">Print da manchete com moldura: peça à IA "tira um print da manchete e põe com moldura".</p>
      )}
    </div>
  );
}

const NOMES = {
  titulo: "Título", lower_third: "Lower third (nome + cargo)", contador: "Contador", checklist: "Lista que acende",
  destaque: "Destaque (traço à mão)", juridico: "Ícone jurídico 2,5D", transicao: "Transição", card_noticia: "Card de notícia",
};

/** Carrega o catalogo uma vez por sessao; devolve {catalogo, bloqueio, carregando, erro, recarregar}. */
export function useCatalogoMotion(api) {
  const [estado, setEstado] = useState({ catalogo: null, bloqueio: null, carregando: true, erro: null });
  const carregar = () => {
    setEstado((e) => ({ ...e, carregando: true, erro: null }));
    api.motionTipos().then((d) => setEstado({ catalogo: d.tipos || [], bloqueio: d.bloqueio || null, carregando: false, erro: null }))
      .catch((e) => setEstado({ catalogo: [], bloqueio: null, carregando: false, erro: e.message }));
  };
  useEffect(carregar, [api]);
  return { ...estado, recarregar: carregar };
}
